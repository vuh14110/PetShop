import os
import sqlite3
from pathlib import Path

from db import DEFAULT_DATABASE_PATH, MYSQL_DATABASE, get_connection, initialize_database


TABLES = (
    "users",
    "customers",
    "products",
    "stock_movements",
    "orders",
    "order_items",
    "services",
    "appointments",
    "customer_messages",
)
DATETIME_COLUMNS = {"created_at", "appointment_at"}


def migrate():
    source_path = os.environ.get("PETSHOP_SQLITE_SOURCE", DEFAULT_DATABASE_PATH)
    if not Path(source_path).is_file():
        raise FileNotFoundError(f"SQLite source database not found: {source_path}")

    initialize_database(MYSQL_DATABASE, seed=False)
    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    target = get_connection(MYSQL_DATABASE)
    try:
        populated_tables = [
            table
            for table in TABLES
            if target.execute(f"SELECT COUNT(*) FROM `{table}`").fetchone()[0] > 0
        ]
        if populated_tables:
            raise RuntimeError(
                "MySQL migration target must be empty. Tables with data: "
                + ", ".join(populated_tables)
            )

        migrated = {}
        for table in TABLES:
            rows = source.execute(f'SELECT * FROM "{table}"').fetchall()
            if not rows:
                migrated[table] = 0
                continue
            columns = tuple(rows[0].keys())
            placeholders = ", ".join("?" for _ in columns)
            column_names = ", ".join(f"`{column}`" for column in columns)
            values = []
            for row in rows:
                record = []
                for column in columns:
                    value = row[column]
                    if column in DATETIME_COLUMNS and isinstance(value, str):
                        value = value.replace("T", " ", 1)
                    record.append(value)
                values.append(tuple(record))
            target.executemany(
                f"INSERT INTO `{table}` ({column_names}) VALUES ({placeholders})",
                values,
            )
            migrated[table] = len(rows)
        target.commit()
        return migrated
    except Exception:
        target.rollback()
        raise
    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    for table, count in migrate().items():
        print(f"{table}: {count} rows")
