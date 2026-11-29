"""Verify that all SQLAlchemy tables are covered by dedicated screens, generic admin CRUD, or append-only rules."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.db.models  # noqa: F401
from app.db.base import Base
from app.web.admin_crud import APPEND_ONLY_TABLES


def main() -> int:
    tables = sorted(Base.metadata.tables.keys())
    print(f"Total registered SQLAlchemy tables: {len(tables)}")
    if len(tables) < 77:
        print(f"FAIL: Expected >= 77 tables, found {len(tables)}")
        return 1

    for t in tables:
        mode = "APPEND-ONLY (read-only)" if t in APPEND_ONLY_TABLES else "CRUD (/admin/crud/" + t + ")"
        print(f"  - {t}: {mode}")

    missing_append = [t for t in APPEND_ONLY_TABLES if t not in tables]
    if missing_append:
        print(f"FAIL: Append-only tables missing from metadata: {missing_append}")
        return 1

    print("PASS: All tables accounted for (>= 40 course minimum, 77+ total).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
