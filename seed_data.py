"""向数据库填充演示数据（可重复执行，已存在账号会跳过）"""
import os
from datetime import datetime, timedelta

from app.models.account import (
    AccountRepository, OrganizerRepository, VolunteerRepository,
)
from app.models.activity import ActivityRepository, RegistrationRepository
from app.models.checkin import CheckinRepository
from app.models.db import get_connection, init_db
from app.models.record import EvaluationRepository
from app.services.qrcode_gen import generate_activity_qr


def _ensure_volunteer(username, password, profile, approved=True):
    aid = None
    if not AccountRepository.get_by_username(username):
        aid = AccountRepository.create_account(username, password, "volunteer")
        if aid:
            VolunteerRepository.create_profile(aid, profile)
    else:
        acc = AccountRepository.get_by_username(username)
        aid = acc["id"]
    if not aid:
        return None
    vp = VolunteerRepository.get_by_account_id(aid)
    if vp and approved and vp["audit_status"] != 1:
        VolunteerRepository.audit(vp["id"], 1, "演示数据自动审核通过")
    return VolunteerRepository.get_by_account_id(aid)


def _ensure_organizer(username, password, profile, approved=True):
    aid = None
    if not AccountRepository.get_by_username(username):
        aid = AccountRepository.create_account(username, password, "organizer")
        if aid:
            OrganizerRepository.create_profile(aid, profile)
    else:
        acc = AccountRepository.get_by_username(username)
        aid = acc["id"]
    if not aid:
        return None
    op = OrganizerRepository.get_by_account_id(aid)
    if op and approved and op["audit_status"] != 1:
        OrganizerRepository.audit(op["id"], 1, "演示数据自动审核通过")
    return aid


def _create_activity(publisher_id, data, status=1):
    existing = None
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM activities WHERE name=? AND publisher_id=?",
            (data["name"], publisher_id),
        ).fetchone()
        if row:
            existing = row["id"]
    if existing:
        act = ActivityRepository.get_by_id(existing)
        if act["status"] != status:
            ActivityRepository.set_status(existing, status)
        return act
    aid, token = ActivityRepository.create(data, publisher_id)
    if status != 1:
        ActivityRepository.set_status(aid, status)
    base = os.path.dirname(os.path.abspath(__file__))
    upload_dir = os.path.join(base, "uploads", "qrcode")
    qr_path, _ = generate_activity_qr(token, upload_dir)
    rel = os.path.join("uploads", "qrcode", os.path.basename(qr_path)).replace("\\", "/")
    ActivityRepository.update_qr_path(aid, rel)
    return ActivityRepository.get_by_id(aid)


def seed():
    init_db()
    now = datetime.now()

    volunteers = [
        ("volunteer01", "123456", {"name": "李明", "gender": "男", "age": 20, "phone": "13800001001",
         "skills": "摄影,文案", "service_intent": "社区服务、环保活动"}, True),
        ("volunteer02", "123456", {"name": "王芳", "gender": "女", "age": 21, "phone": "13800001002",
         "skills": "急救,护理", "service_intent": "敬老助残、医疗辅助"}, True),
        ("volunteer03", "123456", {"name": "张伟", "gender": "男", "age": 22, "phone": "13800001003",
         "skills": "计算机,摄影", "service_intent": "科普宣传、活动记录"}, True),
        ("volunteer04", "123456", {"name": "刘洋", "gender": "男", "age": 19, "phone": "13800001004",
         "skills": "英语,主持", "service_intent": "大型活动、国际交流"}, True),
        ("volunteer05", "123456", {"name": "陈静", "gender": "女", "age": 20, "phone": "13800001005",
         "skills": "美术,手工", "service_intent": "儿童关爱、文化宣传"}, False),
        ("volunteer06", "123456", {"name": "赵强", "gender": "男", "age": 23, "phone": "13800001006",
         "skills": "体育,组织", "service_intent": "赛事保障、秩序维护"}, False),
    ]
    v_profiles = []
    for uname, pwd, prof, approved in volunteers:
        vp = _ensure_volunteer(uname, pwd, prof, approved)
        if vp:
            v_profiles.append(vp)

    org_aid = _ensure_organizer("sunshine_org", "123456", {
        "org_name": "阳光公益协会",
        "contact_name": "李主任",
        "phone": "13900002001",
        "address": "市中心公益大厦3楼",
    })
    publisher_ids = []
    for uname in ("organizer",):
        acc = AccountRepository.get_by_username(uname)
        if acc:
            publisher_ids.append(acc["id"])
    if org_aid:
        publisher_ids.append(org_aid)

    activity_defs = [
        (publisher_ids[0] if publisher_ids else 3, {
            "name": "社区环保志愿行", "activity_time": (now + timedelta(days=7)).strftime("%Y-%m-%d 09:00"),
            "location": "幸福社区广场", "recruit_count": 15,
            "deadline": (now + timedelta(days=5)).strftime("%Y-%m-%d 18:00"),
            "task_desc": "清理社区垃圾、发放环保宣传册", "personnel_req": "身体健康，有环保意识",
            "service_hours": 3.0,
        }, 1),
        (publisher_ids[0] if publisher_ids else 3, {
            "name": "敬老院慰问活动", "activity_time": (now + timedelta(days=14)).strftime("%Y-%m-%d 14:00"),
            "location": "市第一敬老院", "recruit_count": 10,
            "deadline": (now + timedelta(days=10)).strftime("%Y-%m-%d 18:00"),
            "task_desc": "陪伴老人聊天、文艺表演", "personnel_req": "有爱心耐心",
            "service_hours": 4.0,
        }, 1),
        (publisher_ids[-1], {
            "name": "图书馆志愿服务", "activity_time": (now + timedelta(days=1)).strftime("%Y-%m-%d 08:30"),
            "location": "市图书馆", "recruit_count": 8,
            "deadline": (now + timedelta(days=1)).strftime("%Y-%m-%d 20:00"),
            "task_desc": "图书整理、读者引导", "personnel_req": "细心负责",
            "service_hours": 2.5,
        }, 1),
        (publisher_ids[0] if publisher_ids else 3, {
            "name": "校园迎新志愿服务", "activity_time": (now - timedelta(days=30)).strftime("%Y-%m-%d 07:30"),
            "location": "学校南门", "recruit_count": 30,
            "deadline": (now + timedelta(days=30)).strftime("%Y-%m-%d 18:00"),
            "task_desc": "新生报到引导", "personnel_req": "热情开朗",
            "service_hours": 6.0,
        }, 1),
        (publisher_ids[0] if publisher_ids else 3, {
            "name": "无偿献血宣传", "activity_time": (now - timedelta(days=15)).strftime("%Y-%m-%d 10:00"),
            "location": "市中心献血屋", "recruit_count": 12,
            "deadline": (now + timedelta(days=30)).strftime("%Y-%m-%d 18:00"),
            "task_desc": "献血知识宣传", "personnel_req": "表达清晰",
            "service_hours": 4.0,
        }, 1),
        (publisher_ids[-1] if len(publisher_ids) > 1 else publisher_ids[0], {
            "name": "留守儿童关爱日", "activity_time": (now + timedelta(days=21)).strftime("%Y-%m-%d 09:30"),
            "location": "阳光公益协会", "recruit_count": 20,
            "deadline": (now + timedelta(days=18)).strftime("%Y-%m-%d 18:00"),
            "task_desc": "课业辅导、趣味游戏", "personnel_req": "擅长与儿童沟通",
            "service_hours": 3.5,
        }, 1),
    ]
    activities = []
    for pub_id, data, status in activity_defs:
        act = _create_activity(pub_id, data, status)
        if act:
            activities.append(act)

    approved_vols = [v for v in v_profiles if v.get("audit_status") == 1]
    past_names = {"校园迎新志愿服务", "无偿献血宣传"}
    open_acts = [a for a in activities if a["name"] not in past_names]
    past_acts = [a for a in activities if a["name"] in past_names]

    # ── 报名：尽量让每个志愿者报名多个活动 ──
    for i, vol in enumerate(approved_vols):
        for j, act in enumerate(activities):
            if (i + j) % 2 == 0 or act in open_acts[:3]:
                RegistrationRepository.register(vol["id"], act["id"])

    # ── 已完成签到签退（历史活动）──
    hours_map = {"校园迎新志愿服务": 6.0, "无偿献血宣传": 4.0}
    eval_comments = [
        ("服务态度好，工作认真负责", "活动组织有序，收获很大"),
        ("积极主动，沟通能力强", "志愿者安排合理，体验良好"),
        ("准时到场，任务完成质量高", "活动很有意义，希望多举办"),
    ]
    for idx, vol in enumerate(approved_vols[:4]):
        for act in past_acts:
            h = hours_map.get(act["name"], 3.0)
            ci = (now - timedelta(days=20)).strftime("%Y-%m-%d 09:00:00")
            co = (now - timedelta(days=20)).strftime("%Y-%m-%d 15:00:00")
            CheckinRepository.seed_checkout(vol["id"], act["id"], h, ci, co)
            oc, vc = eval_comments[idx % len(eval_comments)]
            EvaluationRepository.save(vol["id"], act["id"], {
                "organizer_score": 5 - (idx % 2),
                "organizer_comment": oc,
                "volunteer_score": 4 + (idx % 2),
                "volunteer_comment": vc,
            })

    for act in past_acts:
        ActivityRepository.set_status(act["id"], 2)

    # ── 进行中活动：部分已签到待签退 ──
    lib_act = next((a for a in activities if a["name"] == "图书馆志愿服务"), None)
    if lib_act and len(approved_vols) >= 2:
        RegistrationRepository.register(approved_vols[0]["id"], lib_act["id"])
        RegistrationRepository.register(approved_vols[1]["id"], lib_act["id"])
        CheckinRepository.checkin(approved_vols[0]["id"], lib_act["id"])

    # ── 开放活动：补充评价（对已签退的）──
    for vol in approved_vols[2:4]:
        for act in past_acts:
            EvaluationRepository.save(vol["id"], act["id"], {
                "organizer_score": 4,
                "organizer_comment": "表现良好",
                "volunteer_score": 5,
                "volunteer_comment": "组织方很专业",
            })

    with get_connection() as conn:
        reg_cnt = conn.execute("SELECT COUNT(1) as c FROM registrations WHERE status=1").fetchone()["c"]
        chk_cnt = conn.execute("SELECT COUNT(1) as c FROM checkins").fetchone()["c"]
        ev_cnt = conn.execute("SELECT COUNT(1) as c FROM evaluations").fetchone()["c"]

    print("====== 演示数据填充完成 ======")
    print(f"志愿者: {len(v_profiles)} 人 | 活动: {len(activities)} 个")
    print(f"有效报名: {reg_cnt} 条 | 签到记录: {chk_cnt} 条 | 评价: {ev_cnt} 条")
    print("测试账号（密码 123456）：volunteer01~04 / organizer / sunshine_org")


if __name__ == "__main__":
    seed()
