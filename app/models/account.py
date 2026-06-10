import hashlib
import secrets
import sqlite3
from datetime import datetime

from app.models.db import get_connection


def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000).hex()


class AccountRepository:
    @staticmethod
    def create_account(username, password, role="volunteer"):
        salt = secrets.token_bytes(16)
        pwd_hash = _hash_password(password, salt)
        try:
            with get_connection() as conn:
                cur = conn.execute(
                    "INSERT INTO accounts(username, password_hash, salt, role) VALUES(?,?,?,?)",
                    (username, pwd_hash, salt.hex(), role),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    @staticmethod
    def get_by_username(username):
        with get_connection() as conn:
            row = conn.execute("SELECT * FROM accounts WHERE username=?", (username,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_id(account_id):
        with get_connection() as conn:
            row = conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def verify(username, password):
        row = AccountRepository.get_by_username(username)
        if not row:
            return False
        salt = bytes.fromhex(row["salt"])
        return _hash_password(password, salt) == row["password_hash"]

    @staticmethod
    def list_by_role(role=None):
        with get_connection() as conn:
            if role:
                rows = conn.execute(
                    "SELECT * FROM accounts WHERE role=? ORDER BY id DESC", (role,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM accounts ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


class VolunteerRepository:
    @staticmethod
    def create_profile(account_id, data):
        volunteer_no = "V" + datetime.now().strftime("%Y%m%d") + str(account_id).zfill(4)
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO volunteer_profiles(
                    account_id, volunteer_no, name, gender, age, phone, id_number,
                    skills, service_intent, health_cert_path, id_photo_path, audit_status
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,0)""",
                (
                    account_id, volunteer_no, data["name"], data.get("gender"), data.get("age"),
                    data["phone"], data.get("id_number"), data.get("skills"),
                    data.get("service_intent"), data.get("health_cert_path"),
                    data.get("id_photo_path"),
                ),
            )

    @staticmethod
    def get_by_account_id(account_id):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT v.*, a.username FROM volunteer_profiles v JOIN accounts a ON v.account_id=a.id WHERE v.account_id=?",
                (account_id,),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_id(volunteer_id):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT v.*, a.username FROM volunteer_profiles v JOIN accounts a ON v.account_id=a.id WHERE v.id=?",
                (volunteer_id,),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_pending():
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT v.*, a.username FROM volunteer_profiles v JOIN accounts a ON v.account_id=a.id WHERE v.audit_status=0 ORDER BY v.id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_all(page=1, limit=20, keyword="", skills=None, service_intent=None, audit_status=None):
        offset = (page - 1) * limit
        params = []
        where = "WHERE 1=1"
        if keyword:
            where += " AND (v.name LIKE ? OR v.phone LIKE ? OR v.volunteer_no LIKE ?)"
            params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])
        if skills:
            where += " AND v.skills LIKE ?"
            params.append(f"%{skills}%")
        if service_intent:
            where += " AND v.service_intent LIKE ?"
            params.append(f"%{service_intent}%")
        if audit_status is not None:
            where += " AND v.audit_status=?"
            params.append(audit_status)
        with get_connection() as conn:
            rows = conn.execute(
                f"""SELECT v.*, a.username FROM volunteer_profiles v
                   JOIN accounts a ON v.account_id=a.id
                   {where} ORDER BY v.id DESC LIMIT ? OFFSET ?""",
                params + [limit, offset],
            ).fetchall()
            total = conn.execute(
                f"""SELECT COUNT(1) as cnt FROM volunteer_profiles v
                   JOIN accounts a ON v.account_id=a.id {where}""",
                params,
            ).fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def get_skill_options():
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT skills FROM volunteer_profiles WHERE skills IS NOT NULL AND skills != ''"
            ).fetchall()
        skills = set()
        for row in rows:
            for s in row["skills"].split(","):
                s = s.strip()
                if s:
                    skills.add(s)
        return sorted(list(skills))

    @staticmethod
    def get_intent_options():
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT service_intent FROM volunteer_profiles WHERE service_intent IS NOT NULL AND service_intent != ''"
            ).fetchall()
        intents = set()
        for row in rows:
            for i in row["service_intent"].split(","):
                i = i.strip()
                if i:
                    intents.add(i)
        return sorted(list(intents))

    @staticmethod
    def audit(volunteer_id, status, opinion=""):
        with get_connection() as conn:
            conn.execute(
                "UPDATE volunteer_profiles SET audit_status=?, audit_opinion=? WHERE id=?",
                (status, opinion, volunteer_id),
            )

    @staticmethod
    def update_profile(volunteer_id, data):
        with get_connection() as conn:
            conn.execute(
                """UPDATE volunteer_profiles SET name=?, gender=?, age=?, phone=?, id_number=?,
                   skills=?, service_intent=? WHERE id=?""",
                (
                    data["name"], data.get("gender"), data.get("age"), data["phone"],
                    data.get("id_number"), data.get("skills"), data.get("service_intent"), volunteer_id,
                ),
            )

    @staticmethod
    def add_hours(volunteer_id, hours):
        with get_connection() as conn:
            conn.execute(
                "UPDATE volunteer_profiles SET total_hours=total_hours+? WHERE id=?",
                (hours, volunteer_id),
            )


class OrganizerRepository:
    @staticmethod
    def create_profile(account_id, data):
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO organizer_profiles(
                    account_id, org_name, contact_name, phone, address, audit_status
                ) VALUES(?,?,?,?,?,0)""",
                (
                    account_id, data["org_name"], data["contact_name"],
                    data["phone"], data.get("address", ""),
                ),
            )

    @staticmethod
    def get_by_account_id(account_id):
        with get_connection() as conn:
            row = conn.execute(
                """SELECT o.*, a.username FROM organizer_profiles o
                   JOIN accounts a ON o.account_id=a.id WHERE o.account_id=?""",
                (account_id,),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_id(organizer_id):
        with get_connection() as conn:
            row = conn.execute(
                """SELECT o.*, a.username FROM organizer_profiles o
                   JOIN accounts a ON o.account_id=a.id WHERE o.id=?""",
                (organizer_id,),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_pending():
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT o.*, a.username FROM organizer_profiles o
                   JOIN accounts a ON o.account_id=a.id
                   WHERE o.audit_status=0 ORDER BY o.id DESC"""
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_all(page=1, limit=20, keyword=""):
        offset = (page - 1) * limit
        with get_connection() as conn:
            if keyword:
                rows = conn.execute(
                    """SELECT o.*, a.username FROM organizer_profiles o
                       JOIN accounts a ON o.account_id=a.id
                       WHERE o.org_name LIKE ? OR o.contact_name LIKE ? OR o.phone LIKE ?
                       ORDER BY o.id DESC LIMIT ? OFFSET ?""",
                    (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%", limit, offset),
                ).fetchall()
                total = conn.execute(
                    """SELECT COUNT(1) as cnt FROM organizer_profiles
                       WHERE org_name LIKE ? OR contact_name LIKE ? OR phone LIKE ?""",
                    (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"),
                ).fetchone()["cnt"]
            else:
                rows = conn.execute(
                    """SELECT o.*, a.username FROM organizer_profiles o
                       JOIN accounts a ON o.account_id=a.id ORDER BY o.id DESC LIMIT ? OFFSET ?""",
                    (limit, offset),
                ).fetchall()
                total = conn.execute("SELECT COUNT(1) as cnt FROM organizer_profiles").fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def audit(organizer_id, status, opinion=""):
        with get_connection() as conn:
            conn.execute(
                "UPDATE organizer_profiles SET audit_status=?, audit_opinion=? WHERE id=?",
                (status, opinion, organizer_id),
            )
