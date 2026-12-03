#!/usr/bin/env python3
"""Run EXPLAIN (ANALYZE, BUFFERS) for every report query and search function.

Usage:
    DATABASE_URL=postgresql://... python measurements/run_explain.py before
    DATABASE_URL=postgresql://... python measurements/run_explain.py after

`before` drops the six explicit performance indexes from pg/createdb.sql and
refreshes statistics. `after` recreates them. Both phases run every statement
twice and save the second plan, so the first execution can warm the cache.

The saved plans are plain text, one file per statement, under
measurements/queries/<phase>/ and measurements/functions/<phase>/.
A machine-readable summary is written to measurements/summary.tsv.
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR = ROOT / "pg" / "queries"
OUT_DIR = Path(__file__).resolve().parent
DSN = os.getenv("DATABASE_URL", "postgresql://postgres@localhost:55432/catering")

INDEXES = [
    (
        "idx_mealallergen_allergen_id",
        'CREATE INDEX idx_mealallergen_allergen_id '
        'ON "MealAllergen" (allergen_id, meal_id)',
    ),
    (
        "idx_complaint_order",
        'CREATE INDEX idx_complaint_order ON "Complaint" (order_id)',
    ),
    (
        "idx_delivery_status_order",
        'CREATE INDEX idx_delivery_status_order ON "Delivery" (status, order_id)',
    ),
    (
        "idx_delivery_order_status",
        'CREATE INDEX idx_delivery_order_status ON "Delivery" (order_id, status)',
    ),
    (
        "idx_complaint_subject_trgm",
        'CREATE INDEX idx_complaint_subject_trgm '
        'ON "Complaint" USING gin (lower(subject) gin_trgm_ops)',
    ),
    (
        "idx_complaint_desc_trgm",
        'CREATE INDEX idx_complaint_desc_trgm '
        'ON "Complaint" USING gin (lower(description) gin_trgm_ops)',
    ),
]

FUNCTIONS = {
    "f1_meals_without_allergens": (
        "SELECT * FROM find_meals_without_allergens("
        "ARRAY['Jaja','Soja']::VARCHAR[])"
    ),
    "f2_companies_by_code_window": (
        "SELECT * FROM find_companies("
        "'00-001'::postal_code, '09:00'::time, '12:00'::time)"
    ),
    "f3_search_diets": (
        "SELECT * FROM search_diets("
        "1800, 2500, 80, NULL, TRUE, 2000)"
    ),
    "f4_search_orders": (
        "SELECT * FROM search_orders("
        "p_delivery_status => 'DELIVERED', p_has_complaint => TRUE)"
    ),
    "f5_search_complaints": (
        "SELECT * FROM search_complaints("
        "p_query => 'dostawa', p_resolved => FALSE, p_limit => 50)"
    ),
}

PLANNING_RE = re.compile(r"^Planning Time: ([0-9.]+) ms", re.MULTILINE)
EXECUTION_RE = re.compile(r"^Execution Time: ([0-9.]+) ms", re.MULTILINE)


def explain(conn: psycopg.Connection, statement: str) -> tuple[str, float, float, float]:
    """Return (plan, wall_ms, planning_ms, execution_ms)."""
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = '300s'")
        cur.execute("SET jit = off")
        cur.execute("SET application_name = 'zajecia7_explain'")
        # First execution warms cache; the second plan is the one we keep.
        cur.execute(statement)
        cur.fetchall()
        started = time.perf_counter()
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + statement)
        plan = "\n".join(row[0] for row in cur.fetchall())
        wall_ms = (time.perf_counter() - started) * 1000
    planning = float(PLANNING_RE.search(plan).group(1)) if PLANNING_RE.search(plan) else -1
    execution = float(EXECUTION_RE.search(plan).group(1)) if EXECUTION_RE.search(plan) else -1
    return plan, wall_ms, planning, execution


def set_indexes(conn: psycopg.Connection, phase: str) -> None:
    with conn.cursor() as cur:
        if phase == "before":
            for name, _ in INDEXES:
                cur.execute(f'DROP INDEX IF EXISTS "{name}"')
        elif phase == "after":
            cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
            for _, statement in INDEXES:
                cur.execute(statement)
        else:
            raise SystemExit(f"unknown phase: {phase}")


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in {"before", "after"}:
        raise SystemExit("usage: run_explain.py before|after")
    phase = sys.argv[1]
    rows: list[tuple[str, str, str, float, float, float, str]] = []

    with psycopg.connect(DSN, autocommit=True) as conn:
        set_indexes(conn, phase)
        with conn.cursor() as cur:
            cur.execute("VACUUM (ANALYZE)")

        for path in sorted(QUERY_DIR.glob("*.pgsql")) + sorted(QUERY_DIR.glob("*.sql")):
            name = path.stem
            sql = path.read_text(encoding="utf-8").strip().rstrip(";").strip()
            out_path = OUT_DIR / "queries" / phase / f"{name}.txt"
            try:
                plan, wall, planning, execution = explain(conn, sql)
                out_path.write_text(
                    f"-- phase: {phase}\n-- file: {path.name}\n"
                    f"-- wall_ms: {wall:.3f}\n-- settings: jit=off, parallel default\n\n"
                    + plan + "\n",
                    encoding="utf-8",
                )
                rows.append((phase, "query", name, wall, planning, execution, "ok"))
                print(f"{phase:6} query {name:55} {wall:9.1f} ms")
            except Exception as exc:  # keep going if one report is broken
                out_path.write_text(f"-- phase: {phase}\n-- ERROR: {exc}\n", encoding="utf-8")
                rows.append((phase, "query", name, -1, -1, -1, f"ERROR: {exc}"))
                print(f"{phase:6} query {name:55} ERROR: {exc}")

        for name, statement in FUNCTIONS.items():
            out_path = OUT_DIR / "functions" / phase / f"{name}.txt"
            try:
                plan, wall, planning, execution = explain(conn, statement)
                out_path.write_text(
                    f"-- phase: {phase}\n-- call: {statement}\n"
                    f"-- wall_ms: {wall:.3f}\n-- settings: jit=off, parallel default\n\n"
                    + plan + "\n",
                    encoding="utf-8",
                )
                rows.append((phase, "function", name, wall, planning, execution, "ok"))
                print(f"{phase:6} func  {name:55} {wall:9.1f} ms")
            except Exception as exc:
                out_path.write_text(f"-- phase: {phase}\n-- ERROR: {exc}\n", encoding="utf-8")
                rows.append((phase, "function", name, -1, -1, -1, f"ERROR: {exc}"))
                print(f"{phase:6} func  {name:55} ERROR: {exc}")

    summary = OUT_DIR / "summary.tsv"
    header = "phase\tkind\tname\twall_ms\tplanning_ms\texecution_ms\tstatus\n"
    if summary.exists():
        old_lines = summary.read_text(encoding="utf-8").splitlines(keepends=True)
        # Replace this phase's rows, keep the other phase.
        old_lines = [line for line in old_lines if not line.startswith(f"{phase}\t")]
        if old_lines:
            header = ""
    with summary.open("a", encoding="utf-8") as handle:
        handle.write(header)
        for row in rows:
            handle.write("\t".join(str(value) for value in row) + "\n")
    print(f"\nwrote {summary}")


if __name__ == "__main__":
    main()
