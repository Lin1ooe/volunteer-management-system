import secrets
import sqlite3
from datetime import datetime

from app.models.db import get_connection


class ActivityRepository:
    @staticmethod
    def create(data, publisher_id):
        activity_no = "A" + datetime.now().strftime("%Y%m%d%H%M%S")
        qr_token = secrets.token_urlsafe(16)
        with get_connection() as conn:
            cur = conn.execute(
                """INSERT INTO activities(
                    activity_no, name, activity_time, location, latitude, longitude,
                    checkin_radius, recruit_count, deadline, task_desc, personnel_req,
                    qr_token, publisher_id, status, service_hours
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                (
                    activity_no, data["name"], data["activity_time"], data["location"],
                    float(data.get("latitude") or 0), float(data.get("longitude") or 0),
                    float(data.get("checkin_radius") or 500),
                    int(data.get("recruit_count", 0)), data["deadline"],
                    data.get("task_desc", ""), data.get("personnel_req", ""),
                    qr_token, publisher_id, float(data.get("service_hours") or 2.0),
                ),
            )
            return cur.lastrowid, qr_token

    @staticmethod
    def update_qr_path(activity_id, qr_path):
        with get_connection() as conn:
            conn.execute("UPDATE activities SET qr_path=? WHERE id=?", (qr_path, activity_id))

    @staticmethod
    def get_by_id(activity_id):
        with get_connection() as conn:
            row = conn.execute("SELECT * FROM activities WHERE id=?", (activity_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_token(token):
        with get_connection() as conn:
            row = conn.execute("SELECT * FROM activities WHERE qr_token=?", (token,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_by_publisher(publisher_id, page=1, limit=20, keyword=""):
        offset = (page - 1) * limit
        params = [publisher_id]
        where = "WHERE publisher_id=?"
        if keyword:
            where += " AND (name LIKE ? OR location LIKE ?)"
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        with get_connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM activities {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
            total = conn.execute(
                f"SELECT COUNT(1) as cnt FROM activities {where}", params
            ).fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def list_all(page=1, limit=20, keyword="", status=None, location=None, min_hours=None, max_hours=None):
        offset = (page - 1) * limit
        params = []
        where = "WHERE 1=1"
        if keyword:
            where += " AND (name LIKE ? OR location LIKE ? OR task_desc LIKE ?)"
            params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])
        if status is not None:
            where += " AND status=?"
            params.append(status)
        if location:
            where += " AND location LIKE ?"
            params.append(f"%{location}%")
        if min_hours is not None:
            where += " AND service_hours >= ?"
            params.append(min_hours)
        if max_hours is not None:
            where += " AND service_hours <= ?"
            params.append(max_hours)
        with get_connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM activities {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
            total = conn.execute(
                f"SELECT COUNT(1) as cnt FROM activities {where}", params
            ).fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def get_location_options():
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT location FROM activities WHERE location IS NOT NULL AND location != ''"
            ).fetchall()
        return sorted([row["location"] for row in rows])

    @staticmethod
    def get_stats():
        with get_connection() as conn:
            total = conn.execute("SELECT COUNT(1) as c FROM activities").fetchone()["c"]
            active = conn.execute(
                "SELECT COUNT(1) as c FROM activities WHERE status=1"
            ).fetchone()["c"]
            completed = conn.execute(
                "SELECT COUNT(1) as c FROM activities WHERE status=0"
            ).fetchone()["c"]
            cancelled = conn.execute(
                "SELECT COUNT(1) as c FROM activities WHERE status=2"
            ).fetchone()["c"]
        return {"total": total, "active": active, "completed": completed, "cancelled": cancelled}

    @staticmethod
    def list_open(keyword="", location=None, min_hours=None, max_hours=None):
        params = []
        where = "WHERE status=1 AND datetime(deadline) >= datetime('now')"
        if keyword:
            where += " AND (name LIKE ? OR location LIKE ? OR task_desc LIKE ?)"
            params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])
        if location:
            where += " AND location LIKE ?"
            params.append(f"%{location}%")
        if min_hours is not None:
            where += " AND service_hours >= ?"
            params.append(min_hours)
        if max_hours is not None:
            where += " AND service_hours <= ?"
            params.append(max_hours)
        with get_connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM activities {where} ORDER BY activity_time ASC", params
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def update(activity_id, data):
        with get_connection() as conn:
            conn.execute(
                """UPDATE activities SET name=?, activity_time=?, location=?, latitude=?,
                   longitude=?, checkin_radius=?, recruit_count=?, deadline=?,
                   task_desc=?, personnel_req=?, service_hours=? WHERE id=?""",
                (
                    data["name"], data["activity_time"], data["location"],
                    float(data.get("latitude") or 0), float(data.get("longitude") or 0),
                    float(data.get("checkin_radius") or 500),
                    int(data.get("recruit_count", 0)), data["deadline"],
                    data.get("task_desc", ""), data.get("personnel_req", ""),
                    float(data.get("service_hours") or 2.0), activity_id,
                ),
            )

    @staticmethod
    def set_status(activity_id, status):
        with get_connection() as conn:
            conn.execute("UPDATE activities SET status=? WHERE id=?", (status, activity_id))

    @staticmethod
    def delete(activity_id, force=False):
        activity = ActivityRepository.get_by_id(activity_id)
        if not activity:
            return False, "活动不存在"
        with get_connection() as conn:
            checkin_cnt = conn.execute(
                "SELECT COUNT(1) as c FROM checkins WHERE activity_id=?", (activity_id,)
            ).fetchone()["c"]
            if checkin_cnt and not force:
                return False, "已有签到记录，无法删除（可取消活动）"
            if checkin_cnt:
                rows = conn.execute(
                    "SELECT volunteer_id, service_hours FROM checkins WHERE activity_id=?",
                    (activity_id,),
                ).fetchall()
                for row in rows:
                    conn.execute(
                        "UPDATE volunteer_profiles SET total_hours=MAX(0, total_hours-?) WHERE id=?",
                        (row["service_hours"], row["volunteer_id"]),
                    )
                conn.execute("DELETE FROM evaluations WHERE activity_id=?", (activity_id,))
                conn.execute("DELETE FROM certificates WHERE activity_id=?", (activity_id,))
                conn.execute("DELETE FROM service_records WHERE activity_id=?", (activity_id,))
                conn.execute("DELETE FROM checkins WHERE activity_id=?", (activity_id,))
            conn.execute("DELETE FROM registrations WHERE activity_id=?", (activity_id,))
            conn.execute("DELETE FROM activities WHERE id=?", (activity_id,))
        return True, "活动已删除"

    @staticmethod
    def increment_count(activity_id, delta=1):
        with get_connection() as conn:
            conn.execute(
                "UPDATE activities SET current_count=current_count+? WHERE id=?",
                (delta, activity_id),
            )

    @staticmethod
    def refresh_statuses():
        with get_connection() as conn:
            conn.execute(
                "UPDATE activities SET status=0 WHERE status=1 AND datetime(deadline) < datetime('now')"
            )


class RegistrationRepository:
    @staticmethod
    def _deadline_passed(activity):
        try:
            return datetime.strptime(activity["deadline"], "%Y-%m-%d %H:%M") < datetime.now()
        except (ValueError, TypeError):
            return False

    @staticmethod
    def get_registration(volunteer_id, activity_id):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM registrations WHERE volunteer_id=? AND activity_id=?",
                (volunteer_id, activity_id),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def register(volunteer_id, activity_id):
        ActivityRepository.refresh_statuses()
        activity = ActivityRepository.get_by_id(activity_id)
        if not activity or activity["status"] != 1:
            return False, "活动不可报名"
        if RegistrationRepository._deadline_passed(activity):
            return False, "报名已截止"
        if activity["recruit_count"] and activity["current_count"] >= activity["recruit_count"]:
            return False, "报名人数已满"
        existing = RegistrationRepository.get_registration(volunteer_id, activity_id)
        if existing:
            if existing.get("status") == 1:
                return False, "您已报名该活动"
            with get_connection() as conn:
                conn.execute(
                    "UPDATE registrations SET status=1, audit_status=0, audit_at=NULL, audit_opinion=NULL, register_at=datetime('now') WHERE id=?",
                    (existing["id"],),
                )
            ActivityRepository.increment_count(activity_id)
            return True, "报名成功，等待组织方审核"
        try:
            with get_connection() as conn:
                conn.execute(
                    "INSERT INTO registrations(volunteer_id, activity_id, status, audit_status) VALUES(?,?,1,0)",
                    (volunteer_id, activity_id),
                )
            ActivityRepository.increment_count(activity_id)
            return True, "报名成功，等待组织方审核"
        except sqlite3.IntegrityError:
            return False, "您已报名该活动"

    @staticmethod
    def cancel(volunteer_id, activity_id):
        reg = RegistrationRepository.get_registration(volunteer_id, activity_id)
        if not reg or reg.get("status") != 1:
            return False, "未找到有效报名记录"
        with get_connection() as conn:
            chk = conn.execute(
                "SELECT id FROM checkins WHERE volunteer_id=? AND activity_id=?",
                (volunteer_id, activity_id),
            ).fetchone()
            if chk:
                return False, "已签到，无法取消报名"
            conn.execute("UPDATE registrations SET status=0 WHERE id=?", (reg["id"],))
        ActivityRepository.increment_count(activity_id, -1)
        return True, "已取消报名"

    @staticmethod
    def audit(registration_id, status, opinion=""):
        from datetime import datetime
        with get_connection() as conn:
            conn.execute(
                """UPDATE registrations SET audit_status=?, audit_opinion=?, audit_at=? WHERE id=?""",
                (status, opinion, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), registration_id),
            )
        return True, "审核完成"

    @staticmethod
    def list_pending_audit(activity_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT r.*, v.name as volunteer_name, v.phone, v.volunteer_no, v.skills, v.service_intent
                   FROM registrations r
                   JOIN volunteer_profiles v ON r.volunteer_id=v.id
                   WHERE r.activity_id=? AND r.status=1 AND r.audit_status=0
                   ORDER BY r.id DESC""",
                (activity_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_by_volunteer(volunteer_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT r.*, a.name as activity_name, a.activity_time, a.location, a.status as activity_status,
                          CASE
                            WHEN c.id IS NULL THEN 0
                            WHEN c.check_out_status=1 THEN 2
                            ELSE 1
                          END as checkin_status,
                          c.checkin_at, c.checkout_at, c.service_hours as checkin_hours
                   FROM registrations r JOIN activities a ON r.activity_id=a.id
                   LEFT JOIN checkins c ON c.volunteer_id=r.volunteer_id AND c.activity_id=r.activity_id
                   WHERE r.volunteer_id=? ORDER BY r.id DESC""",
                (volunteer_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def is_registered_and_approved(volunteer_id, activity_id):
        reg = RegistrationRepository.get_registration(volunteer_id, activity_id)
        return bool(reg and reg.get("status") == 1 and reg.get("audit_status") == 1)

    @staticmethod
    def list_all(page=1, limit=50, keyword=""):
        offset = (page - 1) * limit
        with get_connection() as conn:
            if keyword:
                rows = conn.execute(
                    """SELECT r.*, v.name as volunteer_name, v.phone, v.volunteer_no,
                              a.name as activity_name, a.activity_time, a.location
                       FROM registrations r
                       JOIN volunteer_profiles v ON r.volunteer_id=v.id
                       JOIN activities a ON r.activity_id=a.id
                       WHERE v.name LIKE ? OR v.phone LIKE ? OR a.name LIKE ?
                       ORDER BY r.id DESC LIMIT ? OFFSET ?""",
                    (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%", limit, offset),
                ).fetchall()
                total = conn.execute(
                    """SELECT COUNT(1) as cnt FROM registrations r
                       JOIN volunteer_profiles v ON r.volunteer_id=v.id
                       JOIN activities a ON r.activity_id=a.id
                       WHERE v.name LIKE ? OR v.phone LIKE ? OR a.name LIKE ?""",
                    (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"),
                ).fetchone()["cnt"]
            else:
                rows = conn.execute(
                    """SELECT r.*, v.name as volunteer_name, v.phone, v.volunteer_no,
                              a.name as activity_name, a.activity_time, a.location
                       FROM registrations r
                       JOIN volunteer_profiles v ON r.volunteer_id=v.id
                       JOIN activities a ON r.activity_id=a.id
                       ORDER BY r.id DESC LIMIT ? OFFSET ?""",
                    (limit, offset),
                ).fetchall()
                total = conn.execute("SELECT COUNT(1) as cnt FROM registrations").fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def stats():
        with get_connection() as conn:
            total = conn.execute("SELECT COUNT(1) as c FROM registrations").fetchone()["c"]
            active = conn.execute(
                "SELECT COUNT(1) as c FROM registrations WHERE status=1"
            ).fetchone()["c"]
            cancelled = conn.execute(
                "SELECT COUNT(1) as c FROM registrations WHERE status=0"
            ).fetchone()["c"]
        return {"total": total, "active": active, "cancelled": cancelled}

    @staticmethod
    def list_by_activity(activity_id, active_only=False):
        with get_connection() as conn:
            where = "WHERE r.activity_id=?"
            if active_only:
                where += " AND r.status=1"
            rows = conn.execute(
                f"""SELECT r.*, v.name as volunteer_name, v.phone, v.volunteer_no
                   FROM registrations r JOIN volunteer_profiles v ON r.volunteer_id=v.id
                   {where} ORDER BY r.id DESC""",
                (activity_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def is_registered(volunteer_id, activity_id):
        reg = RegistrationRepository.get_registration(volunteer_id, activity_id)
        return bool(reg and reg.get("status") == 1)

    @staticmethod
    def list_waiting_checkin():
        """获取已报名但尚未签到的志愿者列表"""
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT r.*, v.name as volunteer_name, v.phone, v.volunteer_no,
                          a.name as activity_name, a.activity_time, a.location, a.publisher_id
                   FROM registrations r
                   JOIN volunteer_profiles v ON r.volunteer_id=v.id
                   JOIN activities a ON r.activity_id=a.id
                   WHERE r.status=1 AND a.status=1
                     AND NOT EXISTS (
                         SELECT 1 FROM checkins c
                         WHERE c.volunteer_id=r.volunteer_id AND c.activity_id=r.activity_id
                     )
                   ORDER BY a.activity_time, a.id DESC"""
            ).fetchall()
        result = [dict(r) for r in rows]
        for r in result:
            r["audit_status"] = 1
        return result
