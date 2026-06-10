import math
from datetime import datetime, timedelta

from app.models.account import VolunteerRepository
from app.models.activity import ActivityRepository, RegistrationRepository
from app.models.db import get_connection


class CheckinRepository:
    @staticmethod
    def _parse_dt(value):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return datetime.strptime(value, fmt)
            except (ValueError, TypeError):
                continue
        return None

    @staticmethod
    def _in_checkin_window(activity):
        act_time = CheckinRepository._parse_dt(activity.get("activity_time"))
        if not act_time:
            return True
        now = datetime.now()
        if now < act_time - timedelta(hours=2):
            return False
        if now > act_time + timedelta(hours=24):
            return False
        return True

    @staticmethod
    def _calc_hours(checkin_at, activity):
        planned = float(activity.get("service_hours") or 2.0)
        start = CheckinRepository._parse_dt(checkin_at)
        if not start:
            return planned
        actual = (datetime.now() - start).total_seconds() / 3600
        return round(max(0.5, min(actual, planned * 2)), 1)

    @staticmethod
    def _distance(lat1, lon1, lat2, lon2):
        if not all([lat1, lon1, lat2, lon2]):
            return None
        R = 6371000
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lon2 - lon1)
        a = math.sin(delta_phi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda/2)**2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        return R * c

    @staticmethod
    def _is_within_radius(activity, lat, lon):
        act_lat = activity.get("latitude")
        act_lon = activity.get("longitude")
        if not act_lat or not act_lon:
            return True, None
        if not lat or not lon:
            return True, None
        distance = CheckinRepository._distance(act_lat, act_lon, lat, lon)
        radius = float(activity.get("checkin_radius") or 500)
        return distance <= radius, round(distance, 1)

    @staticmethod
    def get_record(volunteer_id, activity_id):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM checkins WHERE volunteer_id=? AND activity_id=?",
                (volunteer_id, activity_id),
            ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def checkin(volunteer_id, activity_id, latitude=None, longitude=None):
        activity = ActivityRepository.get_by_id(activity_id)
        if not activity:
            return False, "活动不存在"
        if activity["status"] != 1:
            return False, "活动已结束或已取消，无法签到"
        if not CheckinRepository._in_checkin_window(activity):
            return False, "不在签到时间范围内（活动开始前2小时至结束后24小时）"
        reg = RegistrationRepository.get_registration(volunteer_id, activity_id)
        if not reg or reg.get("status") != 1:
            return False, "未报名该活动，无法签到"
        if reg.get("audit_status") != 1:
            return False, "报名审核未通过，请等待组织方审核"
        within_radius, distance = CheckinRepository._is_within_radius(activity, latitude, longitude)
        if not within_radius and distance:
            return False, f"距离活动地点太远（{distance}米），请到达活动现场后签到"
        existing = CheckinRepository.get_record(volunteer_id, activity_id)
        if existing:
            if existing.get("check_out_status") == 1:
                return False, "已完成签退，请勿重复操作"
            return False, "已签到，请完成签退"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO checkins(
                    volunteer_id, activity_id, checkin_at, service_hours, check_out_status,
                    checkin_latitude, checkin_longitude
                ) VALUES(?,?,?,?,0,?,?)""",
                (volunteer_id, activity_id, now_str, 0, latitude, longitude),
            )
        return True, "签到成功，活动结束后请签退"

    @staticmethod
    def checkout(volunteer_id, activity_id, latitude=None, longitude=None):
        activity = ActivityRepository.get_by_id(activity_id)
        if not activity:
            return False, "活动不存在"
        record = CheckinRepository.get_record(volunteer_id, activity_id)
        if not record:
            return False, "尚未签到，无法签退"
        if record.get("check_out_status") == 1:
            return False, "已完成签退"
        within_radius, distance = CheckinRepository._is_within_radius(activity, latitude, longitude)
        if not within_radius and distance:
            return False, f"距离活动地点太远（{distance}米），请到达活动现场后签退"
        hours = CheckinRepository._calc_hours(record["checkin_at"], activity)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with get_connection() as conn:
            conn.execute(
                """UPDATE checkins SET checkout_at=?, service_hours=?, check_out_status=1,
                   checkout_latitude=?, checkout_longitude=? WHERE id=?""",
                (now_str, hours, latitude, longitude, record["id"]),
            )
            profile = VolunteerRepository.get_by_id(volunteer_id)
            new_total = (profile.get("total_hours") or 0) + hours
            conn.execute(
                """INSERT INTO service_records(
                    volunteer_id, activity_id, checkin_id, service_hours, total_hours, update_at
                ) VALUES(?,?,?,?,?,?)""",
                (volunteer_id, activity_id, record["id"], hours, new_total, now_str),
            )
        VolunteerRepository.add_hours(volunteer_id, hours)
        return True, f"签退成功，本次服务 {hours} 小时"

    @staticmethod
    def seed_checkout(volunteer_id, activity_id, hours, checkin_at=None, checkout_at=None):
        """演示数据：直接写入已完成签到签退记录"""
        activity = ActivityRepository.get_by_id(activity_id)
        if not activity:
            return False
        checkin_at = checkin_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        checkout_at = checkout_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        existing = CheckinRepository.get_record(volunteer_id, activity_id)
        if existing and existing.get("check_out_status") == 1:
            return True
        with get_connection() as conn:
            if existing:
                conn.execute(
                    """UPDATE checkins SET checkin_at=?, checkout_at=?, service_hours=?,
                       check_out_status=1 WHERE id=?""",
                    (checkin_at, checkout_at, hours, existing["id"]),
                )
                cid = existing["id"]
            else:
                cur = conn.execute(
                    """INSERT INTO checkins(
                        volunteer_id, activity_id, checkin_at, checkout_at,
                        service_hours, check_out_status
                    ) VALUES(?,?,?,?,?,1)""",
                    (volunteer_id, activity_id, checkin_at, checkout_at, hours),
                )
                cid = cur.lastrowid
            sr = conn.execute(
                "SELECT id FROM service_records WHERE checkin_id=?", (cid,),
            ).fetchone()
            if not sr:
                profile = conn.execute(
                    "SELECT total_hours FROM volunteer_profiles WHERE id=?", (volunteer_id,),
                ).fetchone()
                new_total = (profile["total_hours"] or 0) + hours
                conn.execute(
                    """INSERT INTO service_records(
                        volunteer_id, activity_id, checkin_id, service_hours, total_hours, update_at
                    ) VALUES(?,?,?,?,?,?)""",
                    (volunteer_id, activity_id, cid, hours, new_total, checkout_at),
                )
                conn.execute(
                    "UPDATE volunteer_profiles SET total_hours=total_hours+? WHERE id=?",
                    (hours, volunteer_id),
                )
        return True

    @staticmethod
    def list_by_activity(activity_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT c.*, v.name as volunteer_name, v.phone, v.volunteer_no, a.name as activity_name
                   FROM checkins c
                   JOIN volunteer_profiles v ON c.volunteer_id=v.id
                   JOIN activities a ON c.activity_id=a.id
                   WHERE c.activity_id=?
                   ORDER BY c.id DESC""",
                (activity_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_by_volunteer(volunteer_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT c.*, a.name as activity_name, a.activity_time, a.location, a.status as activity_status
                   FROM checkins c JOIN activities a ON c.activity_id=a.id
                   WHERE c.volunteer_id=? ORDER BY c.id DESC""",
                (volunteer_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_all(page=1, limit=20, keyword=""):
        offset = (page - 1) * limit
        with get_connection() as conn:
            if keyword:
                rows = conn.execute(
                    """SELECT c.*, v.name as volunteer_name, v.phone, a.name as activity_name, a.activity_time
                       FROM checkins c
                       JOIN volunteer_profiles v ON c.volunteer_id=v.id
                       JOIN activities a ON c.activity_id=a.id
                       WHERE v.name LIKE ? OR a.name LIKE ? OR v.phone LIKE ?
                       ORDER BY c.id DESC LIMIT ? OFFSET ?""",
                    (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%", limit, offset),
                ).fetchall()
                total = conn.execute(
                    """SELECT COUNT(1) as cnt FROM checkins c
                       JOIN volunteer_profiles v ON c.volunteer_id=v.id
                       JOIN activities a ON c.activity_id=a.id
                       WHERE v.name LIKE ? OR a.name LIKE ? OR v.phone LIKE ?""",
                    (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"),
                ).fetchone()["cnt"]
            else:
                rows = conn.execute(
                    """SELECT c.*, v.name as volunteer_name, v.phone, a.name as activity_name, a.activity_time
                       FROM checkins c
                       JOIN volunteer_profiles v ON c.volunteer_id=v.id
                       JOIN activities a ON c.activity_id=a.id
                       ORDER BY c.id DESC LIMIT ? OFFSET ?""",
                    (limit, offset),
                ).fetchall()
                total = conn.execute("SELECT COUNT(1) as cnt FROM checkins").fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def stats():
        with get_connection() as conn:
            total = conn.execute("SELECT COUNT(1) as c FROM checkins").fetchone()["c"]
            checked_in = conn.execute(
                "SELECT COUNT(1) as c FROM checkins WHERE check_out_status=0"
            ).fetchone()["c"]
            checked_out = conn.execute(
                "SELECT COUNT(1) as c FROM checkins WHERE check_out_status=1"
            ).fetchone()["c"]
        return {"total": total, "checked_in": checked_in, "checked_out": checked_out}

    @staticmethod
    def list_checked_in_with_info():
        """获取已签到但未签退的志愿者列表"""
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT c.*, v.name as volunteer_name, v.phone, v.volunteer_no,
                          a.name as activity_name, a.activity_time, a.location, a.publisher_id
                   FROM checkins c
                   JOIN volunteer_profiles v ON c.volunteer_id=v.id
                   JOIN activities a ON c.activity_id=a.id
                   WHERE c.check_out_status=0
                   ORDER BY c.checkin_at DESC"""
            ).fetchall()
        return [dict(r) for r in rows]
