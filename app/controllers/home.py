import json
import os

import tornado.web

from app.controllers.base import BaseHandler, home_url_for_role
from app.models.account import OrganizerRepository, VolunteerRepository
from app.models.activity import ActivityRepository
from app.models.db import get_connection
from app.models.record import CertificateRepository, EvaluationRepository, ServiceRecordRepository
from app.models.system import OperationLogRepository, SystemConfigRepository


class IndexHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        self.redirect(home_url_for_role(self.current_user.get("role")))


class DashboardHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        ActivityRepository.refresh_statuses()
        stats = {}
        with get_connection() as conn:
            def cnt(sql):
                return conn.execute(sql).fetchone()["cnt"]
            stats["volunteer_count"] = cnt("SELECT COUNT(1) as cnt FROM volunteer_profiles WHERE audit_status=1")
            stats["pending_count"] = cnt("SELECT COUNT(1) as cnt FROM volunteer_profiles WHERE audit_status=0")
            stats["activity_count"] = cnt("SELECT COUNT(1) as cnt FROM activities WHERE status=1")
            stats["registration_count"] = cnt("SELECT COUNT(1) as cnt FROM registrations")
        record_stats = ServiceRecordRepository.stats()
        stats["total_hours"] = record_stats["total_hours"]
        stats["record_volunteer_count"] = record_stats["record_volunteer_count"]
        user = self.current_user
        self.render(
            "dashboard.html",
            title="管理控制台",
            username=user.get("username"),
            stats=stats,
            role="admin",
            menus=self._admin_menus(),
        )


class VolunteerHomeHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            self.redirect(home_url_for_role(user.get("role")))
            return
        profile = user.get("volunteer") or VolunteerRepository.get_by_account_id(user["id"])
        activities = ActivityRepository.list_open() if profile and profile.get("audit_status") == 1 else []
        records = ServiceRecordRepository.list_by_volunteer(profile["id"]) if profile else []
        certs = CertificateRepository.list_by_volunteer(profile["id"]) if profile else []
        stats = ServiceRecordRepository.volunteer_stats(profile["id"]) if profile else {}
        self.render(
            "volunteer/home.html",
            title="志愿者主页",
            username=user.get("username"),
            profile=profile,
            activities=activities[:6],
            records=records,
            certificates=certs,
            stats=stats,
            role="volunteer",
            menus=self._volunteer_menus(),
        )


def _layout_menus(role):
    if role == "admin":
        return [
            {"name": "控制台", "url": "/dashboard", "icon": "layui-icon-home"},
            {"name": "志愿者审核", "url": "/admin/volunteers", "icon": "layui-icon-user"},
            {"name": "活动管理", "url": "/admin/activities", "icon": "layui-icon-flag"},
            {"name": "组织方审核", "url": "/admin/organizers", "icon": "layui-icon-group"},
            {"name": "报名管理", "url": "/admin/registrations", "icon": "layui-icon-form"},
            {"name": "签到签退", "url": "/admin/checkins", "icon": "layui-icon-camera"},
            {"name": "服务记录", "url": "/admin/records", "icon": "layui-icon-log"},
            {"name": "评价反馈", "url": "/admin/evaluations", "icon": "layui-icon-dialogue"},
            {"name": "系统设置", "url": "/admin/system", "icon": "layui-icon-set"},
        ]
    if role == "organizer":
        return [
            {"name": "主页", "url": "/organizer/home", "icon": "layui-icon-home"},
            {"name": "发布活动", "url": "/organizer/activities", "icon": "layui-icon-flag"},
            {"name": "报名志愿者", "url": "/organizer/registrations", "icon": "layui-icon-form"},
            {"name": "签到签退", "url": "/organizer/checkins", "icon": "layui-icon-camera"},
            {"name": "志愿者评价", "url": "/organizer/evaluations", "icon": "layui-icon-dialogue"},
        ]
    return [
        {"name": "主页", "url": "/volunteer/home", "icon": "layui-icon-home"},
        {"name": "个人资料", "url": "/volunteer/profile", "icon": "layui-icon-user"},
        {"name": "活动报名", "url": "/volunteer/activities", "icon": "layui-icon-flag"},
        {"name": "我的报名", "url": "/volunteer/registrations", "icon": "layui-icon-form"},
        {"name": "签到签退", "url": "/volunteer/checkin", "icon": "layui-icon-camera"},
        {"name": "服务记录", "url": "/volunteer/records", "icon": "layui-icon-log"},
        {"name": "评价反馈", "url": "/volunteer/evaluations", "icon": "layui-icon-dialogue"},
    ]


BaseHandler._admin_menus = lambda self: _layout_menus("admin")
BaseHandler._organizer_menus = lambda self: _layout_menus("organizer")
BaseHandler._volunteer_menus = lambda self: _layout_menus("volunteer")


class AdminActivityPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        ActivityRepository.refresh_statuses()
        self.render(
            "admin/activities.html",
            title="活动管理",
            username=self.current_user["username"],
            role="admin",
            menus=self._admin_menus(),
        )


class AdminVolunteerPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        self.render("admin/volunteers.html", title="志愿者管理", username=self.current_user["username"], role="admin", menus=self._admin_menus())


class AdminOrganizerPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        self.render("admin/organizers.html", title="组织方审核", username=self.current_user["username"], role="admin", menus=self._admin_menus())


class AdminRegistrationPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        self.render("admin/registrations.html", title="报名管理", username=self.current_user["username"], role="admin", menus=self._admin_menus())


class AdminCheckinPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        self.render("admin/checkins.html", title="签到签退管理", username=self.current_user["username"], role="admin", menus=self._admin_menus())


class AdminRecordPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        stats = ServiceRecordRepository.stats()
        self.render("admin/records.html", title="服务记录", username=self.current_user["username"], role="admin", menus=self._admin_menus(), stats=stats)


class AdminEvaluationPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        stats = EvaluationRepository.stats()
        self.render("admin/evaluations.html", title="评价反馈", username=self.current_user["username"], role="admin", menus=self._admin_menus(), stats=stats)


class AdminSystemPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        if not self.require_admin():
            return
        cfg = SystemConfigRepository.get_db_config()
        logs = OperationLogRepository.list_recent(30)
        self.render("admin/system.html", title="系统设置", username=self.current_user["username"], role="admin", menus=self._admin_menus(), db_config=cfg, logs=logs)


class OrganizerHomeHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "organizer":
            return self.redirect(home_url_for_role(user.get("role")))
        profile = user.get("organizer") or OrganizerRepository.get_by_account_id(user["id"])
        rows, total = ActivityRepository.list_by_publisher(user["id"], 1, 5) if profile and profile.get("audit_status") == 1 else ([], 0)
        self.render(
            "organizer/home.html",
            title="组织方主页",
            username=user.get("username"),
            profile=profile,
            activities=rows,
            activity_total=total,
            role="organizer",
            menus=self._organizer_menus(),
        )


class OrganizerActivityPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "organizer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("organizer/activities.html", title="发布活动", username=user["username"], role="organizer", menus=self._organizer_menus())


class OrganizerRegistrationPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "organizer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("organizer/registrations.html", title="报名志愿者", username=user["username"], role="organizer", menus=self._organizer_menus())


class OrganizerCheckinPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "organizer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("organizer/checkins.html", title="签到签退管理", username=user["username"], role="organizer", menus=self._organizer_menus())


class OrganizerEvaluationPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "organizer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("organizer/evaluations.html", title="志愿者评价", username=user["username"], role="organizer", menus=self._organizer_menus())


class VolunteerActivityPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("volunteer/activities.html", title="活动报名", username=user["username"], role="volunteer", menus=self._volunteer_menus())


class VolunteerRegistrationPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("volunteer/registrations.html", title="我的报名", username=user["username"], role="volunteer", menus=self._volunteer_menus())


class VolunteerCheckinPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            return self.redirect(home_url_for_role(user.get("role")))
        token = self.get_argument("token", "")
        self.render("volunteer/checkin.html", title="签到签退", username=user["username"], role="volunteer", menus=self._volunteer_menus(), token=token)


class VolunteerRecordPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("volunteer/records.html", title="服务记录", username=user["username"], role="volunteer", menus=self._volunteer_menus())


class VolunteerEvaluationPageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            return self.redirect(home_url_for_role(user.get("role")))
        self.render("volunteer/evaluations.html", title="评价反馈", username=user["username"], role="volunteer", menus=self._volunteer_menus())


class VolunteerProfilePageHandler(BaseHandler):
    @tornado.web.authenticated
    def get(self):
        user = self.current_user
        if user.get("role") != "volunteer":
            return self.redirect(home_url_for_role(user.get("role")))
        profile = user.get("volunteer") or VolunteerRepository.get_by_account_id(user["id"])
        intent_options = VolunteerRepository.get_intent_options()
        self.render("volunteer/profile.html", title="个人资料", username=user["username"], role="volunteer", menus=self._volunteer_menus(), profile=profile, intent_options=intent_options)
