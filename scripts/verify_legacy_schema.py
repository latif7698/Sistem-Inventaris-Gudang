"""Read-only schema check before adopting an unversioned legacy database."""

import sys

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import MetaData, inspect, text

from app.db import models
from app.db.session import engine


def main() -> None:
    if sys.argv[1:] not in ([], ["--pre-constraints"]):
        raise SystemExit("Usage: python -m scripts.verify_legacy_schema [--pre-constraints]")
    pre_constraints = bool(sys.argv[1:])
    required_checks = {"ck_inventory_stock_nonnegative", "ck_stock_logs_physical_amount_positive"}

    with engine.connect() as connection:
        if "alembic_version" in inspect(connection).get_table_names():
            raise SystemExit("alembic_version exists; inspect its revision before upgrading")

        # Both legacy revisions predate the stock history columns.
        history_columns = {"stock_before", "stock_after", "delta"}
        if history_columns.intersection(c["name"] for c in inspect(connection).get_columns("transactions")):
            raise SystemExit("Stock history columns already present; inspect revision before stamping")

        def include_object(obj, name, type_, reflected, compare_to):
            return not (type_ == "column" and obj.table.name == "transactions" and name in history_columns)

        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True, "include_object": include_object}
        )
        legacy = MetaData()
        for table in models.Base.metadata.sorted_tables:
            table.to_metadata(legacy)
        for name in ("item_id", "user_id", "transaction_type", "timestamp", "quantity"):
            legacy.tables["transactions"].c[name].nullable = True
        differences = compare_metadata(context, legacy)
        enum_labels = connection.execute(text(
            "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
            "WHERE t.typname = 'logtype' ORDER BY e.enumsortorder"
        )).scalars().all()
        checks = connection.execute(text(
            "SELECT conname, convalidated FROM pg_constraint "
            "WHERE conrelid IN (to_regclass('inventory'), to_regclass('stock_logs')) "
            "AND contype = 'c'"
        )).all()

    valid_checks = {name for name, validated in checks if validated}
    check_state_ok = (
        not any(name in required_checks for name, _ in checks)
        if pre_constraints else required_checks <= valid_checks
    )
    if differences or enum_labels != ["IN", "OUT", "UPDATE"] or not check_state_ok:
        raise SystemExit(
            f"Schema differs from the selected revision ({len(differences)} structural differences; "
            f"stock CHECK state valid: {check_state_ok}); "
            "reconcile manually before stamping"
        )
    print("Legacy schema matches the selected revision and logtype enum")


if __name__ == "__main__":
    main()
