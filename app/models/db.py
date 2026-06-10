"""数据库连接与建表（默认 SQLite，支持后台切换 MySQL 配置）"""
import os
import sqlite3

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DB_PATH = os.path.join(_PROJECT_ROOT, "database", "app.db")
CONFIG_PATH = os.path.join(_PROJECT_ROOT, "database", "db_config.json")


def _load_db_engine():
    try:
        import json
        if os.path.isfile(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            return cfg.get("engine", "sqlite")
    except Exception:
        pass
    return "sqlite"


def get_connection():
    engine = _load_db_engine()
    if engine == "mysql":
        try:
            import json
            import pymysql
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            conn = pymysql.connect(
                host=cfg.get("host", "127.0.0.1"),
                port=int(cfg.get("port", 3306)),
                user=cfg.get("user", "root"),
                password=cfg.get("password", ""),
                database=cfg.get("database", "volunteer_db"),
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
            )
            return _MySQLConnectionWrapper(conn)
        except Exception:
            pass
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


class _MySQLConnectionWrapper:
    """让 MySQL 连接用法接近 sqlite3（execute/fetchone 等）"""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        sql = sql.replace("?", "%s")
        cur = self._conn.cursor()
        cur.execute(sql, params)
        return _MySQLCursorWrapper(cur)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self._conn.rollback()
        else:
            self._conn.commit()
        self.close()


class _MySQLCursorWrapper:
    def __init__(self, cur):
        self._cur = cur

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    @property
    def lastrowid(self):
        return self._cur.lastrowid


def _ensure_column(conn, table, column, col_def):
    cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS accounts(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'volunteer',
                create_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS organizer_profiles(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL UNIQUE,
                org_name TEXT NOT NULL,
                contact_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT,
                audit_status INTEGER DEFAULT 0,
                audit_opinion TEXT,
                create_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS volunteer_profiles(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL UNIQUE,
                volunteer_no TEXT,
                name TEXT NOT NULL,
                gender TEXT,
                age INTEGER,
                phone TEXT NOT NULL,
                id_number TEXT,
                skills TEXT,
                service_intent TEXT,
                health_cert_path TEXT,
                id_photo_path TEXT,
                audit_status INTEGER DEFAULT 0,
                audit_opinion TEXT,
                total_hours REAL DEFAULT 0,
                create_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activities(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                activity_no TEXT,
                name TEXT NOT NULL,
                activity_time TEXT NOT NULL,
                location TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                checkin_radius REAL DEFAULT 500,
                recruit_count INTEGER DEFAULT 0,
                current_count INTEGER DEFAULT 0,
                status INTEGER DEFAULT 1,
                deadline TEXT NOT NULL,
                task_desc TEXT,
                personnel_req TEXT,
                qr_token TEXT,
                qr_path TEXT,
                publisher_id INTEGER,
                create_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS registrations(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                volunteer_id INTEGER NOT NULL,
                activity_id INTEGER NOT NULL,
                status INTEGER DEFAULT 1,
                audit_status INTEGER DEFAULT 0,
                audit_at TEXT,
                audit_opinion TEXT,
                register_at TEXT NOT NULL DEFAULT(datetime('now')),
                UNIQUE(volunteer_id, activity_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS checkins(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                volunteer_id INTEGER NOT NULL,
                activity_id INTEGER NOT NULL,
                checkin_at TEXT NOT NULL DEFAULT(datetime('now')),
                checkout_at TEXT,
                check_out_status INTEGER DEFAULT 0,
                service_hours REAL DEFAULT 0,
                checkin_latitude REAL,
                checkin_longitude REAL,
                checkout_latitude REAL,
                checkout_longitude REAL,
                UNIQUE(volunteer_id, activity_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS service_records(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                volunteer_id INTEGER NOT NULL,
                activity_id INTEGER NOT NULL,
                checkin_id INTEGER,
                service_hours REAL DEFAULT 0,
                total_hours REAL DEFAULT 0,
                update_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS certificates(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cert_no TEXT,
                volunteer_id INTEGER NOT NULL,
                activity_id INTEGER,
                service_record_id INTEGER,
                cert_path TEXT,
                generate_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluations(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                volunteer_id INTEGER NOT NULL,
                activity_id INTEGER NOT NULL,
                organizer_score INTEGER,
                organizer_comment TEXT,
                volunteer_score INTEGER,
                volunteer_comment TEXT,
                evaluate_at TEXT NOT NULL DEFAULT(datetime('now')),
                UNIQUE(volunteer_id, activity_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS system_configs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                config_key TEXT NOT NULL UNIQUE,
                config_value TEXT,
                description TEXT,
                update_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS operation_logs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                action TEXT NOT NULL,
                detail TEXT,
                create_at TEXT NOT NULL DEFAULT(datetime('now'))
            )
        """)
        _ensure_column(conn, "activities", "service_hours", "REAL DEFAULT 2.0")
        _ensure_column(conn, "checkins", "checkout_at", "TEXT")
        _ensure_column(conn, "checkins", "check_out_status", "INTEGER DEFAULT 0")
        conn.execute(
            "UPDATE checkins SET check_out_status=1, checkout_at=checkin_at "
            "WHERE service_hours > 0 AND (check_out_status IS NULL OR check_out_status=0) "
            "AND checkout_at IS NULL"
        )
    upload_dirs = [
        os.path.join(_PROJECT_ROOT, "uploads", "health"),
        os.path.join(_PROJECT_ROOT, "uploads", "idphoto"),
        os.path.join(_PROJECT_ROOT, "uploads", "qrcode"),
        os.path.join(_PROJECT_ROOT, "uploads", "certificates"),
    ]
    for d in upload_dirs:
        os.makedirs(d, exist_ok=True)
