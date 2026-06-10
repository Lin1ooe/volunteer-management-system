import json
import os
import re
import uuid

import tornado.web

from app.controllers.base import BaseHandler, home_url_for_role
from app.models.account import AccountRepository, OrganizerRepository, VolunteerRepository
from app.models.system import OperationLogRepository


class LoginHandler(BaseHandler):
    def get(self):
        self.render("login.html", title="登录", error=None)

    def post(self):
        username = (self.get_argument("username", "") or "").strip()
        password = self.get_argument("password", "")
        if not username or not password:
            return self.render("login.html", title="登录", error="用户名或密码不能为空")
        if not AccountRepository.verify(username, password):
            return self.render("login.html", title="登录", error="用户名或密码错误")
        account = AccountRepository.get_by_username(username)
        if account["role"] == "volunteer":
            profile = VolunteerRepository.get_by_account_id(account["id"])
            if not profile:
                return self.render("login.html", title="登录", error="账号信息异常，请联系管理员")
            if profile["audit_status"] == 0:
                return self.render("login.html", title="登录", error="账号审核中，请等待管理员审核通过后再登录")
            if profile["audit_status"] == 2:
                return self.render("login.html", title="登录", error="注册审核未通过，请联系管理员")
        elif account["role"] == "organizer":
            profile = OrganizerRepository.get_by_account_id(account["id"])
            if not profile:
                return self.render("login.html", title="登录", error="账号信息异常，请联系管理员")
            if profile["audit_status"] == 0:
                return self.render("login.html", title="登录", error="组织方审核中，请等待管理员审核通过后再登录")
            if profile["audit_status"] == 2:
                return self.render("login.html", title="登录", error="组织方审核未通过，请联系管理员")
        self.set_secure_cookie("username", username)
        OperationLogRepository.log(account["id"], username, "登录系统")
        self.redirect(home_url_for_role(account["role"]))


class LogoutHandler(BaseHandler):
    def get(self):
        self.clear_cookie("username")
        self.redirect("/auth/login")

    def post(self):
        self.clear_cookie("username")
        self.redirect("/auth/login")


class RegisterHandler(BaseHandler):
    def _render_register(self, error=None, success=None, error_fields=None):
        self.render(
            "register.html",
            title="志愿者注册",
            error=error,
            success=success,
            error_fields_json=json.dumps(error_fields or []),
        )

    def get(self):
        self._render_register()

    def post(self):
        phone = (self.get_argument("phone", "") or "").strip()
        password = self.get_argument("password", "")
        name = (self.get_argument("name", "") or "").strip()
        gender = (self.get_argument("gender", "") or "").strip()
        age_str = (self.get_argument("age", "") or "").strip()
        id_number = (self.get_argument("id_number", "") or "").strip()
        missing = []
        if not name:
            missing.append("name")
        if not phone:
            missing.append("phone")
        if not password:
            missing.append("password")
        if not gender:
            missing.append("gender")
        if not age_str:
            missing.append("age")
        if not id_number:
            missing.append("id_number")
        if not self.request.files.get("health_cert"):
            missing.append("health_cert")
        if not self.request.files.get("id_photo"):
            missing.append("id_photo")
        if missing:
            return self._render_register("请填写所有必填项", error_fields=missing)
        if len(password) < 6 or len(password) > 12:
            return self._render_register("密码须为6-12位", error_fields=["password"])
        if len(phone) != 11 or not phone.isdigit() or not phone.startswith("1"):
            return self._render_register("手机号格式不正确", error_fields=["phone"])
        try:
            age = int(age_str)
            if age < 1 or age > 120:
                raise ValueError
        except ValueError:
            return self._render_register("年龄格式不正确", error_fields=["age"])
        if not re.match(
            r"^[1-9]\d{5}(18|19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]$",
            id_number,
        ):
            return self._render_register("身份证号格式不正确", error_fields=["id_number"])
        if AccountRepository.get_by_username(phone):
            return self._render_register("该手机号已注册", error_fields=["phone"])
        account_id = AccountRepository.create_account(phone, password, "volunteer")
        if not account_id:
            return self._render_register("注册失败")
        upload_root = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, "uploads")
        os.makedirs(os.path.join(upload_root, "health"), exist_ok=True)
        os.makedirs(os.path.join(upload_root, "idphoto"), exist_ok=True)
        health_path = id_path = ""
        if self.request.files.get("health_cert"):
            f = self.request.files["health_cert"][0]
            ext = os.path.splitext(f["filename"])[1] or ".jpg"
            fname = f"health_{uuid.uuid4().hex}{ext}"
            health_path = os.path.join("uploads", "health", fname)
            with open(os.path.join(upload_root, "health", fname), "wb") as out:
                out.write(f["body"])
        if self.request.files.get("id_photo"):
            f = self.request.files["id_photo"][0]
            ext = os.path.splitext(f["filename"])[1] or ".jpg"
            fname = f"id_{uuid.uuid4().hex}{ext}"
            id_path = os.path.join("uploads", "idphoto", fname)
            with open(os.path.join(upload_root, "idphoto", fname), "wb") as out:
                out.write(f["body"])
        VolunteerRepository.create_profile(account_id, {
            "name": name,
            "gender": gender,
            "age": age,
            "phone": phone,
            "id_number": id_number,
            "skills": self.get_argument("skills", ""),
            "service_intent": self.get_argument("service_intent", ""),
            "health_cert_path": health_path,
            "id_photo_path": id_path,
        })
        OperationLogRepository.log(account_id, phone, "志愿者注册", name)
        self._render_register(success="注册成功，请等待管理员审核后登录")


class OrganizerRegisterHandler(BaseHandler):
    def _render_register(self, error=None, success=None, error_fields=None):
        self.render(
            "register_organizer.html",
            title="组织方注册",
            error=error,
            success=success,
            error_fields_json=json.dumps(error_fields or []),
        )

    def get(self):
        self._render_register()

    def post(self):
        org_name = (self.get_argument("org_name", "") or "").strip()
        contact_name = (self.get_argument("contact_name", "") or "").strip()
        phone = (self.get_argument("phone", "") or "").strip()
        password = self.get_argument("password", "")
        address = (self.get_argument("address", "") or "").strip()
        missing = []
        if not org_name:
            missing.append("org_name")
        if not contact_name:
            missing.append("contact_name")
        if not phone:
            missing.append("phone")
        if not password:
            missing.append("password")
        if not address:
            missing.append("address")
        if missing:
            return self._render_register("请填写所有必填项", error_fields=missing)
        if len(password) < 6 or len(password) > 12:
            return self._render_register("密码须为6-12位", error_fields=["password"])
        if len(phone) != 11 or not phone.isdigit() or not phone.startswith("1"):
            return self._render_register("手机号格式不正确", error_fields=["phone"])
        if AccountRepository.get_by_username(phone):
            return self._render_register("该手机号已注册", error_fields=["phone"])
        account_id = AccountRepository.create_account(phone, password, "organizer")
        if not account_id:
            return self._render_register("注册失败")
        OrganizerRepository.create_profile(account_id, {
            "org_name": org_name,
            "contact_name": contact_name,
            "phone": phone,
            "address": address,
        })
        OperationLogRepository.log(account_id, phone, "组织方注册", org_name)
        self._render_register(success="注册成功，请等待管理员审核后登录")
