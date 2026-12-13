import os
import re
import sqlite3
from pathlib import Path

import pyodbc

from db import DEFAULT_DATABASE_PATH, SQLSERVER_DATABASE, get_connection, initialize_database


TABLES = (
    "users",
    "customers",
    "products",
    "services",
    "stock_movements",
    "orders",
    "order_items",
    "appointments",
    "customer_messages",
)


def create_database_if_missing():
    database = os.environ.get("PETSHOP_SQL_DATABASE", "PetShopWeb")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,127}", database):
        raise ValueError("PETSHOP_SQL_DATABASE contains an invalid SQL Server database name.")

    driver = os.environ.get("PETSHOP_SQL_DRIVER", "SQL Server")
    server = os.environ.get("PETSHOP_SQLSERVER", r"VUHOANG\MSSQLSERVER01")
    connection = pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE=master;"
        "Trusted_Connection=yes;Connection Timeout=10;",
        autocommit=True,
    )
    try:
        cursor = connection.cursor()
        exists = cursor.execute("SELECT DB_ID(?)", database).fetchone()[0]
        if exists is None:
            cursor.execute(f"CREATE DATABASE [{database}]")
    finally:
        connection.close()


def migrate():
    source_path = os.environ.get("PETSHOP_SQLITE_SOURCE", DEFAULT_DATABASE_PATH)
    if not Path(source_path).is_file():
        raise FileNotFoundError(f"SQLite source database does not exist: {source_path}")

    create_database_if_missing()
    initialize_database(SQLSERVER_DATABASE, seed=False)
    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    target = get_connection(SQLSERVER_DATABASE)
    target_connection = target._connection

    try:
        target_cursor = target_connection.cursor()
        for table in TABLES:
            count = target_cursor.execute(
                f"SELECT COUNT(*) FROM dbo.[{table}]"
            ).fetchone()[0]
            if count:
                raise RuntimeError(
                    f"dbo.{table} already contains data; refusing to overwrite it."
                )

        for table in TABLES:
            source_columns = [
                row["name"]
                for row in source.execute(f'PRAGMA table_info("{table}")').fetchall()
            ]
            if not source_columns:
                continue
            rows = source.execute(
                f'SELECT * FROM "{table}" ORDER BY id'
            ).fetchall()
            if not rows:
                continue

            columns = ", ".join(f"[{column}]" for column in source_columns)
            placeholders = ", ".join("?" for _ in source_columns)
            target_cursor.execute(f"SET IDENTITY_INSERT dbo.[{table}] ON")
            try:
                target_cursor.executemany(
                    f"INSERT INTO dbo.[{table}] ({columns}) VALUES ({placeholders})",
                    [tuple(row[column] for column in source_columns) for row in rows],
                )
            finally:
                target_cursor.execute(f"SET IDENTITY_INSERT dbo.[{table}] OFF")

        target.commit()
    except Exception:
        target.rollback()
        raise
    finally:
        source.close()
        target.close()

    initialize_database(SQLSERVER_DATABASE, seed=True)
    print(f"Migrated SQLite data from {source_path} to SQL Server.")


if __name__ == "__main__":
    migrate()
