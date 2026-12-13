import os
import re
import sqlite3
from pathlib import Path

from werkzeug.security import generate_password_hash


DEFAULT_DATABASE_PATH = str(Path(__file__).resolve().parent / "instance" / "petshop.db")
MYSQL_DATABASE = "mysql"
SQLSERVER_DATABASE = "sqlserver"


class _MySQLRow(dict):
    def __init__(self, row, columns):
        super().__init__((column, row[column]) for column in columns)
        self._values = tuple(self.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _MySQLCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = cursor.lastrowid
        self.rowcount = cursor.rowcount
        self._columns = tuple(column[0] for column in cursor.description or ())

    def _row(self, row):
        return _MySQLRow(row, self._columns) if row is not None else None

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]


class _MySQLConnection:
    def __init__(self, connection):
        self._connection = connection

    @staticmethod
    def _query(sql):
        return re.sub(r"\?", "%s", sql)

    @staticmethod
    def _parameters(parameters):
        normalized = []
        for value in parameters:
            if isinstance(value, str) and re.match(
                r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$", value
            ):
                value = value.replace("T", " ", 1)
            normalized.append(value)
        return tuple(normalized)

    def execute(self, sql, parameters=()):
        cursor = self._connection.cursor()
        normalized = self._parameters(parameters)
        cursor.execute(self._query(sql), normalized or None)
        return _MySQLCursor(cursor)

    def executemany(self, sql, parameters):
        cursor = self._connection.cursor()
        cursor.executemany(
            self._query(sql),
            (self._parameters(row) for row in parameters),
        )
        return _MySQLCursor(cursor)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


class _SQLServerRow(dict):
    def __init__(self, row, columns):
        super().__init__(zip(columns, row))
        self._values = tuple(row)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _SQLServerCursor:
    def __init__(self, cursor, lastrowid=None, rowcount=None):
        self._cursor = cursor
        self._columns = tuple(column[0] for column in cursor.description or ())
        self.lastrowid = lastrowid
        self.rowcount = cursor.rowcount if rowcount is None else rowcount

    def _row(self, row):
        return _SQLServerRow(row, self._columns) if row is not None else None

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]


class _SQLServerConnection:
    _limit_pattern = re.compile(r"\s+LIMIT\s+(\d+)\s*;?\s*$", re.IGNORECASE)

    def __init__(self, connection):
        self._connection = connection

    @classmethod
    def _query(cls, sql):
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            return "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE"
        match = cls._limit_pattern.search(sql)
        if not match:
            return sql
        query = sql[: match.start()]
        if not re.search(r"\bORDER\s+BY\b", query, re.IGNORECASE):
            query += " ORDER BY (SELECT NULL)"
        return f"{query} OFFSET 0 ROWS FETCH NEXT {match.group(1)} ROWS ONLY"

    def execute(self, sql, parameters=()):
        query = self._query(sql)
        cursor = self._connection.cursor()
        if re.match(r"^\s*INSERT\b", query, re.IGNORECASE):
            rowcount = None
            statement = query.rstrip().rstrip(";")
            cursor.execute(
                statement + "; SELECT CONVERT(BIGINT, SCOPE_IDENTITY()) AS lastrowid",
                tuple(parameters),
            )
            rowcount = cursor.rowcount
            while cursor.description is None:
                if not cursor.nextset():
                    break
            identity = cursor.fetchone() if cursor.description else None
            lastrowid = identity[0] if identity else None
            return _SQLServerCursor(cursor, lastrowid, rowcount)
        if parameters:
            cursor.execute(query, tuple(parameters))
        else:
            cursor.execute(query)
        return _SQLServerCursor(cursor)

    def executemany(self, sql, parameters):
        cursor = self._connection.cursor()
        cursor.executemany(self._query(sql), list(parameters))
        return _SQLServerCursor(cursor)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


def _mysql_connection():
    import pymysql
    from pymysql.cursors import DictCursor

    return _MySQLConnection(
        pymysql.connect(
            host=os.environ.get("PETSHOP_MYSQL_HOST", "127.0.0.1"),
            port=int(os.environ.get("PETSHOP_MYSQL_PORT", "3306")),
            user=os.environ.get("PETSHOP_MYSQL_USER", "root"),
            password=os.environ.get("PETSHOP_MYSQL_PASSWORD", ""),
            database=os.environ.get("PETSHOP_MYSQL_DATABASE", "petshop"),
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
        )
    )


def _sqlserver_connection(database):
    import pyodbc

    driver = os.environ.get("PETSHOP_SQL_DRIVER", "SQL Server")
    server = os.environ.get("PETSHOP_SQLSERVER", r"VUHOANG\MSSQLSERVER01")
    connection = pyodbc.connect(
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        "Connection Timeout=10;",
        autocommit=False,
    )
    return _SQLServerConnection(connection)


def get_connection(database_path=None):
    if database_path == MYSQL_DATABASE:
        return _mysql_connection()
    if database_path == SQLSERVER_DATABASE:
        return _sqlserver_connection(
            os.environ.get("PETSHOP_SQL_DATABASE", "PetShopWeb")
        )
    if database_path is None:
        import pyodbc

        driver = os.environ.get("PETSHOP_SQL_DRIVER", "SQL Server")
        server = os.environ.get("PETSHOP_SQLSERVER", r"VUHOANG\MSSQLSERVER01")
        database = os.environ.get("PETSHOP_SQL_DATABASE", "PetShop")
        return pyodbc.connect(
            f"DRIVER={{{driver}}};"
            f"SERVER={server};"
            f"DATABASE={database};"
            "Trusted_Connection=yes;"
        )
    path = database_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def _initialize_mysql_schema(connection):
    statements = (
        """
        CREATE TABLE IF NOT EXISTS users (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(191) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            role VARCHAR(20) NOT NULL,
            name VARCHAR(255) NOT NULL,
            email VARCHAR(255) NOT NULL DEFAULT '',
            phone VARCHAR(50) NOT NULL DEFAULT '',
            address VARCHAR(1000) NOT NULL DEFAULT '',
            active TINYINT NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            user_id INT UNIQUE,
            name VARCHAR(255) NOT NULL,
            phone VARCHAR(50) NOT NULL DEFAULT '',
            address VARCHAR(1000) NOT NULL DEFAULT '',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS products (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            category VARCHAR(32) NOT NULL,
            description TEXT NOT NULL,
            price DOUBLE NOT NULL,
            stock INT NOT NULL DEFAULT 0,
            image_url VARCHAR(1000) NOT NULL DEFAULT '',
            icon VARCHAR(64) NOT NULL DEFAULT '🐾',
            active TINYINT NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            pet_type VARCHAR(32) NOT NULL DEFAULT '',
            subcategory VARCHAR(64) NOT NULL DEFAULT ''
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS stock_movements (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            product_id INT NOT NULL,
            user_id INT,
            movement_type VARCHAR(20) NOT NULL,
            quantity INT NOT NULL,
            unit_cost DOUBLE NOT NULL DEFAULT 0,
            note VARCHAR(1000) NOT NULL DEFAULT '',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            customer_id INT,
            user_id INT,
            customer_name VARCHAR(255) NOT NULL,
            phone VARCHAR(50) NOT NULL,
            address VARCHAR(1000) NOT NULL DEFAULT '',
            payment_method VARCHAR(32) NOT NULL DEFAULT 'cash_on_delivery',
            bank_transfer_method VARCHAR(16) NOT NULL DEFAULT 'account',
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            total DOUBLE NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS order_items (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            order_id INT NOT NULL,
            product_id INT,
            product_name VARCHAR(255) NOT NULL,
            quantity INT NOT NULL,
            unit_price DOUBLE NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS services (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT NOT NULL,
            price DOUBLE NOT NULL,
            active TINYINT NOT NULL DEFAULT 1
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS appointments (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            customer_id INT,
            service_id INT,
            customer_name VARCHAR(255) NOT NULL,
            phone VARCHAR(50) NOT NULL,
            pet_name VARCHAR(255) NOT NULL DEFAULT '',
            appointment_at DATETIME NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            note VARCHAR(2000) NOT NULL DEFAULT '',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL,
            FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
        """
        CREATE TABLE IF NOT EXISTS customer_messages (
            id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
            user_id INT,
            sender_name VARCHAR(255) NOT NULL,
            phone VARCHAR(50) NOT NULL,
            message TEXT NOT NULL,
            staff_reply VARCHAR(2000) NOT NULL DEFAULT '',
            conversation_token VARCHAR(128),
            status VARCHAR(20) NOT NULL DEFAULT 'new',
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_customer_messages_created (created_at),
            INDEX idx_customer_messages_conversation (conversation_token, id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """,
    )
    for statement in statements:
        connection.execute(statement)


def _initialize_sqlserver_schema(connection):
    statements = (
        """
        IF OBJECT_ID(N'dbo.users', N'U') IS NULL
        CREATE TABLE dbo.users (
            id INT IDENTITY(1,1) PRIMARY KEY,
            username NVARCHAR(191) NOT NULL UNIQUE,
            password_hash NVARCHAR(255) NOT NULL,
            role NVARCHAR(20) NOT NULL,
            name NVARCHAR(255) NOT NULL,
            email NVARCHAR(255) NOT NULL DEFAULT N'',
            phone NVARCHAR(50) NOT NULL DEFAULT N'',
            address NVARCHAR(1000) NOT NULL DEFAULT N'',
            active BIT NOT NULL DEFAULT 1,
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME()
        )
        """,
        """
        IF OBJECT_ID(N'dbo.customers', N'U') IS NULL
        CREATE TABLE dbo.customers (
            id INT IDENTITY(1,1) PRIMARY KEY,
            user_id INT NULL,
            name NVARCHAR(255) NOT NULL,
            phone NVARCHAR(50) NOT NULL DEFAULT N'',
            address NVARCHAR(1000) NOT NULL DEFAULT N'',
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
            FOREIGN KEY (user_id) REFERENCES dbo.users(id) ON DELETE SET NULL
        )
        """,
        """
        DECLARE @constraint_name sysname;
        DECLARE @drop_constraint_sql nvarchar(300);
        SELECT TOP (1) @constraint_name = kc.name
        FROM sys.key_constraints kc
        INNER JOIN sys.index_columns ic
            ON ic.object_id = kc.parent_object_id
           AND ic.index_id = kc.unique_index_id
        INNER JOIN sys.columns c
            ON c.object_id = ic.object_id
           AND c.column_id = ic.column_id
        WHERE kc.parent_object_id = OBJECT_ID(N'dbo.customers')
          AND kc.type = N'UQ'
          AND c.name = N'user_id';
        IF @constraint_name IS NOT NULL
        BEGIN
            SET @drop_constraint_sql = N'ALTER TABLE dbo.customers DROP CONSTRAINT '
                + QUOTENAME(@constraint_name);
            EXEC(@drop_constraint_sql);
        END;
        IF NOT EXISTS (
            SELECT 1 FROM sys.indexes
            WHERE name = N'UX_customers_user_id_not_null'
              AND object_id = OBJECT_ID(N'dbo.customers')
        )
        CREATE UNIQUE INDEX UX_customers_user_id_not_null
            ON dbo.customers(user_id) WHERE user_id IS NOT NULL
        """,
        """
        IF OBJECT_ID(N'dbo.products', N'U') IS NULL
        CREATE TABLE dbo.products (
            id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(255) NOT NULL,
            category NVARCHAR(32) NOT NULL,
            description NVARCHAR(MAX) NOT NULL DEFAULT N'',
            price FLOAT NOT NULL CHECK (price >= 0),
            stock INT NOT NULL DEFAULT 0 CHECK (stock >= 0),
            image_url NVARCHAR(1000) NOT NULL DEFAULT N'',
            icon NVARCHAR(64) NOT NULL DEFAULT N'🐾',
            active BIT NOT NULL DEFAULT 1,
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
            pet_type NVARCHAR(32) NOT NULL DEFAULT N'',
            subcategory NVARCHAR(64) NOT NULL DEFAULT N''
        )
        """,
        """
        IF OBJECT_ID(N'dbo.stock_movements', N'U') IS NULL
        CREATE TABLE dbo.stock_movements (
            id INT IDENTITY(1,1) PRIMARY KEY,
            product_id INT NOT NULL,
            user_id INT NULL,
            movement_type NVARCHAR(20) NOT NULL,
            quantity INT NOT NULL CHECK (quantity > 0),
            unit_cost FLOAT NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
            note NVARCHAR(1000) NOT NULL DEFAULT N'',
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
            FOREIGN KEY (product_id) REFERENCES dbo.products(id),
            FOREIGN KEY (user_id) REFERENCES dbo.users(id) ON DELETE SET NULL
        )
        """,
        """
        IF OBJECT_ID(N'dbo.orders', N'U') IS NULL
        CREATE TABLE dbo.orders (
            id INT IDENTITY(1,1) PRIMARY KEY,
            customer_id INT NULL,
            user_id INT NULL,
            customer_name NVARCHAR(255) NOT NULL,
            phone NVARCHAR(50) NOT NULL,
            address NVARCHAR(1000) NOT NULL DEFAULT N'',
            payment_method NVARCHAR(32) NOT NULL DEFAULT N'cash_on_delivery',
            bank_transfer_method NVARCHAR(16) NOT NULL DEFAULT N'account',
            status NVARCHAR(20) NOT NULL DEFAULT N'pending',
            total FLOAT NOT NULL CHECK (total >= 0),
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
            FOREIGN KEY (customer_id) REFERENCES dbo.customers(id) ON DELETE SET NULL,
            FOREIGN KEY (user_id) REFERENCES dbo.users(id) ON DELETE SET NULL
        )
        """,
        """
        IF OBJECT_ID(N'dbo.order_items', N'U') IS NULL
        CREATE TABLE dbo.order_items (
            id INT IDENTITY(1,1) PRIMARY KEY,
            order_id INT NOT NULL,
            product_id INT NULL,
            product_name NVARCHAR(255) NOT NULL,
            quantity INT NOT NULL CHECK (quantity > 0),
            unit_price FLOAT NOT NULL CHECK (unit_price >= 0),
            FOREIGN KEY (order_id) REFERENCES dbo.orders(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES dbo.products(id) ON DELETE SET NULL
        )
        """,
        """
        IF OBJECT_ID(N'dbo.services', N'U') IS NULL
        CREATE TABLE dbo.services (
            id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(255) NOT NULL,
            description NVARCHAR(MAX) NOT NULL DEFAULT N'',
            price FLOAT NOT NULL CHECK (price >= 0),
            active BIT NOT NULL DEFAULT 1
        )
        """,
        """
        IF OBJECT_ID(N'dbo.appointments', N'U') IS NULL
        CREATE TABLE dbo.appointments (
            id INT IDENTITY(1,1) PRIMARY KEY,
            customer_id INT NULL,
            service_id INT NULL,
            customer_name NVARCHAR(255) NOT NULL,
            phone NVARCHAR(50) NOT NULL,
            pet_name NVARCHAR(255) NOT NULL DEFAULT N'',
            appointment_at DATETIME2 NOT NULL,
            status NVARCHAR(20) NOT NULL DEFAULT N'pending',
            note NVARCHAR(2000) NOT NULL DEFAULT N'',
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
            FOREIGN KEY (customer_id) REFERENCES dbo.customers(id) ON DELETE SET NULL,
            FOREIGN KEY (service_id) REFERENCES dbo.services(id) ON DELETE SET NULL
        )
        """,
        """
        IF OBJECT_ID(N'dbo.customer_messages', N'U') IS NULL
        CREATE TABLE dbo.customer_messages (
            id INT IDENTITY(1,1) PRIMARY KEY,
            user_id INT NULL,
            sender_name NVARCHAR(255) NOT NULL,
            phone NVARCHAR(50) NOT NULL,
            message NVARCHAR(MAX) NOT NULL,
            staff_reply NVARCHAR(2000) NOT NULL DEFAULT N'',
            conversation_token NVARCHAR(128) NULL,
            status NVARCHAR(20) NOT NULL DEFAULT N'new',
            created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
            FOREIGN KEY (user_id) REFERENCES dbo.users(id) ON DELETE SET NULL
        )
        """,
        """
        IF NOT EXISTS (
            SELECT 1 FROM sys.indexes
            WHERE name = N'idx_customer_messages_created'
              AND object_id = OBJECT_ID(N'dbo.customer_messages')
        )
        CREATE INDEX idx_customer_messages_created
            ON dbo.customer_messages(created_at DESC)
        """,
        """
        IF NOT EXISTS (
            SELECT 1 FROM sys.indexes
            WHERE name = N'idx_customer_messages_conversation'
              AND object_id = OBJECT_ID(N'dbo.customer_messages')
        )
        CREATE INDEX idx_customer_messages_conversation
            ON dbo.customer_messages(conversation_token, id)
        """,
    )
    for statement in statements:
        connection.execute(statement)


def initialize_database(database_path=None, seed=True):
    database_path = database_path or os.environ.get(
        "PETSHOP_DATABASE", DEFAULT_DATABASE_PATH
    )
    connection = get_connection(database_path)
    if database_path == MYSQL_DATABASE:
        _initialize_mysql_schema(connection)
        message_columns = {
            row["Field"] for row in connection.execute("SHOW COLUMNS FROM customer_messages").fetchall()
        }
        product_columns = {
            row["Field"] for row in connection.execute("SHOW COLUMNS FROM products").fetchall()
        }
        order_columns = {
            row["Field"] for row in connection.execute("SHOW COLUMNS FROM orders").fetchall()
        }
    elif database_path == SQLSERVER_DATABASE:
        _initialize_sqlserver_schema(connection)
        message_columns = {
            row["COLUMN_NAME"]
            for row in connection.execute(
                """
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'customer_messages'
                """
            ).fetchall()
        }
        product_columns = {
            row["COLUMN_NAME"]
            for row in connection.execute(
                """
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'products'
                """
            ).fetchall()
        }
        order_columns = {
            row["COLUMN_NAME"]
            for row in connection.execute(
                """
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'orders'
                """
            ).fetchall()
        }
    else:
        connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'staff', 'customer')),
            name TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL CHECK (category IN ('pet', 'food', 'accessory')),
            description TEXT NOT NULL DEFAULT '',
            price REAL NOT NULL CHECK (price >= 0),
            stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
            image_url TEXT NOT NULL DEFAULT '',
            icon TEXT NOT NULL DEFAULT '🐾',
            active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL REFERENCES products(id),
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            movement_type TEXT NOT NULL CHECK (movement_type IN ('in', 'out', 'adjustment')),
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            unit_cost REAL NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL DEFAULT '',
            payment_method TEXT NOT NULL DEFAULT 'cash_on_delivery',
            bank_transfer_method TEXT NOT NULL DEFAULT 'account',
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'confirmed', 'completed', 'cancelled')),
            total REAL NOT NULL CHECK (total >= 0),
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            unit_price REAL NOT NULL CHECK (unit_price >= 0)
        );

        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price REAL NOT NULL CHECK (price >= 0),
            active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
        );

        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
            service_id INTEGER REFERENCES services(id) ON DELETE SET NULL,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            pet_name TEXT NOT NULL DEFAULT '',
            appointment_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'confirmed', 'completed', 'cancelled')),
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS customer_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            sender_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            message TEXT NOT NULL,
            staff_reply TEXT NOT NULL DEFAULT '',
            conversation_token TEXT,
            status TEXT NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'handled')),
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_customer_messages_created
            ON customer_messages(created_at DESC);
        """
        )

        message_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(customer_messages)")
        }
        product_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(products)")
        }
        order_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(orders)")
        }
    add_column = (
        "ADD"
        if database_path == SQLSERVER_DATABASE
        else "ADD COLUMN"
    )
    if "staff_reply" not in message_columns:
        staff_reply_type = (
            "NVARCHAR(2000)" if database_path == SQLSERVER_DATABASE else "VARCHAR(2000)"
        )
        connection.execute(
            f"ALTER TABLE customer_messages {add_column} staff_reply "
            f"{staff_reply_type} NOT NULL DEFAULT ''"
        )
    if "conversation_token" not in message_columns:
        conversation_type = (
            "NVARCHAR(128)" if database_path == SQLSERVER_DATABASE else "TEXT"
        )
        connection.execute(
            f"ALTER TABLE customer_messages {add_column} conversation_token "
            f"{conversation_type}"
        )
    if database_path not in (MYSQL_DATABASE, SQLSERVER_DATABASE):
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_customer_messages_conversation
            ON customer_messages(conversation_token, id)
            """
        )

    if "pet_type" not in product_columns:
        pet_type = "NVARCHAR(32)" if database_path == SQLSERVER_DATABASE else "VARCHAR(32)"
        connection.execute(
            f"ALTER TABLE products {add_column} pet_type {pet_type} NOT NULL DEFAULT ''"
        )
    if "subcategory" not in product_columns:
        subcategory_type = (
            "NVARCHAR(64)" if database_path == SQLSERVER_DATABASE else "VARCHAR(64)"
        )
        connection.execute(
            f"ALTER TABLE products {add_column} subcategory "
            f"{subcategory_type} NOT NULL DEFAULT ''"
        )
    if "payment_method" not in order_columns:
        payment_method_type = (
            "NVARCHAR(32)" if database_path == SQLSERVER_DATABASE else "VARCHAR(32)"
        )
        connection.execute(
            f"ALTER TABLE orders {add_column} payment_method {payment_method_type} "
            "NOT NULL DEFAULT 'cash_on_delivery'"
        )
    if "bank_transfer_method" not in order_columns:
        bank_method_type = (
            "NVARCHAR(16)" if database_path == SQLSERVER_DATABASE else "VARCHAR(16)"
        )
        connection.execute(
            f"ALTER TABLE orders {add_column} bank_transfer_method "
            f"{bank_method_type} NOT NULL DEFAULT 'account'"
        )

    if not seed:
        connection.commit()
        connection.close()
        return

    if connection.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0] == 0:
        admin_password = os.environ.get("PETSHOP_ADMIN_PASSWORD", "admin123")
        connection.execute(
            """
            INSERT INTO users (username, password_hash, role, name, email)
            VALUES (?, ?, 'admin', ?, ?)
            """,
            ("admin", generate_password_hash(admin_password), "Quản trị viên", "admin@petshop.local"),
        )

    if connection.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        products = [
            ("Mèo Anh lông ngắn", "pet", "Bé mèo hiền lành, khỏe mạnh, đã được chăm sóc và kiểm tra định kỳ.", 4500000, 3, "🐱"),
            ("Chó Corgi", "pet", "Người bạn bốn chân năng động, thân thiện với gia đình.", 8500000, 2, "🐶"),
            ("Hạt dinh dưỡng cho mèo", "food", "Thức ăn cân bằng dinh dưỡng, phù hợp cho mèo trưởng thành.", 245000, 24, "🥣"),
            ("Pate cá hồi", "food", "Pate thơm ngon bổ sung độ ẩm và dưỡng chất cho thú cưng.", 35000, 40, "🐟"),
            ("Vòng cổ thú cưng", "accessory", "Vòng cổ mềm mại, có khóa điều chỉnh kích cỡ.", 120000, 15, "🦴"),
            ("Giường ngủ êm ái", "accessory", "Đệm nằm mềm mại, dễ vệ sinh, nhiều kích thước.", 390000, 8, "🛏️"),
        ]
        connection.executemany(
            """
            INSERT INTO products (name, category, description, price, stock, icon)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            products,
        )

    connection.execute(
        """
        UPDATE products
        SET pet_type = CASE
            WHEN lower(name) LIKE '%mèo%' OR lower(name) LIKE '%meo%'
                 OR lower(name) LIKE '%cat%' THEN 'cat'
            WHEN lower(name) LIKE '%hamster%' OR lower(name) LIKE '%chuột%'
                 OR lower(name) LIKE '%chuot%' THEN 'rodent'
            WHEN lower(name) LIKE '%sóc%' OR lower(name) LIKE '%soc%' THEN 'squirrel'
            WHEN lower(name) LIKE '%nhím%' OR lower(name) LIKE '%nhim%' THEN 'hedgehog'
            WHEN lower(name) LIKE '%chó%' OR lower(name) LIKE '%cho%'
                 OR lower(name) LIKE '%corgi%' OR lower(name) LIKE '%poodle%'
                 OR lower(name) LIKE '%golden%' THEN 'dog'
            ELSE pet_type
        END
        WHERE category = 'pet' AND pet_type = ''
        """
    )
    connection.execute(
        """
        UPDATE products
        SET subcategory = CASE
            WHEN category = 'food' AND (
                lower(name) LIKE '%pate%' OR lower(name) LIKE '%pa tê%'
                OR lower(name) LIKE '%ướt%' OR lower(name) LIKE '%wet%'
            ) THEN 'wet-food'
            WHEN category = 'food' AND (
                lower(name) LIKE '%hamster%' OR lower(name) LIKE '%thú nhỏ%'
                OR lower(name) LIKE '%thỏ%'
            ) THEN 'small-pet-food'
            WHEN category = 'food' AND (
                lower(name) LIKE '%chó%' OR lower(name) LIKE 'chó %'
                OR lower(name) LIKE '%cho chó%' OR lower(name) LIKE '%dog%'
            ) THEN 'dog-food'
            WHEN category = 'food' THEN 'cat-food'
            WHEN category = 'accessory' AND (
                lower(name) LIKE '%giường%' OR lower(name) LIKE '%giuong%'
                OR lower(name) LIKE '%đệm%' OR lower(name) LIKE '%dem%'
            ) THEN 'beds'
            WHEN category = 'accessory' AND (
                lower(name) LIKE '%đồ chơi%' OR lower(name) LIKE '%do choi%'
                OR lower(name) LIKE '%toy%'
            ) THEN 'toys'
            WHEN category = 'accessory' AND (
                lower(name) LIKE '%bát%' OR lower(name) LIKE '%bat ăn%'
                OR lower(name) LIKE '%bình nước%' OR lower(name) LIKE '%bowl%'
            ) THEN 'bowls'
            WHEN category = 'accessory' AND (
                lower(name) LIKE '%lồng%' OR lower(name) LIKE '%long%'
                OR lower(name) LIKE '%túi vận chuyển%' OR lower(name) LIKE '%carrier%'
            ) THEN 'cages-carriers'
            WHEN category = 'accessory' THEN 'collars-leashes'
            ELSE subcategory
        END
        WHERE subcategory = '' AND category IN ('food', 'accessory')
        """
    )
    connection.execute(
        """
        UPDATE products
        SET subcategory = 'cat-food'
        WHERE category = 'food' AND subcategory = 'dog-food'
          AND lower(name) LIKE '%cho mèo%'
        """
    )
    connection.execute(
        """
        UPDATE products
        SET subcategory = 'cat-food'
        WHERE category = 'food' AND subcategory = 'treats'
        """
    )

    pet_products = [
        (
            "Chó Golden Retriever",
            "dog",
            "pet",
            "Bé Golden thân thiện, năng động và cần được vận động, chăm sóc mỗi ngày.",
            12000000,
            2,
            "🐕",
        ),
        (
            "Chó Poodle",
            "dog",
            "pet",
            "Bé Poodle thông minh, lông xoăn mềm và cần được chải chuốt thường xuyên.",
            9500000,
            2,
            "🐩",
        ),
        (
            "Mèo Ba Tư",
            "cat",
            "pet",
            "Bé mèo Ba Tư hiền lành, cần chải lông và chăm sóc mắt đều đặn.",
            7800000,
            2,
            "🐈",
        ),
        (
            "Mèo Anh lông dài",
            "cat",
            "pet",
            "Bé mèo lông dài điềm tĩnh, phù hợp với gia đình có thời gian chăm sóc lông.",
            6900000,
            2,
            "🐈",
        ),
        (
            "Chuột Hamster Bear",
            "rodent",
            "pet",
            "Hamster nhỏ nhắn; cần lồng rộng, vận động và chế độ ăn phù hợp.",
            250000,
            3,
            "🐹",
        ),
        (
            "Sóc cảnh",
            "squirrel",
            "pet",
            "Chỉ tiếp nhận và kinh doanh cá thể có nguồn gốc, giấy tờ hợp pháp; cần tìm hiểu kỹ điều kiện chăm sóc trước khi nuôi.",
            1500000,
            1,
            "🐿️",
        ),
    ]
    for name, pet_type, category, description, price, stock, icon in pet_products:
        connection.execute(
            """
            INSERT INTO products
                (name, pet_type, category, description, price, stock, icon)
            SELECT ?, ?, ?, ?, ?, ?, ?
            WHERE NOT EXISTS (SELECT 1 FROM products WHERE name = ?)
            """,
            (name, pet_type, category, description, price, stock, icon, name),
        )

    product_samples = [
        (
            "Hạt dinh dưỡng cho chó",
            "food",
            "dog-food",
            "Thức ăn khô cân bằng dinh dưỡng cho chó trưởng thành.",
            320000,
            18,
            "🥣",
        ),
        (
            "Thức ăn hamster ngũ cốc",
            "food",
            "small-pet-food",
            "Hỗn hợp thức ăn dành cho hamster và thú nhỏ.",
            85000,
            20,
            "🌾",
        ),
        (
            "Bánh thưởng mềm cho mèo",
            "food",
            "cat-food",
            "Bánh thưởng nhỏ mềm, dùng làm món ăn vặt cho mèo.",
            65000,
            16,
            "🐟",
        ),
        (
            "Đồ chơi bóng và dây cho mèo",
            "accessory",
            "toys",
            "Bộ đồ chơi giúp mèo vận động và vui chơi mỗi ngày.",
            95000,
            12,
            "🧶",
        ),
        (
            "Bát ăn chống trượt",
            "accessory",
            "bowls",
            "Bát ăn có đế chống trượt, dễ vệ sinh sau khi sử dụng.",
            110000,
            10,
            "🥣",
        ),
        (
            "Lồng vận chuyển thú cưng",
            "accessory",
            "cages-carriers",
            "Lồng vận chuyển thông thoáng cho những chuyến đi cùng thú cưng.",
            420000,
            5,
            "🧺",
        ),
        (
            "Dây dắt chó đi dạo",
            "accessory",
            "collars-leashes",
            "Dây dắt chắc chắn, dễ điều chỉnh khi đưa chó ra ngoài.",
            180000,
            9,
            "🦮",
            "/static/images/dog-leash.svg",
        ),
        (
            "Đệm nằm tròn cho mèo",
            "accessory",
            "beds",
            "Đệm tròn mềm mại, tạo chỗ nghỉ ấm áp cho mèo trong nhà.",
            285000,
            7,
            "🛏️",
            "/static/images/cat-cushion.svg",
        ),
        (
            "Trụ cào móng kèm bóng",
            "accessory",
            "toys",
            "Trụ cào chắc chắn kèm bóng treo để mèo cào móng và vui chơi.",
            260000,
            6,
            "🐾",
            "/static/images/cat-scratcher.svg",
        ),
        (
            "Bộ bát ăn inox chân đế",
            "accessory",
            "bowls",
            "Bộ bát inox đựng thức ăn và nước uống, có chân đế chống trượt.",
            195000,
            8,
            "🥣",
            "/static/images/pet-bowls.svg",
        ),
        (
            "Túi đeo vận chuyển mèo",
            "accessory",
            "cages-carriers",
            "Túi vận chuyển có lưới thoáng khí và quai đeo tiện dụng cho mèo.",
            540000,
            4,
            "🧳",
            "/static/images/cat-carrier.svg",
        ),
        (
            "Hạt cho chó con vị gà",
            "food",
            "dog-food",
            "Hạt dinh dưỡng kích thước nhỏ, phù hợp cho chó con đang lớn.",
            275000,
            14,
            "🐶",
        ),
        (
            "Pate cá ngừ cho mèo",
            "food",
            "wet-food",
            "Pate mềm vị cá ngừ, bổ sung độ ẩm cho bữa ăn của mèo.",
            42000,
            25,
            "🐟",
        ),
        (
            "Cỏ khô cho thỏ và thú nhỏ",
            "food",
            "small-pet-food",
            "Cỏ khô giàu chất xơ, phù hợp làm thức ăn cho thỏ và thú nhỏ.",
            95000,
            18,
            "🌿",
        ),
        (
            "Bóng cao su cho chó",
            "accessory",
            "toys",
            "Bóng cao su bền, hỗ trợ chó vận động và chơi đùa mỗi ngày.",
            75000,
            20,
            "🎾",
        ),
        (
            "Vòng cổ điều chỉnh cho mèo",
            "accessory",
            "collars-leashes",
            "Vòng cổ nhẹ có khóa điều chỉnh và chuông nhỏ cho mèo.",
            89000,
            16,
            "🐈",
        ),
        (
            "Nhà gỗ cho hamster",
            "accessory",
            "cages-carriers",
            "Nhà trú ẩn bằng gỗ nhỏ gọn dành cho hamster.",
            125000,
            9,
            "🏠",
        ),
        (
            "Đệm nằm cho chó cỡ vừa",
            "accessory",
            "beds",
            "Đệm êm có vỏ tháo rời để vệ sinh, phù hợp cho chó cỡ vừa.",
            365000,
            7,
            "🛏️",
        ),
    ]
    for product in product_samples:
        name, category, subcategory, description, price, stock, icon = product[:7]
        image_url = product[7] if len(product) > 7 else ""
        connection.execute(
            """
            INSERT INTO products
                (name, category, subcategory, description, price, stock, icon, image_url)
            SELECT ?, ?, ?, ?, ?, ?, ?, ?
            WHERE NOT EXISTS (SELECT 1 FROM products WHERE name = ?)
            """,
            (
                name,
                category,
                subcategory,
                description,
                price,
                stock,
                icon,
                image_url,
                name,
            ),
        )

    accessory_images = (
        ("Đồ chơi bóng và dây cho mèo", "/static/images/cat-toy.svg"),
        ("Bát ăn chống trượt", "/static/images/pet-bowls.svg"),
        ("Lồng vận chuyển thú cưng", "/static/images/cat-carrier.svg"),
        ("Dây dắt chó đi dạo", "/static/images/dog-leash.svg"),
        ("Vòng cổ thú cưng", "/static/images/pet-collar-dog.jpg"),
        ("Giường ngủ êm ái", "/static/images/pet-bed.jpg"),
    )
    connection.executemany(
        """
        UPDATE products SET image_url = ?
        WHERE name = ? AND category = 'accessory' AND image_url = ''
        """,
        ((image_url, name) for name, image_url in accessory_images),
    )

    if connection.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
        connection.executemany(
            "INSERT INTO services (name, description, price) VALUES (?, ?, ?)",
            [
                ("Tắm & vệ sinh", "Tắm sạch, sấy lông và vệ sinh tai, mắt nhẹ nhàng.", 180000),
                ("Cắt tỉa lông", "Tạo kiểu gọn gàng phù hợp với giống và nhu cầu của bé.", 280000),
                ("Chăm sóc móng", "Cắt và vệ sinh móng an toàn bởi nhân viên có kinh nghiệm.", 90000),
            ],
        )

    connection.commit()
    connection.close()
