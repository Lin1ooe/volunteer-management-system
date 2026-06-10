import json
import os
import re
from datetime import datetime

import tornado.web

from app.controllers.base import BaseHandler
from app.models.account import VolunteerRepository
from app.models.activity import ActivityRepository, RegistrationRepository
from app.models.checkin import CheckinRepository
from app.models.record import CertificateRepository, EvaluationRepository, ServiceRecordRepository
from app.models.system import SystemConfigRepository
from app.services.pdf_export import export_certificate_pdf
from app.services.qrcode_gen import generate_activity_qr

_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")


def _parse_activity_datetime(value):
    value = (value or "").strip()
    if not _DATETIME_RE.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _validate_activity_payload(handler):
    name = handler.get_argument("name", "").strip()
    activity_time = handler.get_argument("activity_time", "").strip()
    location = handler.get_argument("location", "").strip()
    recruit_count = handler.get_argument("recruit_count", "").strip()
    deadline = handler.get_argument("deadline", "").strip()
    task_desc = handler.get_argument("task_desc", "").strip()
    if not name:
        return {"code": 1, "msg": "请填写活动名称", "field": "name"}
    if not _parse_activity_datetime(activity_time):
        return {"code": 1, "msg": "活动时间格式不正确，请按 YYYY-MM-DD HH:mm 填写", "field": "activity_time"}
    if not location:
        return {"code": 1, "msg": "请填写活动地点", "field": "location"}
    try:
        recruit_num = int(recruit_count)
        if recruit_num < 1:
            raise ValueError
    except ValueError:
        return {"code": 1, "msg": "招募人数须为正整数", "field": "recruit_count"}
    if not _parse_activity_datetime(deadline):
        return {"code": 1, "msg": "报名截止时间格式不正确，请按 YYYY-MM-DD HH:mm 填写", "field": "deadline"}
    if _parse_activity_datetime(deadline) >= _parse_activity_datetime(activity_time):
        return {"code": 1, "msg": "报名截止时间须早于活动时间", "field": "deadline"}
    if not task_desc:
        return {"code": 1, "msg": "请填写任务说明", "field": "task_desc"}
    try:
        service_hours = float(handler.get_argument("service_hours", "2") or 2)
        if service_hours <= 0 or service_hours > 24:
            raise ValueError
    except ValueError:
        return {"code": 1, "msg": "服务时长须在 0.5~24 小时之间", "field": "service_hours"}
    return {
        "code": 0,
        "data": {
            "name": name,
            "activity_time": activity_time,
            "location": location,
            "recruit_count": recruit_num,
            "deadline": deadline,
            "task_desc": task_desc,
            "personnel_req": handler.get_argument("personnel_req", "").strip(),
            "service_hours": service_hours,
        },
    }


def _parse_score(value, default=5):
    try:
        score = int(value)
        if 1 <= score <= 5:
            return score
    except (TypeError, ValueError):
        pass
    return default


def _get_owned_activity(handler, activity_id, allow_admin=False):
    activity = ActivityRepository.get_by_id(activity_id)
    if not activity:
        return None, {"code": 1, "msg": "活动不存在"}
    user = handler.current_user
    if allow_admin and user.get("role") == "admin":
        return activity, None
    if user.get("role") == "organizer" and activity["publisher_id"] != user["id"]:
        return None, {"code": 1, "msg": "只能操作自己发布的活动"}
    return activity, None


def _create_activity_with_qr(data, publisher_id):
    aid, token = ActivityRepository.create(data, publisher_id)
    upload_dir = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "uploads", "qrcode")
    qr_path, _ = generate_activity_qr(token, upload_dir)
    rel = os.path.join("uploads", "qrcode", os.path.basename(qr_path)).replace("\\", "/")
    ActivityRepository.update_qr_path(aid, rel)
    return aid


class OrganizerApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        action = self.get_argument("action", "list")
        if action == "pending":
            from app.models.account import OrganizerRepository
            return self.write({"code": 0, "data": OrganizerRepository.list_pending()})
        from app.models.account import OrganizerRepository
        page = int(self.get_argument("page", 1))
        limit = int(self.get_argument("limit", 20))
        keyword = self.get_argument("keyword", "")
        rows, total = OrganizerRepository.list_all(page, limit, keyword)
        self.write({"code": 0, "data": {"list": rows, "total": total}})

    @tornado.web.authenticated
    def post(self):
        if not self.require_admin():
            return
        from app.models.account import OrganizerRepository
        action = self.get_argument("action", "")
        if action == "audit":
            oid = int(self.get_argument("id", 0))
            status = int(self.get_argument("status", 1))
            opinion = self.get_argument("opinion", "")
            OrganizerRepository.audit(oid, status, opinion)
            self.log_op("审核组织方", f"id={oid}, status={status}")
            return self.write({"code": 0, "msg": "审核完成"})
        self.write({"code": 1, "msg": "未知操作"})


class VolunteerApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        action = self.get_argument("action", "list")
        if action == "pending":
            return self.write({"code": 0, "data": VolunteerRepository.list_pending()})
        if action == "options":
            return self.write({
                "code": 0,
                "data": {
                    "skills": VolunteerRepository.get_skill_options(),
                    "intents": VolunteerRepository.get_intent_options(),
                }
            })
        page = int(self.get_argument("page", 1))
        limit = int(self.get_argument("limit", 20))
        keyword = self.get_argument("keyword", "")
        skills = self.get_argument("skills", "")
        service_intent = self.get_argument("service_intent", "")
        audit_status = self.get_argument("audit_status", "")
        audit_status = int(audit_status) if audit_status else None
        rows, total = VolunteerRepository.list_all(
            page, limit, keyword, skills, service_intent, audit_status
        )
        self.write({"code": 0, "data": {"list": rows, "total": total}})

    @tornado.web.authenticated
    def post(self):
        action = self.get_argument("action", "")
        if action == "profile":
            if not self.require_volunteer():
                return
            vid = self.current_user.get("volunteer_id")
            if not vid:
                return self.write({"code": 1, "msg": "未找到志愿者信息"})
            data = {
                "name": self.get_argument("name", "").strip(),
                "gender": self.get_argument("gender", "").strip(),
                "birth_date": self.get_argument("birth_date", "").strip(),
                "phone": self.get_argument("phone", "").strip(),
                "college": self.get_argument("college", "").strip(),
                "major": self.get_argument("major", "").strip(),
                "grade": self.get_argument("grade", "").strip(),
                "skills": self.get_argument("skills", "").strip(),
                "service_intent": self.get_argument("service_intent", "").strip(),
                "intro": self.get_argument("intro", "").strip(),
            }
            if not data["name"]:
                return self.write({"code": 1, "msg": "请填写姓名"})
            if not data["phone"]:
                return self.write({"code": 1, "msg": "请填写手机号"})
            VolunteerRepository.update_profile(vid, data)
            return self.write({"code": 0, "msg": "更新成功"})
        if not self.require_admin():
            return
        vid = int(self.get_argument("id", 0))
        if action == "audit":
            status = int(self.get_argument("status", 1))
            opinion = self.get_argument("opinion", "")
            VolunteerRepository.audit(vid, status, opinion)
            self.log_op("审核志愿者", f"id={vid}, status={status}")
            return self.write({"code": 0, "msg": "审核完成"})
        if action == "update":
            VolunteerRepository.update_profile(vid, {
                "name": self.get_argument("name"),
                "gender": self.get_argument("gender", ""),
                "age": int(self.get_argument("age", 0) or 0),
                "phone": self.get_argument("phone"),
                "id_number": self.get_argument("id_number", ""),
                "skills": self.get_argument("skills", ""),
                "service_intent": self.get_argument("service_intent", ""),
            })
            return self.write({"code": 0, "msg": "更新成功"})
        self.write({"code": 1, "msg": "未知操作"})


class ActivityApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        action = self.get_argument("action", "list")
        user = self.current_user
        if action == "open":
            ActivityRepository.refresh_statuses()
            keyword = self.get_argument("keyword", "")
            location = self.get_argument("location", "")
            min_hours = self.get_argument("min_hours", "")
            max_hours = self.get_argument("max_hours", "")
            min_hours = float(min_hours) if min_hours else None
            max_hours = float(max_hours) if max_hours else None
            rows = ActivityRepository.list_open(keyword, location, min_hours, max_hours)
            if user.get("role") == "volunteer" and user.get("volunteer_id"):
                vid = user["volunteer_id"]
                for row in rows:
                    reg = RegistrationRepository.get_registration(vid, row["id"])
                    row["registered"] = bool(reg and reg.get("status") == 1)
                    row["registration_status"] = reg.get("status") if reg else None
            return self.write({"code": 0, "data": rows})
        if action == "options":
            return self.write({
                "code": 0,
                "data": {
                    "locations": ActivityRepository.get_location_options(),
                    "stats": ActivityRepository.get_stats(),
                }
            })
        if action == "active":
            ActivityRepository.refresh_statuses()
            rows = ActivityRepository.list_open()
            return self.write({"code": 0, "data": {"list": rows}})
        page = int(self.get_argument("page", 1))
        limit = int(self.get_argument("limit", 20))
        keyword = self.get_argument("keyword", "")
        location = self.get_argument("location", "")
        min_hours = self.get_argument("min_hours", "")
        max_hours = self.get_argument("max_hours", "")
        status = self.get_argument("status", "")
        min_hours = float(min_hours) if min_hours else None
        max_hours = float(max_hours) if max_hours else None
        status = int(status) if status else None
        if user.get("role") == "admin":
            rows, total = ActivityRepository.list_all(
                page, limit, keyword, status, location, min_hours, max_hours
            )
        elif user.get("role") == "organizer":
            if not self.require_organizer():
                return
            rows, total = ActivityRepository.list_by_publisher(user["id"], page, limit, keyword)
        else:
            rows = ActivityRepository.list_open()
            total = len(rows)
        self.write({"code": 0, "data": {"list": rows, "total": total}})

    @tornado.web.authenticated
    def post(self):
        action = self.get_argument("action", "")
        user = self.current_user
        if action == "create":
            if user.get("role") == "organizer":
                if not self.require_organizer():
                    return
            elif user.get("role") == "admin":
                if not self.require_admin():
                    return
            else:
                return self.write({"code": 1, "msg": "无权限发布活动"})
            check = _validate_activity_payload(self)
            if check["code"] != 0:
                return self.write(check)
            data = check["data"]
            aid = _create_activity_with_qr(data, user["id"])
            self.log_op("发布活动", data["name"])
            return self.write({"code": 0, "msg": "发布成功", "id": aid})
        if action == "update":
            if not self.require_organizer():
                return
            aid = int(self.get_argument("id", 0))
            activity, err = _get_owned_activity(self, aid)
            if err:
                return self.write(err)
            if activity["status"] != 1:
                return self.write({"code": 1, "msg": "仅进行中的活动可编辑"})
            check = _validate_activity_payload(self)
            if check["code"] != 0:
                return self.write(check)
            data = check["data"]
            if data["recruit_count"] < int(activity.get("current_count") or 0):
                return self.write({
                    "code": 1,
                    "msg": "招募人数不能少于已报名人数",
                    "field": "recruit_count",
                })
            ActivityRepository.update(aid, data)
            self.log_op("编辑活动", data["name"])
            return self.write({"code": 0, "msg": "更新成功"})
        if action == "status":
            if user.get("role") == "organizer":
                if not self.require_organizer():
                    return
                aid = int(self.get_argument("id", 0))
                activity, err = _get_owned_activity(self, aid)
                if err:
                    return self.write(err)
            elif user.get("role") == "admin":
                if not self.require_admin():
                    return
                aid = int(self.get_argument("id", 0))
                activity = ActivityRepository.get_by_id(aid)
                if not activity:
                    return self.write({"code": 1, "msg": "活动不存在"})
            else:
                return self.write({"code": 1, "msg": "无权限"})
            status = int(self.get_argument("status", 0))
            if status == 2 and activity["status"] != 1:
                return self.write({"code": 1, "msg": "活动已结束或已取消"})
            ActivityRepository.set_status(aid, status)
            msg = "活动已取消" if status == 2 else "状态已更新"
            if status == 2:
                self.log_op("取消活动", activity["name"])
            return self.write({"code": 0, "msg": msg})
        if action == "delete":
            aid = int(self.get_argument("id", 0))
            force = user.get("role") == "admin"
            if user.get("role") == "admin":
                if not self.require_admin():
                    return
                activity = ActivityRepository.get_by_id(aid)
            elif user.get("role") == "organizer":
                if not self.require_organizer():
                    return
                activity, err = _get_owned_activity(self, aid)
                if err:
                    return self.write(err)
            else:
                return self.write({"code": 1, "msg": "无权限"})
            if not activity:
                return self.write({"code": 1, "msg": "活动不存在"})
            ok, msg = ActivityRepository.delete(aid, force=force)
            if ok:
                self.log_op("删除活动", activity["name"])
            return self.write({"code": 0 if ok else 1, "msg": msg})
        self.write({"code": 1, "msg": "未知操作"})


class RegistrationApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        activity_id = int(self.get_argument("activity_id", 0) or 0)
        action = self.get_argument("action", "")
        if action == "pending" and user.get("role") == "organizer":
            if not self.require_organizer():
                return
            if not activity_id:
                return self.write({"code": 1, "msg": "请指定活动ID"})
            activity, err = _get_owned_activity(self, activity_id)
            if err:
                return self.write(err)
            rows = RegistrationRepository.list_pending_audit(activity_id)
            return self.write({"code": 0, "data": rows})
        if action == "pending_checkin":
            # 获取可签到、已签到待签退的志愿者列表（管理员和组织方可用）
            if user.get("role") == "admin":
                if not self.require_admin():
                    return
            elif user.get("role") == "organizer":
                if not self.require_organizer():
                    return
            else:
                return self.write({"code": 1, "msg": "无权限"})
            pending = RegistrationRepository.list_waiting_checkin()
            checked_in = CheckinRepository.list_checked_in_with_info()
            # 组织方只能看到自己发布的活动的志愿者
            if user.get("role") == "organizer":
                pending = list(filter(lambda x: x.get("publisher_id") == user["id"], pending))
                checked_in = list(filter(lambda x: x.get("publisher_id") == user["id"], checked_in))
            return self.write({"code": 0, "data": {"pending": pending, "checked_in": checked_in}})
        if activity_id and user.get("role") == "admin":
            rows = RegistrationRepository.list_by_activity(activity_id)
            return self.write({"code": 0, "data": rows, "stats": RegistrationRepository.stats()})
        if activity_id and user.get("role") == "organizer":
            if not self.require_organizer():
                return
            activity, err = _get_owned_activity(self, activity_id)
            if err:
                return self.write(err)
            rows = RegistrationRepository.list_by_activity(activity_id)
            return self.write({"code": 0, "data": rows})
        if user.get("role") == "admin":
            page = int(self.get_argument("page", 1))
            keyword = self.get_argument("keyword", "")
            rows, total = RegistrationRepository.list_all(page, 50, keyword)
            return self.write({
                "code": 0,
                "data": {"list": rows, "total": total, "stats": RegistrationRepository.stats()},
            })
        if user.get("role") == "volunteer":
            vid = self.volunteer_profile_id(user)
            rows = RegistrationRepository.list_by_volunteer(vid) if vid else []
        else:
            rows = []
        self.write({"code": 0, "data": rows})

    @tornado.web.authenticated
    def post(self):
        user = self.current_user
        action = self.get_argument("action", "register")
        aid = int(self.get_argument("activity_id", 0))
        if action == "audit":
            if user.get("role") == "organizer":
                if not self.require_organizer():
                    return
                activity, err = _get_owned_activity(self, aid)
                if err:
                    return self.write(err)
            elif user.get("role") == "admin":
                if not self.require_admin():
                    return
                if not ActivityRepository.get_by_id(aid):
                    return self.write({"code": 1, "msg": "活动不存在"})
            else:
                return self.write({"code": 1, "msg": "无权限"})
            rid = int(self.get_argument("registration_id", 0))
            status = int(self.get_argument("status", 1))
            opinion = self.get_argument("opinion", "")
            ok, msg = RegistrationRepository.audit(rid, status, opinion)
            if ok:
                self.log_op("审核报名", f"activity_id={aid}, registration_id={rid}, status={status}")
            return self.write({"code": 0 if ok else 1, "msg": msg})
        if not self.require_volunteer():
            return
        vid = self.current_user["volunteer_id"]
        if action == "cancel":
            ok, msg = RegistrationRepository.cancel(vid, aid)
            if ok:
                self.log_op("取消报名", f"activity_id={aid}")
            return self.write({"code": 0 if ok else 1, "msg": msg})
        ok, msg = RegistrationRepository.register(vid, aid)
        if ok:
            self.log_op("活动报名", f"activity_id={aid}")
        self.write({"code": 0 if ok else 1, "msg": msg})


class CheckinApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        activity_id = int(self.get_argument("activity_id", 0) or 0)
        if user.get("role") == "volunteer":
            vid = user.get("volunteer_id")
            rows = CheckinRepository.list_by_volunteer(vid) if vid else []
        elif activity_id and user.get("role") == "admin":
            rows = CheckinRepository.list_by_activity(activity_id)
        elif activity_id and user.get("role") == "organizer":
            if not self.require_organizer():
                return
            activity, err = _get_owned_activity(self, activity_id)
            if err:
                return self.write(err)
            rows = CheckinRepository.list_by_activity(activity_id)
        elif user.get("role") == "admin":
            page = int(self.get_argument("page", 1))
            keyword = self.get_argument("keyword", "")
            rows, total = CheckinRepository.list_all(page, 50, keyword)
            return self.write({
                "code": 0,
                "data": {"list": rows, "total": total, "stats": CheckinRepository.stats()},
            })
        else:
            rows = []
        self.write({"code": 0, "data": rows})

    @tornado.web.authenticated
    def post(self):
        user = self.current_user
        action = self.get_argument("action", "checkin")
        is_admin = user.get("role") == "admin"
        is_organizer = user.get("role") == "organizer"

        # 管理员/组织方代签逻辑
        if is_admin or (is_organizer and action in ('admin_checkin', 'admin_checkout')):
            if not self.require_admin() and not self.require_organizer():
                return
            activity_id = int(self.get_argument("activity_id", 0) or 0)
            volunteer_id = int(self.get_argument("volunteer_id", 0) or 0)
            if not activity_id or not volunteer_id:
                return self.write({"code": 1, "msg": "缺少活动或志愿者信息"})
            activity = ActivityRepository.get_by_id(activity_id)
            if not activity:
                return self.write({"code": 1, "msg": "活动不存在"})
            # 组织方仅能操作自己发布的活动
            if is_organizer and activity.get("publisher_id") != user["id"]:
                return self.write({"code": 1, "msg": "只能管理自己发布的活动"})
            if action == "admin_checkout":
                ok, msg = CheckinRepository.checkout(volunteer_id, activity_id, None, None)
                if ok:
                    self.log_op("代签退", f"{activity['name']} - {volunteer_id}")
            else:
                ok, msg = CheckinRepository.checkin(volunteer_id, activity_id, None, None)
                if ok:
                    self.log_op("代签到", f"{activity['name']} - {volunteer_id}")
            return self.write({"code": 0 if ok else 1, "msg": msg, "activity_name": activity["name"]})

        # 志愿者自行签到逻辑
        if not self.require_volunteer():
            return
        token = self.get_argument("token", "").strip()
        activity_id = int(self.get_argument("activity_id", 0) or 0)
        latitude = self.get_argument("latitude", "")
        longitude = self.get_argument("longitude", "")
        latitude = float(latitude) if latitude else None
        longitude = float(longitude) if longitude else None
        activity = None
        if token:
            activity = ActivityRepository.get_by_token(token)
        elif activity_id:
            activity = ActivityRepository.get_by_id(activity_id)
        if not activity:
            return self.write({"code": 1, "msg": "无效的签到码或未选择活动"})
        vid = self.current_user["volunteer_id"]
        if action == "checkout":
            ok, msg = CheckinRepository.checkout(vid, activity["id"], latitude, longitude)
            if ok:
                self.log_op("活动签退", activity["name"])
        else:
            ok, msg = CheckinRepository.checkin(vid, activity["id"], latitude, longitude)
            if ok:
                self.log_op("活动签到", activity["name"])
        self.write({"code": 0 if ok else 1, "msg": msg, "activity_name": activity["name"]})


class RecordApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        action = self.get_argument("action", "list")
        if action == "export_cert":
            if not self.require_volunteer():
                return
            profile = user.get("volunteer") or VolunteerRepository.get_by_account_id(user["id"])
            if not profile or not profile.get("total_hours"):
                return self.write({"code": 1, "msg": "暂无服务记录，无法生成证书"})
            pdf = export_certificate_pdf(profile["name"], profile["volunteer_no"], profile["total_hours"])
            base = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir)
            cert_dir = os.path.join(base, "uploads", "certificates")
            os.makedirs(cert_dir, exist_ok=True)
            fname = f"cert_{profile['volunteer_no']}_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
            cert_path = os.path.join(cert_dir, fname)
            with open(cert_path, "wb") as f:
                f.write(pdf)
            rel_path = os.path.join("uploads", "certificates", fname).replace("\\", "/")
            records = ServiceRecordRepository.list_by_volunteer(user["volunteer_id"])
            sr_id = records[0]["id"] if records else None
            CertificateRepository.create(
                user["volunteer_id"], None, sr_id, rel_path,
            )
            self.set_header("Content-Type", "application/pdf")
            self.set_header("Content-Disposition", 'attachment; filename="certificate.pdf"')
            return self.write(pdf)
        if action == "stats" and user.get("role") == "admin":
            if not self.require_admin():
                return
            return self.write({
                "code": 0,
                "data": {
                    "summary": ServiceRecordRepository.stats(),
                    "by_month": ServiceRecordRepository.stats_by_month(),
                    "by_activity": ServiceRecordRepository.stats_by_activity(),
                    "top_volunteers": ServiceRecordRepository.stats_by_volunteer(10),
                }
            })
        if user.get("role") == "admin":
            page = int(self.get_argument("page", 1))
            rows, total = ServiceRecordRepository.list_all(page, 20, self.get_argument("keyword", ""))
        else:
            vid = user.get("volunteer_id")
            rows = ServiceRecordRepository.list_by_volunteer(vid) if vid else []
            total = len(rows)
        certs = []
        if user.get("role") == "volunteer" and user.get("volunteer_id"):
            certs = CertificateRepository.list_by_volunteer(user["volunteer_id"])
        self.write({"code": 0, "data": {"list": rows, "total": total, "certificates": certs, "stats": ServiceRecordRepository.stats()}})


class EvaluationApiHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        action = self.get_argument("action", "list")
        if action == "eligible" and user.get("role") == "volunteer":
            vid = user.get("volunteer_id")
            rows = EvaluationRepository.list_eligible_for_volunteer(vid) if vid else []
            return self.write({"code": 0, "data": rows})
        if action == "stats" and user.get("role") == "admin":
            if not self.require_admin():
                return
            return self.write({
                "code": 0,
                "data": {
                    "stats": EvaluationRepository.stats(),
                    "analysis": EvaluationRepository.analyze(),
                }
            })
        if user.get("role") == "admin":
            rows, total = EvaluationRepository.list_all()
        elif user.get("role") == "organizer":
            if not self.require_organizer():
                return
            rows = EvaluationRepository.list_by_publisher(user["id"])
            total = len(rows)
        else:
            vid = user.get("volunteer_id")
            rows = EvaluationRepository.list_by_volunteer(vid) if vid else []
            total = len(rows)
        self.write({"code": 0, "data": {"list": rows, "total": total}})

    @tornado.web.authenticated
    def post(self):
        user = self.current_user
        aid = int(self.get_argument("activity_id", 0))
        data = {}
        if user.get("role") == "volunteer":
            if not self.require_volunteer():
                return
            if not aid:
                return self.write({"code": 1, "msg": "请选择活动"})
            if not ActivityRepository.get_by_id(aid):
                return self.write({"code": 1, "msg": "活动不存在"})
            if not EvaluationRepository.has_checked_in(user["volunteer_id"], aid):
                return self.write({"code": 1, "msg": "仅已完成签退的活动可评价"})
            data["volunteer_score"] = _parse_score(self.get_argument("volunteer_score", 5))
            data["volunteer_comment"] = self.get_argument("volunteer_comment", "").strip()
            EvaluationRepository.save(user["volunteer_id"], aid, data)
            self.log_op("提交活动评价", f"activity_id={aid}")
            return self.write({"code": 0, "msg": "评价已提交"})
        if user.get("role") == "organizer":
            if not self.require_organizer():
                return
            activity, err = _get_owned_activity(self, aid)
            if err:
                return self.write(err)
            vid = int(self.get_argument("volunteer_id", 0))
            if not EvaluationRepository.has_checked_in(vid, aid):
                return self.write({"code": 1, "msg": "仅可对已完成签退的志愿者评价"})
            data["organizer_score"] = _parse_score(self.get_argument("organizer_score", 5))
            data["organizer_comment"] = self.get_argument("organizer_comment", "").strip()
            EvaluationRepository.save(vid, aid, data)
            self.log_op("评价志愿者", f"activity_id={aid}, volunteer_id={vid}")
            return self.write({"code": 0, "msg": "评价已保存"})
        self.write({"code": 1, "msg": "无权限"})


class SystemApiHandler(BaseHandler):
    @tornado.web.authenticated
    def post(self):
        if not self.require_admin():
            return
        cfg = {
            "engine": self.get_argument("engine", "sqlite"),
            "host": self.get_argument("host", "127.0.0.1"),
            "port": int(self.get_argument("port", 3306) or 3306),
            "user": self.get_argument("user", "root"),
            "password": self.get_argument("password", ""),
            "database": self.get_argument("database", "volunteer_db"),
        }
        SystemConfigRepository.save_db_config(cfg)
        self.log_op("修改数据库配置", cfg["engine"])
        self.write({"code": 0, "msg": "数据库配置已保存，重启服务后生效"})
