import json
import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from app.database import (
    get_connection,
    init_db,
    get_zone_by_id_or_code,
    get_active_permits_in_zone,
    log_audit_event,
)

# المسارات الافتراضية لملفات الإعدادات
DATA_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "questions.json"
PERMITS_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "permits.json"


# ==========================================
# 1. الثوابت والحالات (Enterprise Enums & Dataclasses)
# ==========================================
class RiskLevel(Enum):
    LOW = "أخضر - منخفض"
    MEDIUM = "أصفر - متوسط"
    HIGH = "برتقالي - مرتفع"
    CRITICAL = "أحمر - حرج (إيقاف إجباري)"


class PermitType(Enum):
    HOT_WORK = "تصريح عمل ساخن (Hot Work)"
    HEIGHT = "تصريح عمل على ارتفاع (Working at Height)"
    CONFINED_SPACE = "تصريح أماكن مغلقة (Confined Space)"
    ELECTRICAL_LOTO = "تصريح عزل كهربائي (Electrical LOTO)"
    CHEMICAL = "تصريح مواد كيميائية ودهانات (Chemical)"
    GENERAL_PTW = "تصريح العمل العام الرئيسي (General Work Permit)"


@dataclass
class Worker:
    id: str
    name: str
    role: str
    certifications: Dict[str, datetime]


@dataclass
class HazardItem:
    code: str
    description: str
    initial_L: int
    initial_S: int
    control_measures: List[str]
    residual_L: int
    residual_S: int
    required_permit: Optional[PermitType] = None
    requires_photo: bool = False
    photo_uploaded: bool = False

    @property
    def initial_score(self) -> int:
        return self.initial_L * self.initial_S

    @property
    def residual_score(self) -> int:
        return self.residual_L * self.residual_S

    @property
    def risk_level(self) -> RiskLevel:
        score = self.residual_score
        if score <= 4:
            return RiskLevel.LOW
        if score <= 9:
            return RiskLevel.MEDIUM
        if score <= 14:
            return RiskLevel.HIGH
        return RiskLevel.CRITICAL


@dataclass
class ActivePermit:
    permit_id: str
    zone_id: str
    permit_type: PermitType
    start_time: datetime
    end_time: datetime


class EnterpriseSafetyEngine:
    """محرك السلامة والتصاريح الصناعي (ISO 45001 / OSHA + SIMOPS + LOTO + Competency)"""

    SIMOPS_CONFLICTS = {
        (PermitType.HOT_WORK, PermitType.CONFINED_SPACE): "خطر انفجار واختناق: يمنع اللحام بجوار أو داخل مكان مغلق نشط.",
        (PermitType.HOT_WORK, PermitType.CHEMICAL): "خطر انفجار أبخرة مذيبات (10% LEL Hard Stop): يمنع اللحام مع دهانات أو كيماويات في نفس المنطقة.",
        (PermitType.HOT_WORK, PermitType.ELECTRICAL_LOTO): "تحذير: تأكد من عزل الكابلات القريبة من شرر اللحام.",
    }

    CRITICAL_SIMOPS_PAIRS = {
        (PermitType.HOT_WORK, PermitType.CONFINED_SPACE),
        (PermitType.CONFINED_SPACE, PermitType.HOT_WORK),
        (PermitType.HOT_WORK, PermitType.CHEMICAL),
        (PermitType.CHEMICAL, PermitType.HOT_WORK),
    }

    def __init__(self, active_permits: List[ActivePermit]):
        self.active_permits = active_permits

    def validate_worker_competency(self, worker: Worker, required_cert: str) -> Tuple[bool, str]:
        """التحقق من أهلية العامل وصلاحية شهادته قبل السماح له بالعمل"""
        if required_cert not in worker.certifications:
            return False, f"❌ مرفوض: العامل ({worker.name}) لا يملك شهادة ({required_cert})."
        if worker.certifications[required_cert] < datetime.now():
            return False, f"❌ مرفوض: شهادة ({required_cert}) للعامل ({worker.name}) منتهية الصلاحية."
        return True, f"✅ مؤهل: العامل ({worker.name}) معتمد للعمل بشهادة ({required_cert})."

    def evaluate_risk_assessment(self, hazards: List[HazardItem]) -> dict:
        """تقييم شامل لجميع المخاطر وتحديد شروط الموافقة"""
        blocking_errors = []
        required_permits = set()
        approval_level = "HSE_SUPERVISOR"

        for h in hazards:
            if h.risk_level == RiskLevel.CRITICAL:
                blocking_errors.append(
                    f"خطر حرج ({h.residual_score}/25) في: {h.description}. يجب تخفيض الخطر أولاً."
                )
            if h.requires_photo and not h.photo_uploaded:
                blocking_errors.append(
                    f"صورة إثبات مفقودة لإجراء التحكم الخاص بـ: {h.description}"
                )
            if h.risk_level == RiskLevel.HIGH:
                approval_level = "HSE_SUPERVISOR + PLANT_MANAGER"
            if h.required_permit:
                required_permits.add(h.required_permit)

        return {
            "is_valid": len(blocking_errors) == 0,
            "errors": blocking_errors,
            "required_permits": list(required_permits),
            "approval_workflow": approval_level,
        }

    def check_simops(
        self, zone_id: str, new_permits: List[PermitType], start: datetime, end: datetime
    ) -> List[Dict[str, Any]]:
        """فحص التعارض المكاني والزمني مع التصاريح النشطة في المنطقة"""
        conflicts = []
        for active in self.active_permits:
            if active.zone_id == zone_id and (start < active.end_time and end > active.start_time):
                for new_p in new_permits:
                    pair1 = (new_p, active.permit_type)
                    pair2 = (active.permit_type, new_p)
                    msg = self.SIMOPS_CONFLICTS.get(pair1) or self.SIMOPS_CONFLICTS.get(pair2)
                    if msg:
                        is_crit = pair1 in self.CRITICAL_SIMOPS_PAIRS
                        conflicts.append({
                            "conflict_id": f"ZONE-SIMOPS-{active.permit_id}",
                            "severity": "CRITICAL" if is_crit else "HIGH",
                            "title": f"تعارض موقع مع التصريح النشط ({active.permit_id})",
                            "description": msg,
                            "blocked_permits": [new_p.name] if is_crit else [],
                        })
        return conflicts


# ==========================================
# 2. تحميل البيانات ودمج منطق شيت AEC Cooling
# ==========================================
def load_questions(json_path: Path = None) -> Dict[str, Any]:
    target = json_path or DATA_FILE
    if not target.exists():
        raise FileNotFoundError(f"ملف بنك الأسئلة غير موجود: {target}")
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


def load_permits(json_path: Path = None) -> Dict[str, Any]:
    target = json_path or PERMITS_FILE
    if not target.exists():
        return {"version": "1.0", "permits": []}
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


def get_all_questions_map(json_path: Path = None) -> Dict[str, Dict[str, Any]]:
    data = load_questions(json_path)
    q_map = {}
    for module in data.get("modules", []):
        default_init = module.get("risk_initial", {"severity": 3, "likelihood": 3, "result": 9})
        default_res = module.get("risk_residual", {"severity": 2, "likelihood": 2, "result": 4})
        for q in module.get("questions", []):
            q_map[q["id"]] = {
                **q,
                "module_id": module["id"],
                "module_name": module["name"],
                "risk_initial": q.get("risk_initial", default_init),
                "risk_residual": q.get("risk_residual", default_res),
            }
    return q_map


_PERMIT_CODE_TO_ENUM = {
    "HOT_WORK": PermitType.HOT_WORK,
    "WORKING_AT_HEIGHT": PermitType.HEIGHT,
    "LOTO": PermitType.ELECTRICAL_LOTO,
    "CHEMICAL": PermitType.CHEMICAL,
    "CONFINED_SPACE": PermitType.CONFINED_SPACE,
    "GENERAL_PTW": PermitType.GENERAL_PTW,
}


def evaluate_assessment(
    payload: Dict[str, Any],
    json_path: Path = None,
    db_path: Path = None,
    persist: bool = False,
) -> Dict[str, Any]:
    """
    التقييم المتكامل (AEC Cooling JSA + 4-Tier Matrix + Permit Checklists +
    Worker Competency + Cross-Zone DB SIMOPS + LOTO Interlock Persistence)
    """
    q_map = get_all_questions_map(json_path)
    answers: List[Dict[str, Any]] = payload.get("answers", [])

    total_evaluated = 0
    safe_count = 0
    hazard_count = 0
    total_initial_risk_points = 0
    total_actual_risk_points = 0
    acceptable_max_points = 0
    max_single_risk = 0
    action_items = []
    all_inspected_items = []

    for ans in answers:
        status = ans.get("status")
        qid = ans.get("question_id")
        q_info = q_map.get(qid, {})
        q_text = ans.get("question_text") or q_info.get("text", "")
        module_name = ans.get("module_name") or q_info.get("module_name", "بند فحص إضافي")
        category = ans.get("category") or q_info.get("category", "ملاحظات ميدانية خاصة")

        r_init = q_info.get("risk_initial", {"severity": 3, "likelihood": 3, "result": 9})
        r_res = q_info.get("risk_residual", {"severity": 2, "likelihood": 2, "result": 4})
        init_pts = int(r_init.get("result", 9))
        res_pts = int(r_res.get("result", 4))

        status_label = "لا ينطبق ⚪"
        action = None
        priority = None
        actual_pts = 0

        if status == "safe":
            total_evaluated += 1
            safe_count += 1
            total_initial_risk_points += init_pts
            acceptable_max_points += res_pts
            total_actual_risk_points += res_pts
            actual_pts = res_pts
            if actual_pts > max_single_risk:
                max_single_risk = actual_pts
            status_label = "مستوفٍ وآمن ✅"
        elif status == "hazard":
            total_evaluated += 1
            hazard_count += 1
            total_initial_risk_points += init_pts
            acceptable_max_points += res_pts
            total_actual_risk_points += init_pts
            actual_pts = init_pts
            if actual_pts > max_single_risk:
                max_single_risk = actual_pts
            status_label = "يوجد خطر ⚠️"

            action = ans.get("action") or q_info.get("default_action", "معالجة الخطر فوراً وتأمين الموقع")
            priority = ans.get("priority") or q_info.get("priority", "عاجل فوراً")
            hazard_desc = q_info.get("hazard_desc", q_text or "خطر ميداني مرصود")

            action_items.append({
                "question_id": qid,
                "module_name": module_name,
                "category": category,
                "question_text": q_text,
                "hazard_desc": hazard_desc,
                "action": action,
                "priority": priority,
                "risk_score": actual_pts,
                "risk_initial": r_init,
            })
        elif status == "na":
            status_label = "لا ينطبق ⚪"

        all_inspected_items.append({
            "question_id": qid,
            "module_name": module_name,
            "category": category,
            "question_text": q_text,
            "status": status,
            "status_label": status_label,
            "action": action,
            "priority": priority,
            "initial_score": init_pts if status != "na" else 0,
            "residual_score": res_pts if status != "na" else 0,
            "actual_score": actual_pts,
        })

    compliance_score = round((safe_count / total_evaluated) * 100, 1) if total_evaluated > 0 else 100.0
    risk_reduction_pct = (
        round(((total_initial_risk_points - total_actual_risk_points) / total_initial_risk_points) * 100, 1)
        if total_initial_risk_points > 0
        else 0.0
    )

    # تحديد التصاريح المطلوبة من الأنشطة
    selected_modules = payload.get("selected_modules", [])
    has_hot_work = (
        "step_3_chiller_welding" in selected_modules
        or "step_6_bucket_elevator_installation" in selected_modules
    )
    has_painting = "step_8_painting_supports" in selected_modules
    has_heights_crane = "step_7_piping_heights_crane_scaffold" in selected_modules
    has_ground_traffic = (
        "step_1_workers_entry" in selected_modules
        or "step_2_tools_materials_entry" in selected_modules
    )

    now = datetime.now()
    date_str = payload.get("date_str") or now.strftime("%Y-%m-%d %H:%M")
    date_code = now.strftime("%Y%m%d")
    permit_duration_hours = int(payload.get("permit_duration_hours") or 8)
    valid_until_dt = now + timedelta(hours=permit_duration_hours)

    permit_defs = []
    if has_hot_work:
        permit_defs.append({
            "permit_code": "HOT_WORK",
            "permit_id": f"PTW-HW-{date_code}-{str(uuid.uuid4())[:4].upper()}",
            "permit_name": "تصريح عمل ساخن (Hot Work Permit)",
            "conditions": "طفايتي بودرة 6 كجم + بطانية حريق 11 م + مراقبة حريق 60 دقيقة بعد الانتهاء + فحص LEL < 10%",
        })
    if "step_5_chiller_vacuum_charging" in selected_modules:
        permit_defs.append({
            "permit_code": "LOTO",
            "permit_id": f"PTW-LOTO-{date_code}-{str(uuid.uuid4())[:4].upper()}",
            "permit_name": "تصريح عزل الطاقة والأقفال (LOTO Permit)",
            "conditions": "عزل القاطع الرئيسي + تسجيل رقم القفل الفعلي + Test-Verify-Test + تصفير الفريون",
        })
    if (
        "step_4_chiller_vibration_isolators" in selected_modules
        or "step_6_bucket_elevator_installation" in selected_modules
        or "step_7_piping_heights_crane_scaffold" in selected_modules
    ):
        permit_defs.append({
            "permit_code": "WORKING_AT_HEIGHT",
            "permit_id": f"PTW-WAH-{date_code}-{str(uuid.uuid4())[:4].upper()}",
            "permit_name": "تصريح عمل على ارتفاعات ورفع (Height & Rigging Permit)",
            "conditions": "فحص السقالة/المان ليفت/الونش + ربط حزام الأمان بنقطة ثابتة + عزل المنطقة السفلية",
        })
    if has_painting:
        permit_defs.append({
            "permit_code": "CHEMICAL",
            "permit_id": f"PTW-CHEM-{date_code}-{str(uuid.uuid4())[:4].upper()}",
            "permit_name": "تصريح مواد كيميائية ودهانات (Chemical Permit)",
            "conditions": "توفر صحائف MSDS + تهوية ميكانيكية/طبيعية + حظر تام للأعمال الساخنة المجاورة",
        })
    permit_defs.append({
        "permit_code": "GENERAL_PTW",
        "permit_id": f"PTW-GEN-{date_code}-{str(uuid.uuid4())[:4].upper()}",
        "permit_name": "تصريح العمل العام الرئيسي (General Work Permit)",
        "conditions": f"صلاحية التصريح {permit_duration_hours} ساعات من وقت الاعتماد — التزام بمهمات الوقاية ومسالك الطوارئ",
    })

    # فحص بنود التصاريح المعلّمة وتأثيرها على درجة الخطورة
    raw_permit_checklists = payload.get("permit_checklists") or []
    permit_checklists = []
    failed_permits = set()
    unchecked_permits = set()
    existing_codes = {p["permit_code"] for p in permit_defs}

    for pc in raw_permit_checklists:
        p_code = pc.get("permit_code", "")
        p_name = pc.get("permit_name", p_code)
        items_out = []
        has_fail = False
        has_unchecked = False
        for it in pc.get("items", []):
            st = it.get("status") or "unchecked"
            if st == "hazard":
                has_fail = True
                lbl = "غير مستوفٍ ❌"
                total_evaluated += 1
                hazard_count += 1
                total_initial_risk_points += 16
                acceptable_max_points += 4
                total_actual_risk_points += 16
                if 16 > max_single_risk:
                    max_single_risk = 16
                action_items.append({
                    "question_id": it.get("id", p_code),
                    "module_name": f"تصريح: {p_name}",
                    "category": "بنود تصريح العمل",
                    "question_text": it.get("text", ""),
                    "hazard_desc": "بند تصريح عمل غير مستوفٍ (خطر حرج)",
                    "action": "استيفاء اشتراط التصريح فوراً وإيقاف العمل لحين المعالجة",
                    "priority": "عاجل فوراً",
                    "risk_score": 16,
                    "risk_initial": 16,
                })
            elif st == "unchecked":
                has_unchecked = True
                lbl = "غير معلّم (لم يُفحص) ⚠️"
                total_evaluated += 1
                hazard_count += 1
                total_initial_risk_points += 12
                acceptable_max_points += 3
                total_actual_risk_points += 12
                if 12 > max_single_risk:
                    max_single_risk = 12
                action_items.append({
                    "question_id": it.get("id", p_code),
                    "module_name": f"تصريح: {p_name}",
                    "category": "بنود تصريح العمل",
                    "question_text": it.get("text", ""),
                    "hazard_desc": "بند تصريح عمل غير معلّم (لم يتم فحصه)",
                    "action": "فحص البند وتحديد حالته (مستوفٍ أو غير مستوفٍ) قبل اعتماد التصريح",
                    "priority": "إلزامي قبل البدء",
                    "risk_score": 12,
                    "risk_initial": 12,
                })
            elif st == "na":
                lbl = "لا ينطبق ⚪"
            else:
                total_evaluated += 1
                safe_count += 1
                total_initial_risk_points += 4
                acceptable_max_points += 2
                total_actual_risk_points += 2
                if 2 > max_single_risk:
                    max_single_risk = 2
                lbl = "مستوفٍ ✅"
            items_out.append({"id": it.get("id", ""), "text": it.get("text", ""), "status": st, "status_label": lbl})
        if has_fail:
            failed_permits.add(p_code)
        if has_unchecked:
            unchecked_permits.add(p_code)
        if p_code and p_code not in existing_codes:
            permit_defs.append({
                "permit_code": p_code,
                "permit_id": f"PTW-{p_code[:4]}-{date_code}-{str(uuid.uuid4())[:4].upper()}",
                "permit_name": p_name,
                "conditions": f"فحص بنود التصريح ({len(items_out)} بنود)",
            })
            existing_codes.add(p_code)
        permit_checklists.append({
            "permit_code": p_code,
            "permit_name": p_name,
            "has_failed_item": has_fail,
            "has_unchecked_item": has_unchecked,
            "items": items_out,
        })

    compliance_score = round((safe_count / total_evaluated) * 100, 1) if total_evaluated > 0 else 100.0

    # فحص SIMOPS المحلي + فحص SIMOPS المؤسسي ضد قاعدة البيانات (Zone-based Cross-Team)
    simops_conflicts = []
    if has_hot_work and has_painting:
        simops_conflicts.append({
            "conflict_id": "SIMOPS-01",
            "severity": "CRITICAL",
            "title": "تعارض حرج: أعمال ساخنة/لحام مع دهانات ومذيبات قابلة للاشتعال (10% LEL Hard Stop)",
            "description": "لا يجوز اجتماع أعمال اللحام والقطع الساخنة مع أعمال الدهانات في نفس النطاق والوقت.",
            "blocked_permits": ["HOT_WORK", "CHEMICAL"],
        })
    if has_heights_crane and has_ground_traffic:
        simops_conflicts.append({
            "conflict_id": "SIMOPS-02",
            "severity": "HIGH",
            "title": "تداخل نطاق رأسي: أعمال أوناش وارتفاعات فوق حركة أفراد ومعدات",
            "description": "يلزم عزل المنطقة السفلية بالكامل بشريط تحذيري وأقماع.",
            "blocked_permits": [],
        })

    # فحص المنطقة والتصاريح النشطة في قاعدة البيانات (Cross-Zone SIMOPS)
    zone_key = payload.get("zone_code") or payload.get("zone_id") or "ROOF-CHILLER-01"
    zone_info = None
    if db_path is not None or persist:
        init_db(db_path)
        zone_info = get_zone_by_id_or_code(zone_key, db_path)
        if zone_info:
            db_active = get_active_permits_in_zone(zone_info["zone_id"], db_path)
            active_objs = []
            for row in db_active:
                p_enum = _PERMIT_CODE_TO_ENUM.get(row["permit_type"])
                if p_enum:
                    active_objs.append(
                        ActivePermit(
                            permit_id=row["permit_number"],
                            zone_id=zone_info["zone_code"],
                            permit_type=p_enum,
                            start_time=datetime.fromisoformat(row["valid_from"]),
                            end_time=datetime.fromisoformat(row["valid_until"]),
                        )
                    )
            ent_engine = EnterpriseSafetyEngine(active_objs)
            new_enums = [_PERMIT_CODE_TO_ENUM[p["permit_code"]] for p in permit_defs if p["permit_code"] in _PERMIT_CODE_TO_ENUM]
            db_conflicts = ent_engine.check_simops(zone_info["zone_code"], new_enums, now, valid_until_dt)
            simops_conflicts.extend(db_conflicts)

    # فحص صلاحية شهادة العامل إن وُجدت
    worker_competency_result = None
    worker_badge = payload.get("worker_badge")
    required_cert = payload.get("required_cert")
    if worker_badge and required_cert:
        init_db(db_path)
        conn = get_connection(db_path)
        w_row = conn.execute("SELECT * FROM workers_registry WHERE badge_qr_code = ?", (worker_badge,)).fetchone()
        conn.close()
        if w_row:
            certs_raw = json.loads(w_row["certifications"])
            certs_dt = {k: datetime.fromisoformat(v) for k, v in certs_raw.items()}
            worker_obj = Worker(w_row["worker_id"], w_row["full_name"], w_row["role"], certs_dt)
            is_comp, comp_msg = EnterpriseSafetyEngine([]).validate_worker_competency(worker_obj, required_cert)
            worker_competency_result = {
                "badge": worker_badge,
                "worker_name": w_row["full_name"],
                "required_cert": required_cert,
                "is_competent": is_comp,
                "message": comp_msg,
            }
        else:
            worker_competency_result = {
                "badge": worker_badge,
                "worker_name": "غير مسجل",
                "required_cert": required_cert,
                "is_competent": False,
                "message": f"❌ مرفوض: الكود ({worker_badge}) غير مسجل في قاعدة العمال.",
            }

    has_critical_simops = any(c["severity"] == "CRITICAL" for c in simops_conflicts)
    competency_failed = worker_competency_result is not None and not worker_competency_result["is_competent"]

    # قواعد اتخاذ القرار الآلي الـ 4
    if has_critical_simops or max_single_risk >= 15 or competency_failed:
        risk_tier = "CRITICAL_RED"
        is_hard_stop = True
        acceptance_status = "غير مقبول — إيقاف إجباري (Hard Stop) 🔴"
        if competency_failed:
            acceptance_note = worker_competency_result["message"]
        elif has_critical_simops:
            acceptance_note = "تم رصد تعارض أعمال متزامنة حرج (SIMOPS). يمنع النظام إصدار التصاريح حتى الفصل."
        else:
            acceptance_note = f"رصد خطر حرج ({max_single_risk}/25)؛ إيقاف إجباري حتى تعديل طريقة العمل وخفض الرقم."
        overall_status = "غير مطابق — إيقاف إجباري يمنع إصدار التصريح (حظر 🔴)"
    elif max_single_risk >= 10 or (acceptable_max_points > 0 and total_actual_risk_points > acceptable_max_points * 1.5):
        risk_tier = "HIGH_ORANGE"
        is_hard_stop = False
        acceptance_status = "مرتفع — يتطلب موافقة مزدوجة (مشرف السلامة + مدير الموقع) 🟠"
        acceptance_note = f"أعلى درجة خطر ({max_single_risk}/25)؛ يتطلب موافقة مزدوجة وفحصاً إضافياً."
        overall_status = "خطر مرتفع — يتطلب اعتماداً مزدوجاً 🟠"
    elif max_single_risk >= 5 or hazard_count > 0:
        risk_tier = "MEDIUM_YELLOW"
        is_hard_stop = False
        acceptance_status = "متوسط — يُسمح بالتصريح بشرط توثيق إجراءات التحكم 🟡"
        acceptance_note = f"نقاط الخطر الفعلية ({total_actual_risk_points}) مقابل الحد المقبول ({acceptable_max_points})."
        overall_status = "مقبول مشروطاً بتوثيق إجراءات التحكم 🟡"
    else:
        risk_tier = "LOW_GREEN"
        is_hard_stop = False
        acceptance_status = "مقبول ومصرح بالعمل فوراً 🟢"
        acceptance_note = f"نقاط الخطر الفعلية ({total_actual_risk_points}) تطابق الحد المقبول ({acceptable_max_points}) في النطاق الأخضر."
        overall_status = "مطابق ومستوفٍ للاشتراطات (آمن 🟢)"

    blocked_by_simops = set()
    for c in simops_conflicts:
        for bp in c.get("blocked_permits", []):
            blocked_by_simops.add(bp)

    permits_required = []
    for p in permit_defs:
        p_code = p["permit_code"]
        p_failed_check = p_code in failed_permits
        p_unchecked_check = p_code in unchecked_permits
        p_blocked = is_hard_stop or (p_code in blocked_by_simops) or p_failed_check or p_unchecked_check
        if p_failed_check:
            p_status = "موقوف — بند غير مستوفٍ بالتصريح 🔴"
            db_status = "SUSPENDED"
        elif p_unchecked_check:
            p_status = "معلق — بنود التصريح غير معلّمة ⚠️"
            db_status = "PENDING_APPROVAL"
        elif p_blocked:
            p_status = "موقوف / مرفوض (Hard Stop) 🔴"
            db_status = "SUSPENDED"
        elif p_code == "LOTO":
            p_status = "معلق حتى تسجيل قفل LOTO (PENDING_LOTO) 🔒"
            db_status = "PENDING_LOTO"
        elif risk_tier == "HIGH_ORANGE":
            p_status = "معلق — يتطلب موافقة مزدوجة 🟠"
            db_status = "PENDING_APPROVAL"
        else:
            p_status = f"نشط ومعتمد ({permit_duration_hours} ساعات) 🟢"
            db_status = "ACTIVE"

        permits_required.append({
            **p,
            "is_blocked": p_blocked,
            "status": p_status,
            "db_status": db_status,
            "validity_hours": permit_duration_hours,
        })

    contractor_name = payload.get("contractor_name", "AEC Cooling")
    client_company_name = payload.get("client_company_name", "الشركة المستضيفة / العميل")
    client_rep_name = payload.get("client_rep_name", "مسؤول المنشأة / العميل")
    site_name = payload.get("site_name", zone_info["zone_name"] if zone_info else "الموقع الميداني")
    inspector_name = payload.get("inspector_name", "مفتش السلامة (AEC Cooling)")
    task_description = payload.get("task_description", "فحص سلامة عام للمهمة")

    ra_uuid = payload.get("ra_id") or str(uuid.uuid4())
    ra_ref_no = f"RA-{date_code}-{ra_uuid[:6].upper()}"
    raw_audit = f"{ra_uuid}|{date_str}|{contractor_name}|{client_company_name}|{inspector_name}|{total_actual_risk_points}|{risk_tier}|{is_hard_stop}"
    audit_hash = hashlib.sha256(raw_audit.encode("utf-8")).hexdigest()

    # الحفظ الدائم في قاعدة البيانات المؤسسية (UUIDs) إذا طُلب persist=True
    if persist:
        init_db(db_path)
        if not zone_info:
            zone_info = get_zone_by_id_or_code("ROOF-CHILLER-01", db_path)
        conn = get_connection(db_path)
        ra_status = "REJECTED" if is_hard_stop else "APPROVED"
        offline_at = payload.get("offline_created_at") or now.isoformat()
        conn.execute(
            """
            INSERT OR REPLACE INTO risk_assessments
            (ra_id, ra_reference_no, zone_id, contractor_name, client_company_name, client_rep_name,
             inspector_name, task_description, overall_residual_risk, risk_tier, status, offline_created_at, audit_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ra_uuid, ra_ref_no, zone_info["zone_id"], contractor_name, client_company_name,
                client_rep_name, inspector_name, task_description, max_single_risk, risk_tier,
                ra_status, offline_at, audit_hash
            )
        )

        for p in permits_required:
            if not p["is_blocked"]:
                p_uuid = str(uuid.uuid4())
                fw_until = (valid_until_dt + timedelta(minutes=60)).isoformat() if p["permit_code"] == "HOT_WORK" else None
                conn.execute(
                    """
                    INSERT INTO permits_to_work
                    (permit_id, permit_number, ra_id, zone_id, permit_type, valid_from, valid_until,
                     fire_watch_required_until, status, issuer_sign_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p_uuid, p["permit_id"], ra_uuid, zone_info["zone_id"], p["permit_code"],
                        now.isoformat(), valid_until_dt.isoformat(), fw_until, p["db_status"], audit_hash[:16]
                    )
                )
                p["permit_uuid"] = p_uuid

        conn.commit()
        conn.close()
        log_audit_event(
            actor_name=inspector_name,
            action_taken=f"RA_SUBMITTED ({ra_status})",
            details=f"Zone: {zone_info['zone_code']} | Tier: {risk_tier} | Score: {total_actual_risk_points}",
            ra_id=ra_uuid,
            db_path=db_path
        )

    return {
        "ra_id": ra_uuid,
        "ra_reference_no": ra_ref_no,
        "zone_code": zone_info["zone_code"] if zone_info else zone_key,
        "contractor_name": contractor_name,
        "client_company_name": client_company_name,
        "client_rep_name": client_rep_name,
        "site_name": site_name,
        "inspector_name": inspector_name,
        "task_description": task_description,
        "date_str": date_str,
        "total_evaluated": total_evaluated,
        "safe_count": safe_count,
        "hazard_count": hazard_count,
        "compliance_score": compliance_score,
        "total_initial_risk_points": total_initial_risk_points,
        "total_actual_risk_points": total_actual_risk_points,
        "acceptable_max_points": acceptable_max_points,
        "max_single_risk": max_single_risk,
        "risk_reduction_pct": risk_reduction_pct,
        "risk_tier": risk_tier,
        "is_hard_stop": is_hard_stop,
        "acceptance_status": acceptance_status,
        "acceptance_note": acceptance_note,
        "overall_status": overall_status,
        "worker_competency": worker_competency_result,
        "simops_conflicts": simops_conflicts,
        "permits_required": permits_required,
        "permit_checklists": permit_checklists,
        "permit_duration_hours": permit_duration_hours,
        "audit_hash": audit_hash,
        "contractor_signature": payload.get("contractor_signature"),
        "client_signature": payload.get("client_signature"),
        "action_items": action_items,
        "all_inspected_items": all_inspected_items,
    }


def register_loto_lock(
    permit_id: str,
    equipment_tag: str,
    padlock_serial_no: str,
    isolation_type: str = "ELECTRICAL",
    locked_by: str = "AEC Cooling Technician",
    db_path: Path = None,
) -> Dict[str, Any]:
    """تسجيل قفل عزل الطاقة الفعلي (LOTO) وتفعيل التصريح المعلق"""
    init_db(db_path)
    conn = get_connection(db_path)
    lock_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO permit_loto_locks (lock_id, permit_id, equipment_tag, padlock_serial_no, isolation_type, locked_by)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (lock_id, permit_id, equipment_tag, padlock_serial_no, isolation_type, locked_by)
    )
    conn.execute(
        "UPDATE permits_to_work SET status = 'ACTIVE' WHERE permit_id = ? AND status = 'PENDING_LOTO'",
        (permit_id,)
    )
    conn.commit()
    conn.close()
    log_audit_event(locked_by, "LOTO_LOCK_APPLIED", f"Equipment: {equipment_tag}, Padlock: {padlock_serial_no}", permit_id=permit_id, db_path=db_path)
    return {"lock_id": lock_id, "permit_id": permit_id, "status": "ACTIVE"}


def close_permit(
    permit_id: str,
    closed_by: str = "HSE Supervisor",
    unlock_all_loto: bool = False,
    db_path: Path = None,
) -> Dict[str, Any]:
    """إغلاق التصريح مع التحقق الصارم من فك أقفال LOTO"""
    init_db(db_path)
    conn = get_connection(db_path)
    active_locks = conn.execute(
        "SELECT * FROM permit_loto_locks WHERE permit_id = ? AND unlocked_at IS NULL",
        (permit_id,)
    ).fetchall()

    if active_locks and not unlock_all_loto:
        conn.close()
        return {
            "closed": False,
            "error": f"يُمنع إغلاق التصريح: يوجد عدد ({len(active_locks)}) قفل عزل LOTO ما زال مركباً على المعدات.",
        }

    now_iso = datetime.now().isoformat()
    if active_locks and unlock_all_loto:
        conn.execute(
            "UPDATE permit_loto_locks SET unlocked_at = ? WHERE permit_id = ? AND unlocked_at IS NULL",
            (now_iso, permit_id)
        )

    close_hash = hashlib.sha256(f"{permit_id}|{closed_by}|{now_iso}".encode("utf-8")).hexdigest()[:16]
    conn.execute(
        "UPDATE permits_to_work SET status = 'CLOSED', closed_by_sign_hash = ? WHERE permit_id = ?",
        (close_hash, permit_id)
    )
    conn.commit()
    conn.close()
    log_audit_event(closed_by, "PERMIT_CLOSED", f"Unlocked LOTO locks: {len(active_locks)}", permit_id=permit_id, db_path=db_path)
    return {"closed": True, "permit_id": permit_id, "status": "CLOSED"}
