"""Load the university student list that gates registration.

Usage (from the backend folder):
    python import_roster.py ../database/roster_example.csv

CSV columns: registration_number,full_name[,department]
Re-running with an updated file adds new students and updates existing rows; it never
deletes accounts that have already registered.
"""

import csv
import sys
from pathlib import Path

from student_db import get_db, normalize_registration_number
from student_routes import _REG_RE, _NAME_RE


def import_roster(csv_path: Path) -> tuple[int, list[str]]:
    loaded = 0
    rejected: list[str] = []
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"registration_number", "full_name"}
        if not reader.fieldnames or not required.issubset({f.strip() for f in reader.fieldnames}):
            raise SystemExit("CSV must include the columns: registration_number, full_name")
        with get_db() as conn:
            for line_no, row in enumerate(reader, start=2):
                reg = normalize_registration_number(row.get("registration_number", ""))
                name = (row.get("full_name") or "").strip()
                dept = (row.get("department") or "").strip() or None
                if not _REG_RE.match(reg) or not _NAME_RE.match(name):
                    rejected.append(f"line {line_no}: invalid registration number or name")
                    continue
                conn.execute(
                    "INSERT INTO student_roster (registration_number, full_name, department) "
                    "VALUES (?, ?, ?) ON CONFLICT(registration_number) DO UPDATE SET "
                    "full_name = excluded.full_name, department = excluded.department",
                    (reg, name, dept),
                )
                loaded += 1
    return loaded, rejected


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python import_roster.py path/to/roster.csv")
    count, problems = import_roster(Path(sys.argv[1]))
    print(f"Loaded {count} student(s).")
    for problem in problems:
        print("Skipped", problem)
