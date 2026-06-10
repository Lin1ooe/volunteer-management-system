"""志愿者管理系统 - 主入口"""
import os

import tornado.ioloop
import tornado.web
from tornado.httpserver import HTTPServer

from app.controllers.auth import LoginHandler, LogoutHandler, OrganizerRegisterHandler, RegisterHandler
from app.controllers.home import (
    AdminActivityPageHandler, AdminCheckinPageHandler, AdminEvaluationPageHandler,
    AdminOrganizerPageHandler, AdminRecordPageHandler, AdminRegistrationPageHandler,
    AdminSystemPageHandler, AdminVolunteerPageHandler,
    DashboardHandler, IndexHandler, OrganizerActivityPageHandler, OrganizerCheckinPageHandler,
    OrganizerEvaluationPageHandler, OrganizerHomeHandler, OrganizerRegistrationPageHandler, VolunteerActivityPageHandler,
    VolunteerCheckinPageHandler, VolunteerEvaluationPageHandler, VolunteerHomeHandler,
    VolunteerRecordPageHandler, VolunteerRegistrationPageHandler, VolunteerProfilePageHandler,
)
from app.controllers.api import (
    ActivityApiHandler, CheckinApiHandler, EvaluationApiHandler, OrganizerApiHandler,
    RecordApiHandler, RegistrationApiHandler, SystemApiHandler, VolunteerApiHandler,
)
from app.models.account import AccountRepository, OrganizerRepository
from app.models.activity import ActivityRepository
from app.models.db import get_connection, init_db
from app.models.system import OperationLogRepository


def _ensure_default_organizer():
    if AccountRepository.get_by_username("organizer"):
        return
    oid = AccountRepository.create_account("organizer", "organizer888", "organizer")
    if not oid:
        return
    OrganizerRepository.create_profile(oid, {
        "org_name": "示例志愿服务组织",
        "contact_name": "张老师",
        "phone": "13800000000",
        "address": "示例地址",
    })
    with get_connection() as conn:
        conn.execute(
            "UPDATE organizer_profiles SET audit_status=1 WHERE account_id=?",
            (oid,),
        )
    OperationLogRepository.log(oid, "organizer", "初始化", "创建默认组织方 organizer/organizer888")


def make_app():
    base = os.path.dirname(os.path.abspath(__file__))
    settings = dict(
        template_path=os.path.join(base, "app", "templates"),
        static_path=os.path.join(base, "app", "static"),
        cookie_secret="volunteer-system-secret-change-me",
        login_url="/auth/login",
        xsrf_cookies=True,
        debug=True,
        autoreload=True,
    )
    return tornado.web.Application([
        (r"/", IndexHandler),
        (r"/dashboard", DashboardHandler),
        (r"/auth/login", LoginHandler),
        (r"/auth/logout", LogoutHandler),
        (r"/register", RegisterHandler),
        (r"/register/organizer", OrganizerRegisterHandler),
        (r"/volunteer/home", VolunteerHomeHandler),
        (r"/volunteer/profile", VolunteerProfilePageHandler),
        (r"/volunteer/activities", VolunteerActivityPageHandler),
        (r"/volunteer/registrations", VolunteerRegistrationPageHandler),
        (r"/volunteer/checkin", VolunteerCheckinPageHandler),
        (r"/volunteer/records", VolunteerRecordPageHandler),
        (r"/volunteer/evaluations", VolunteerEvaluationPageHandler),
        (r"/organizer/home", OrganizerHomeHandler),
        (r"/organizer/activities", OrganizerActivityPageHandler),
        (r"/organizer/registrations", OrganizerRegistrationPageHandler),
        (r"/organizer/checkins", OrganizerCheckinPageHandler),
        (r"/organizer/evaluations", OrganizerEvaluationPageHandler),
        (r"/admin/activities", AdminActivityPageHandler),
        (r"/admin/volunteers", AdminVolunteerPageHandler),
        (r"/admin/organizers", AdminOrganizerPageHandler),
        (r"/admin/registrations", AdminRegistrationPageHandler),
        (r"/admin/checkins", AdminCheckinPageHandler),
        (r"/admin/records", AdminRecordPageHandler),
        (r"/admin/evaluations", AdminEvaluationPageHandler),
        (r"/admin/system", AdminSystemPageHandler),
        (r"/api/volunteer", VolunteerApiHandler),
        (r"/api/organizer", OrganizerApiHandler),
        (r"/api/activity", ActivityApiHandler),
        (r"/api/registration", RegistrationApiHandler),
        (r"/api/checkin", CheckinApiHandler),
        (r"/api/record", RecordApiHandler),
        (r"/api/evaluation", EvaluationApiHandler),
        (r"/api/system", SystemApiHandler),
        (r"/uploads/(.*)", tornado.web.StaticFileHandler, {"path": os.path.join(base, "uploads")}),
    ], **settings)


if __name__ == "__main__":
    init_db()
    if not AccountRepository.get_by_username("admin"):
        AccountRepository.create_account("admin", "admin888", "admin")
        OperationLogRepository.log(1, "admin", "初始化", "创建默认管理员 admin/admin888")
    _ensure_default_organizer()
    ActivityRepository.refresh_statuses()
    app = make_app()
    server = HTTPServer(app)
    server.bind(10087)
    server.start()
    print("====== 志愿者管理系统启动成功 ====== 端口：10087 ======", flush=True)
    tornado.ioloop.IOLoop.current().start()
