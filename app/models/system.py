import json
import os
from datetime import datetime

from app.models.db import CONFIG_PATH, get_connection


class SystemConfigRepository:
    @staticmethod
    def get(key, default=None):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT config_value FROM system_configs WHERE config_key=?", (key,)
            ).fetchone()
        return row["config_value"] if row else default

    @staticmethod
    def set(key, value, description=""):
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO system_configs(config_key, config_value, description, update_at)
                   VALUES(?,?,?,?)
                   ON CONFLICT(config_key) DO UPDATE SET config_value=excluded.config_value,
                   description=excluded.description, update_at=excluded.update_at""",
                (key, value, description, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )

    @staticmethod
    def get_db_config():
        if os.path.isfile(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"engine": "sqlite"}

    @staticmethod
    def save_db_config(cfg):
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        SystemConfigRepository.set("db_engine", cfg.get("engine", "sqlite"), "数据库引擎")


class OperationLogRepository:
    @staticmethod
    def log(user_id, username, action, detail=""):
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO operation_logs(user_id, username, action, detail) VALUES(?,?,?,?)",
                (user_id, username, action, detail),
            )

    @staticmethod
    def list_recent(limit=50):
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM operation_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
