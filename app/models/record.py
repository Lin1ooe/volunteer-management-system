import os
from datetime import datetime

from app.models.db import get_connection, _PROJECT_ROOT


class ServiceRecordRepository:
    @staticmethod
    def list_by_volunteer(volunteer_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT sr.*, a.name as activity_name, a.activity_time, a.location
                   FROM service_records sr JOIN activities a ON sr.activity_id=a.id
                   WHERE sr.volunteer_id=? ORDER BY sr.id DESC""",
                (volunteer_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def volunteer_stats(volunteer_id):
        with get_connection() as conn:
            row = conn.execute(
                """SELECT COALESCE(SUM(service_hours), 0) as total_hours,
                          COUNT(1) as record_count,
                          COUNT(DISTINCT activity_id) as activity_count
                   FROM service_records WHERE volunteer_id=?""",
                (volunteer_id,),
            ).fetchone()
        return {
            "total_hours": round(row["total_hours"] or 0, 1),
            "record_count": row["record_count"] or 0,
            "activity_count": row["activity_count"] or 0,
        }

    @staticmethod
    def list_all(page=1, limit=20, keyword=""):
        offset = (page - 1) * limit
        with get_connection() as conn:
            if keyword:
                rows = conn.execute(
                    """SELECT sr.*, v.name as volunteer_name, a.name as activity_name
                       FROM service_records sr
                       JOIN volunteer_profiles v ON sr.volunteer_id=v.id
                       JOIN activities a ON sr.activity_id=a.id
                       WHERE v.name LIKE ? OR a.name LIKE ?
                       ORDER BY sr.id DESC LIMIT ? OFFSET ?""",
                    (f"%{keyword}%", f"%{keyword}%", limit, offset),
                ).fetchall()
                total = conn.execute(
                    """SELECT COUNT(1) as cnt FROM service_records sr
                       JOIN volunteer_profiles v ON sr.volunteer_id=v.id
                       JOIN activities a ON sr.activity_id=a.id
                       WHERE v.name LIKE ? OR a.name LIKE ?""",
                    (f"%{keyword}%", f"%{keyword}%"),
                ).fetchone()["cnt"]
            else:
                rows = conn.execute(
                    """SELECT sr.*, v.name as volunteer_name, a.name as activity_name
                       FROM service_records sr
                       JOIN volunteer_profiles v ON sr.volunteer_id=v.id
                       JOIN activities a ON sr.activity_id=a.id
                       ORDER BY sr.id DESC LIMIT ? OFFSET ?""",
                    (limit, offset),
                ).fetchall()
                total = conn.execute("SELECT COUNT(1) as cnt FROM service_records").fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def stats():
        with get_connection() as conn:
            total_hours = conn.execute("SELECT COALESCE(SUM(service_hours),0) as s FROM service_records").fetchone()["s"]
            activity_count = conn.execute("SELECT COUNT(DISTINCT activity_id) as c FROM service_records").fetchone()["c"]
            volunteer_count = conn.execute("SELECT COUNT(DISTINCT volunteer_id) as c FROM service_records").fetchone()["c"]
            record_count = conn.execute("SELECT COUNT(1) as c FROM service_records").fetchone()["c"]
        return {
            "total_hours": round(total_hours or 0, 1),
            "record_activity_count": activity_count or 0,
            "record_volunteer_count": volunteer_count or 0,
            "record_count": record_count or 0,
        }

    @staticmethod
    def stats_by_month():
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT strftime('%Y-%m', update_at) as month,
                          COUNT(1) as record_count,
                          SUM(service_hours) as total_hours,
                          COUNT(DISTINCT volunteer_id) as volunteer_count
                   FROM service_records
                   GROUP BY month ORDER BY month DESC LIMIT 12"""
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def stats_by_activity():
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT a.name as activity_name, a.activity_no,
                          COUNT(DISTINCT sr.volunteer_id) as volunteer_count,
                          SUM(sr.service_hours) as total_hours
                   FROM service_records sr
                   JOIN activities a ON sr.activity_id=a.id
                   GROUP BY sr.activity_id
                   ORDER BY total_hours DESC LIMIT 10"""
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def stats_by_volunteer(top_n=10):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT v.name as volunteer_name, v.volunteer_no,
                          COUNT(DISTINCT sr.activity_id) as activity_count,
                          SUM(sr.service_hours) as total_hours
                   FROM service_records sr
                   JOIN volunteer_profiles v ON sr.volunteer_id=v.id
                   GROUP BY sr.volunteer_id
                   ORDER BY total_hours DESC LIMIT ?""",
                (top_n,),
            ).fetchall()
        return [dict(r) for r in rows]


class CertificateRepository:
    @staticmethod
    def create(volunteer_id, activity_id, service_record_id, cert_path):
        cert_no = "C" + datetime.now().strftime("%Y%m%d%H%M%S") + str(volunteer_id)
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO certificates(cert_no, volunteer_id, activity_id, service_record_id, cert_path)
                   VALUES(?,?,?,?,?)""",
                (cert_no, volunteer_id, activity_id, service_record_id, cert_path),
            )
            return cert_no

    @staticmethod
    def list_by_volunteer(volunteer_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT c.*, a.name as activity_name FROM certificates c
                   LEFT JOIN activities a ON c.activity_id=a.id
                   WHERE c.volunteer_id=? ORDER BY c.id DESC""",
                (volunteer_id,),
            ).fetchall()
        return [dict(r) for r in rows]


class EvaluationRepository:
    @staticmethod
    def list_eligible_for_volunteer(volunteer_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT c.activity_id, a.name as activity_name, a.activity_time,
                          e.volunteer_score, e.volunteer_comment, e.organizer_score, e.organizer_comment
                   FROM checkins c
                   JOIN activities a ON c.activity_id=a.id
                   LEFT JOIN evaluations e ON e.volunteer_id=c.volunteer_id AND e.activity_id=c.activity_id
                   WHERE c.volunteer_id=? AND c.check_out_status=1
                   ORDER BY c.checkout_at DESC""",
                (volunteer_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def has_checked_in(volunteer_id, activity_id):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT id FROM checkins WHERE volunteer_id=? AND activity_id=? AND check_out_status=1",
                (volunteer_id, activity_id),
            ).fetchone()
        return row is not None

    @staticmethod
    def save(volunteer_id, activity_id, data):
        with get_connection() as conn:
            existing = conn.execute(
                "SELECT id FROM evaluations WHERE volunteer_id=? AND activity_id=?",
                (volunteer_id, activity_id),
            ).fetchone()
            if existing:
                conn.execute(
                    """UPDATE evaluations SET
                       volunteer_score=COALESCE(?, volunteer_score),
                       volunteer_comment=COALESCE(?, volunteer_comment),
                       organizer_score=COALESCE(?, organizer_score),
                       organizer_comment=COALESCE(?, organizer_comment),
                       evaluate_at=datetime('now') WHERE volunteer_id=? AND activity_id=?""",
                    (
                        data.get("volunteer_score"), data.get("volunteer_comment"),
                        data.get("organizer_score"), data.get("organizer_comment"),
                        volunteer_id, activity_id,
                    ),
                )
            else:
                conn.execute(
                    """INSERT INTO evaluations(
                        volunteer_id, activity_id, volunteer_score, volunteer_comment,
                        organizer_score, organizer_comment
                    ) VALUES(?,?,?,?,?,?)""",
                    (
                        volunteer_id, activity_id,
                        data.get("volunteer_score"), data.get("volunteer_comment"),
                        data.get("organizer_score"), data.get("organizer_comment"),
                    ),
                )

    @staticmethod
    def list_by_volunteer(volunteer_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT e.*, a.name as activity_name FROM evaluations e
                   JOIN activities a ON e.activity_id=a.id
                   WHERE e.volunteer_id=? ORDER BY e.id DESC""",
                (volunteer_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_by_publisher(publisher_id):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT e.*, v.name as volunteer_name, v.phone, a.name as activity_name
                   FROM evaluations e
                   JOIN volunteer_profiles v ON e.volunteer_id=v.id
                   JOIN activities a ON e.activity_id=a.id
                   WHERE a.publisher_id=?
                   ORDER BY e.id DESC""",
                (publisher_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_all(page=1, limit=20):
        offset = (page - 1) * limit
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT e.*, v.name as volunteer_name, a.name as activity_name
                   FROM evaluations e
                   JOIN volunteer_profiles v ON e.volunteer_id=v.id
                   JOIN activities a ON e.activity_id=a.id
                   ORDER BY e.id DESC LIMIT ? OFFSET ?""",
                (limit, offset),
            ).fetchall()
            total = conn.execute("SELECT COUNT(1) as cnt FROM evaluations").fetchone()["cnt"]
        return [dict(r) for r in rows], total

    @staticmethod
    def stats():
        with get_connection() as conn:
            total = conn.execute("SELECT COUNT(1) as c FROM evaluations").fetchone()["c"]
            avg_organizer = conn.execute(
                "SELECT COALESCE(AVG(organizer_score),0) as s FROM evaluations WHERE organizer_score IS NOT NULL"
            ).fetchone()["s"]
            avg_volunteer = conn.execute(
                "SELECT COALESCE(AVG(volunteer_score),0) as s FROM evaluations WHERE volunteer_score IS NOT NULL"
            ).fetchone()["s"]
            org_eval_count = conn.execute(
                "SELECT COUNT(1) as c FROM evaluations WHERE organizer_score IS NOT NULL"
            ).fetchone()["c"]
            vol_eval_count = conn.execute(
                "SELECT COUNT(1) as c FROM evaluations WHERE volunteer_score IS NOT NULL"
            ).fetchone()["c"]
        return {
            "total": total or 0,
            "avg_organizer_score": round(avg_organizer or 0, 1),
            "avg_volunteer_score": round(avg_volunteer or 0, 1),
            "organizer_eval_count": org_eval_count or 0,
            "volunteer_eval_count": vol_eval_count or 0,
        }

    @staticmethod
    def analyze():
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT e.*, a.name as activity_name, a.publisher_id, o.org_name as publisher_name
                   FROM evaluations e
                   JOIN activities a ON e.activity_id=a.id
                   LEFT JOIN organizer_profiles o ON a.publisher_id=o.account_id
                   ORDER BY e.id DESC"""
            ).fetchall()
        records = [dict(r) for r in rows]
        issues = {
            "organization": [],
            "environment": [],
            "communication": [],
            "scheduling": [],
            "other": [],
        }
        volunteer_issues = {
            "attitude": [],
            "punctuality": [],
            "ability": [],
            "teamwork": [],
            "other": [],
        }
        for r in records:
            if r.get("volunteer_comment"):
                comment = r["volunteer_comment"]
                if any(w in comment for w in ["组织", "安排", "管理", "组织方"]):
                    issues["organization"].append({"activity": r["activity_name"], "comment": comment})
                elif any(w in comment for w in ["环境", "场地", "设施"]):
                    issues["environment"].append({"activity": r["activity_name"], "comment": comment})
                elif any(w in comment for w in ["沟通", "通知", "信息"]):
                    issues["communication"].append({"activity": r["activity_name"], "comment": comment})
                elif any(w in comment for w in ["时间", "时间安排", "准时"]):
                    issues["scheduling"].append({"activity": r["activity_name"], "comment": comment})
                else:
                    issues["other"].append({"activity": r["activity_name"], "comment": comment})
            if r.get("organizer_comment"):
                comment = r["organizer_comment"]
                if any(w in comment for w in ["态度", "积极性", "热情"]):
                    volunteer_issues["attitude"].append({"activity": r["activity_name"], "comment": comment})
                elif any(w in comment for w in ["准时", "迟到", "早退"]):
                    volunteer_issues["punctuality"].append({"activity": r["activity_name"], "comment": comment})
                elif any(w in comment for w in ["能力", "技能", "专业"]):
                    volunteer_issues["ability"].append({"activity": r["activity_name"], "comment": comment})
                elif any(w in comment for w in ["团队", "协作", "配合"]):
                    volunteer_issues["teamwork"].append({"activity": r["activity_name"], "comment": comment})
                else:
                    volunteer_issues["other"].append({"activity": r["activity_name"], "comment": comment})
        suggestions = []
        if len(issues["organization"]) >= 3:
            suggestions.append("活动组织方面存在较多问题，建议加强活动前的准备工作和现场协调能力")
        if len(issues["environment"]) >= 3:
            suggestions.append("活动环境/场地设施需要改善，建议提前检查并改善活动场地条件")
        if len(issues["communication"]) >= 3:
            suggestions.append("信息沟通存在不足，建议建立更有效的通知渠道和信息发布机制")
        if len(issues["scheduling"]) >= 3:
            suggestions.append("时间安排需要优化，建议合理安排活动时间并提前通知参与者")
        if len(volunteer_issues["attitude"]) >= 3:
            suggestions.append("部分志愿者服务态度需要改进，建议加强志愿者培训和激励机制")
        if len(volunteer_issues["punctuality"]) >= 3:
            suggestions.append("志愿者准时性存在问题，建议加强时间观念教育和签到管理")
        if len(volunteer_issues["ability"]) >= 3:
            suggestions.append("志愿者专业能力有待提升，建议开展针对性培训和技能提升活动")
        if len(volunteer_issues["teamwork"]) >= 3:
            suggestions.append("团队协作能力需要加强，建议组织团队建设活动和协作培训")
        if not suggestions:
            suggestions.append("评价数据良好，继续保持当前工作方式")
        return {
            "issues": issues,
            "volunteer_issues": volunteer_issues,
            "suggestions": suggestions,
        }
