import tornado.web

from app.models.account import AccountRepository, OrganizerRepository, VolunteerRepository


def home_url_for_role(role):
    if role == "admin":
        return "/dashboard"
    if role == "organizer":
        return "/organizer/home"
    return "/volunteer/home"


class BaseHandler(tornado.web.RequestHandler):
    def get_current_user(self):
        username = self.get_secure_cookie("username")
        if not username:
            return None
        username_str = username.decode("utf-8")
        if not hasattr(self, "_current_user_dict"):
            account = AccountRepository.get_by_username(username_str)
            if account and account["role"] == "volunteer":
                profile = VolunteerRepository.get_by_account_id(account["id"])
                if profile:
                    account["volunteer"] = profile
                    account["volunteer_id"] = profile["id"]
            elif account and account["role"] == "organizer":
                profile = OrganizerRepository.get_by_account_id(account["id"])
                if profile:
                    account["organizer"] = profile
                    account["organizer_id"] = profile["id"]
            self._current_user_dict = account
        return self._current_user_dict

    def volunteer_profile_id(self, user=None):
        user = user or self.current_user or {}
        if user.get("role") != "volunteer":
            return None
        vid = user.get("volunteer_id")
        if vid:
            return vid
        profile = user.get("volunteer")
        if not profile and user.get("id"):
            profile = VolunteerRepository.get_by_account_id(user["id"])
        return profile.get("id") if profile else None

    def require_admin(self):
        user = self.current_user
        if not user or user.get("role") != "admin":
            self.set_status(403)
            self.write({"code": 1, "msg": "需要管理员权限"})
            return False
        return True

    def require_organizer(self):
        user = self.current_user
        if not user or user.get("role") != "organizer":
            self.set_status(403)
            self.write({"code": 1, "msg": "需要活动组织方权限"})
            return False
        if user.get("organizer", {}).get("audit_status") != 1:
            self.write({"code": 1, "msg": "组织方账号审核未通过，请等待管理员审核"})
            return False
        return True

    def require_volunteer(self):
        user = self.current_user
        if not user or user.get("role") != "volunteer":
            self.set_status(403)
            self.write({"code": 1, "msg": "需要志愿者权限"})
            return False
        if user.get("volunteer", {}).get("audit_status") != 1:
            self.write({"code": 1, "msg": "账号审核未通过，请等待管理员审核"})
            return False
        return True

    def log_op(self, action, detail=""):
        user = self.current_user or {}
        from app.models.system import OperationLogRepository
        OperationLogRepository.log(user.get("id"), user.get("username", ""), action, detail)
