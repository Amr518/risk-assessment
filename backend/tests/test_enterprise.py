import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from fastapi.testclient import TestClient

from app.database import init_db, list_zones, list_workers, list_all_permits
from app.engine import (
    EnterpriseSafetyEngine,
    Worker,
    HazardItem,
    ActivePermit,
    PermitType,
    RiskLevel,
    evaluate_assessment,
    register_loto_lock,
    close_permit,
)
from app.main import app


class TestEnterpriseRAandPTW(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_enterprise.db"
        init_db(self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_enterprise_worker_competency_and_hazard_engine(self):
        now = datetime.now()
        existing = [
            ActivePermit("PTW-2026-089", "LINE-02", PermitType.CONFINED_SPACE, now - timedelta(hours=1), now + timedelta(hours=4))
        ]
        eng = EnterpriseSafetyEngine(existing)

        valid_welder = Worker("EMP-405", "أحمد محمود", "لحام", {"Certified_Welder_6G": now + timedelta(days=90)})
        expired_worker = Worker("EMP-407", "كريم حسن", "ارتفاعات", {"Working_At_Height": now - timedelta(days=5)})

        ok, _ = eng.validate_worker_competency(valid_welder, "Certified_Welder_6G")
        self.assertTrue(ok)
        ok_exp, msg_exp = eng.validate_worker_competency(expired_worker, "Working_At_Height")
        self.assertFalse(ok_exp)
        self.assertIn("منتهية", msg_exp)

        hazards = [
            HazardItem("HAZ-01", "شرر لحام", 4, 5, ["بطانية حريق"], 1, 5, PermitType.HOT_WORK, requires_photo=True, photo_uploaded=True),
            HazardItem("HAZ-02", "عمل على ارتفاع", 4, 4, ["حزام أمان"], 1, 4, PermitType.HEIGHT, requires_photo=True, photo_uploaded=True),
        ]
        ra_res = eng.evaluate_risk_assessment(hazards)
        self.assertTrue(ra_res["is_valid"])
        conflicts = eng.check_simops("LINE-02", ra_res["required_permits"], now, now + timedelta(hours=3))
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["severity"], "CRITICAL")

    def test_cross_zone_db_simops_and_loto_interlock(self):
        # 1. فريق أول يفتح تصريح دهانات (CHEMICAL) في TANK-FARM-01
        paint_payload = {
            "zone_code": "TANK-FARM-01",
            "inspector_name": "م. سامي",
            "selected_modules": ["step_8_painting_supports"],
            "answers": [{"question_id": "s8_q1", "status": "safe"}]
        }
        res1 = evaluate_assessment(paint_payload, db_path=self.db_path, persist=True)
        self.assertFalse(res1["is_hard_stop"])

        # 2. فريق ثانٍ يحاول فتح تصريح لحام (HOT_WORK) في نفس المنطقة TANK-FARM-01 -> يجب منعه بـ SIMOPS!
        weld_payload = {
            "zone_code": "TANK-FARM-01",
            "inspector_name": "م. أحمد",
            "selected_modules": ["step_3_chiller_welding"],
            "answers": [{"question_id": "s3_q1", "status": "safe"}]
        }
        res2 = evaluate_assessment(weld_payload, db_path=self.db_path, persist=True)
        self.assertTrue(res2["is_hard_stop"])
        self.assertGreaterEqual(len(res2["simops_conflicts"]), 1)

        # 3. اختبار دورة LOTO الكاملة في ROOF-CHILLER-01
        loto_payload = {
            "zone_code": "ROOF-CHILLER-01",
            "inspector_name": "م. سامي",
            "worker_badge": "EMP-406",
            "required_cert": "LOTO_Authorized",
            "selected_modules": ["step_5_chiller_vacuum_charging"],
            "answers": [{"question_id": "s5_q1", "status": "safe"}]
        }
        res3 = evaluate_assessment(loto_payload, db_path=self.db_path, persist=True)
        self.assertFalse(res3["is_hard_stop"])
        loto_p = next(p for p in res3["permits_required"] if p["permit_code"] == "LOTO")
        self.assertEqual(loto_p["db_status"], "PENDING_LOTO")
        p_uuid = loto_p["permit_uuid"]

        # تركيب القفل الفعلي -> يتحول إلى ACTIVE
        lock_res = register_loto_lock(p_uuid, "CHILLER-MCC-01", "PAD-9981", "ELECTRICAL", "EMP-406", db_path=self.db_path)
        self.assertEqual(lock_res["status"], "ACTIVE")

        # محاولة إغلاق التصريح بدون فك القفل -> مرفوضة!
        fail_close = close_permit(p_uuid, "HSE Manager", unlock_all_loto=False, db_path=self.db_path)
        self.assertFalse(fail_close["closed"])

        # الإغلاق مع فك القفل -> ينجح!
        ok_close = close_permit(p_uuid, "HSE Manager", unlock_all_loto=True, db_path=self.db_path)
        self.assertTrue(ok_close["closed"])

    def test_expired_worker_certification_triggers_hard_stop(self):
        # EMP-407 شهادته Working_At_Height منتهية الصلاحية في البذرة الأولية
        payload = {
            "zone_code": "ROOF-CHILLER-01",
            "worker_badge": "EMP-407",
            "required_cert": "Working_At_Height",
            "selected_modules": ["step_7_piping_heights_crane_scaffold"],
            "answers": [{"question_id": "s7_q1", "status": "safe"}]
        }
        res = evaluate_assessment(payload, db_path=self.db_path, persist=False)
        self.assertTrue(res["is_hard_stop"])
        self.assertFalse(res["worker_competency"]["is_competent"])

    def test_fastapi_enterprise_endpoints_and_pdf(self):
        client = TestClient(app)
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertGreaterEqual(len(client.get("/api/enterprise/zones").json()["zones"]), 4)
        self.assertGreaterEqual(len(client.get("/api/enterprise/workers").json()["workers"]), 3)

        pdf_res = client.post("/api/assessments/export-pdf", json={
            "zone_code": "ROOF-CHILLER-01",
            "contractor_name": "AEC Cooling",
            "client_company_name": "شركة القاهرة للأدوية",
            "selected_modules": ["step_3_chiller_welding"],
            "answers": [{"question_id": "s3_q1", "status": "safe"}]
        })
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

    def test_unchecked_permit_items_raise_risk_level(self):
        """التحقق من أن ترك بنود التصريح فارغة (unchecked) يرفع درجة الخطورة ويعلق التصريح"""
        payload = {
            "zone_code": "ROOF-CHILLER-01",
            "selected_modules": ["step_3_chiller_welding"],
            "answers": [{"question_id": "s3_q1", "status": "safe"}],
            "permit_checklists": [
                {
                    "permit_code": "HOT_WORK",
                    "permit_name": "تصريح العمل الساخن (Hot Work Permit)",
                    "items": [
                        {"id": "hw_p01", "text": "إخلاء 11 متر", "status": "unchecked"}
                    ]
                }
            ]
        }
        res = evaluate_assessment(payload, db_path=self.db_path, persist=False)
        self.assertIn(res["risk_tier"], ("HIGH_ORANGE", "CRITICAL_RED"))
        self.assertGreaterEqual(res["max_single_risk"], 12)
        hw_permit = next(p for p in res["permits_required"] if p["permit_code"] == "HOT_WORK")
        self.assertTrue(hw_permit["is_blocked"])
        self.assertIn("غير معلّمة", hw_permit["status"])


if __name__ == "__main__":
    unittest.main()
