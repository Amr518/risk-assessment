"""
TDD Test Suite (Stage 2 - Red Stage): Comprehensive Field Inspection Printing & Signature Fidelity System
Architectural Reference: DECISIONS.md (Decision D-003) & STAGE2_ARCHITECT_2026-11-28.md

Covers:
1. Base64 signature image decoding with RGBA transparency (Pillow flattening to solid white RGB).
2. ReportLab PDF generation with signatures and full inspected items table (all_inspected_items).
3. Export PDF API endpoint (/api/assessments/export-pdf).
4. Frontend validation (Screen 3 checklist container, print button, @media print CSS, Pointer Events, canvas-to-img mirroring).
5. Standalone offline HTML builder contract (full checklist rendering in offline print).
"""

import io
import re
import base64
import unittest
from pathlib import Path
from PIL import Image as PILImage, ImageDraw as PILImageDraw
from reportlab.platypus import Image as RLImage
from fastapi.testclient import TestClient

from app.main import app
from app.pdf_generator import _decode_signature_image, generate_pdf_report
from app.engine import evaluate_assessment


def create_sample_signature_data_url(width: int = 180, height: int = 70, transparent: bool = True) -> str:
    """Helper to generate a realistic Base64 PNG signature data URL with transparent background."""
    mode = "RGBA" if transparent else "RGB"
    bg_color = (0, 0, 0, 0) if transparent else (255, 255, 255)
    img = PILImage.new(mode, (width, height), bg_color)
    draw = PILImageDraw.Draw(img)
    stroke_color = (15, 76, 129, 255) if transparent else (15, 76, 129)
    # Draw simulated signature strokes
    draw.line([(10, 35), (35, 15), (70, 50), (110, 20), (160, 45)], fill=stroke_color, width=3)
    draw.ellipse([(55, 20), (75, 40)], outline=stroke_color, width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


class TestSignatureAndPrintBackend(unittest.TestCase):
    """Unit and Integration tests for signature image decoding and PDF report generation."""

    def test_decode_signature_image_flattens_rgba_transparency_to_white(self):
        """
        Verify that _decode_signature_image handles RGBA transparent canvas PNGs by
        compositing/flattening onto a solid white (#ffffff) RGB background with Pillow.
        Fails on unflattened RGBA buffers to prevent dark/corrupted artifacts in ReportLab.
        """
        data_url = create_sample_signature_data_url(transparent=True)
        rl_img = _decode_signature_image(data_url)

        self.assertIsNotNone(rl_img, "Expected valid ReportLab Image object from data URL")
        self.assertIsInstance(rl_img, RLImage, "Result should be an instance of reportlab.platypus.Image")
        self.assertEqual(rl_img.drawWidth, 110)
        self.assertEqual(rl_img.drawHeight, 34)

        # Inspect the underlying image stream inside the ReportLab Image
        rl_img._fn.seek(0)
        decoded_pil = PILImage.open(rl_img._fn)

        # Architectural Rule: Transparent alpha channel must be flattened to solid RGB
        self.assertEqual(
            decoded_pil.mode,
            "RGB",
            f"Expected decoded signature mode to be flattened RGB, but found '{decoded_pil.mode}'. "
            "Pillow alpha-flattening is required."
        )

        # The previously transparent pixel at (0, 0) must now be pure white (255, 255, 255)
        bg_pixel = decoded_pil.getpixel((0, 0))
        self.assertEqual(
            bg_pixel,
            (255, 255, 255),
            f"Expected flattened background to be solid white (255, 255, 255), got {bg_pixel}"
        )

    def test_decode_signature_image_edge_cases(self):
        """Verify graceful error handling for invalid or empty signature inputs."""
        self.assertIsNone(_decode_signature_image(None))
        self.assertIsNone(_decode_signature_image(""))
        self.assertIsNone(_decode_signature_image("not-a-valid-data-url"))
        self.assertIsNone(_decode_signature_image("data:image/png;base64,invalid_corrupt_data!!!"))

    def test_pdf_report_with_all_inspected_items_and_signatures(self):
        """
        Verify that generate_pdf_report builds a complete, valid PDF containing both dual
        signatures and the comprehensive inspection checklist items.
        """
        eval_data = {
            "ra_id": "RA-TDD-001",
            "date_str": "2026-11-28 14:30",
            "zone_code": "ROOF-CHILLER-01",
            "zone_name": "سطح المبنى عند الشيلرات",
            "site_name": "موقع الشيلرات",
            "inspector_name": "مفتش السلامة",
            "contractor_name": "AEC Cooling",
            "client_company_name": "شركة العميل",
            "client_rep_name": "م. أحمد",
            "compliance_score": 75.0,
            "acceptance_status": "مشروط",
            "max_single_risk": 9,
            "total_actual_risk_points": 13,
            "acceptable_max_points": 20,
            "is_hard_stop": False,
            "simops_conflicts": [],
            "permits_required": [
                {
                    "permit_code": "HOT_WORK",
                    "permit_name": "تصريح أعمال ساخنة",
                    "status": "موافق عليه",
                    "conditions": "توفير طفايات حريق وبطانية عازلة",
                    "permit_id": "PTW-HW-001"
                }
            ],
            "action_items": [
                {
                    "question_id": "s3_q2",
                    "module_name": "لحام الشيلرات",
                    "question_text": "تأمين بيئة العمل من الشرر",
                    "hazard_desc": "تطاير شرر اللحام",
                    "action": "استخدام بطانية حريق",
                    "priority": "عاجل",
                    "risk_score": 9,
                }
            ],
            "all_inspected_items": [
                {
                    "question_id": "s3_q1",
                    "module_name": "لحام الشيلرات",
                    "question_text": "فحص ماكينة اللحام والوصلات والتأريض",
                    "status": "safe",
                    "status_label": "مستوفٍ وآمن ✅",
                    "actual_score": 4,
                },
                {
                    "question_id": "s3_q2",
                    "module_name": "لحام الشيلرات",
                    "question_text": "تأمين بيئة العمل من الشرر",
                    "status": "hazard",
                    "status_label": "يوجد خطر ⚠️",
                    "actual_score": 9,
                },
                {
                    "question_id": "s3_q3",
                    "module_name": "لحام الشيلرات",
                    "question_text": "فحص أسطوانات الغاز الحامل والمحابس",
                    "status": "na",
                    "status_label": "لا ينطبق ⚪",
                    "actual_score": 0,
                },
            ],
            "contractor_signature": create_sample_signature_data_url(transparent=True),
            "client_signature": create_sample_signature_data_url(transparent=True),
            "audit_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        }

        pdf_bytes = generate_pdf_report(eval_data)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"), "Generated output must be a valid PDF document")
        self.assertGreater(len(pdf_bytes), 10000, "PDF bytes should be substantial (> 10KB)")

    def test_export_pdf_endpoint_accepts_signatures_and_returns_pdf(self):
        """
        Integration test: POST /api/assessments/export-pdf with contractor and client
        signatures and answers, asserting 200 OK and PDF payload response.
        """
        client = TestClient(app)
        payload = {
            "zone_code": "ROOF-CHILLER-01",
            "inspector_name": "م. أحمد محمود",
            "contractor_name": "AEC Cooling",
            "client_company_name": "الشركة المضيفة",
            "client_rep_name": "م. خالد حسن",
            "site_name": "موقع الشيلرات الرئيسي",
            "task_description": "فحص شامل وإصدار تصاريح",
            "answers": [
                {
                    "question_id": "s3_q1",
                    "status": "safe",
                    "question_text": "فحص ماكينة اللحام والوصلات",
                    "module_name": "أعمال اللحام"
                },
                {
                    "question_id": "s3_q2",
                    "status": "hazard",
                    "action": "توفير بطانية حريق",
                    "priority": "عاجل",
                    "question_text": "تأمين الشرر المتطاير",
                    "module_name": "أعمال اللحام"
                },
                {
                    "question_id": "s3_q3",
                    "status": "na",
                    "question_text": "فحص أسطوانات غاز الأرجون",
                    "module_name": "أعمال اللحام"
                }
            ],
            "contractor_signature": create_sample_signature_data_url(transparent=True),
            "client_signature": create_sample_signature_data_url(transparent=True),
            "persist": False
        }

        response = client.post("/api/assessments/export-pdf", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("content-type"), "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn("AEC_Cooling_RA_PTW.pdf", response.headers.get("content-disposition", ""))


class TestFrontendPrintAndSignatureContracts(unittest.TestCase):
    """Static contracts & DOM validation tests for frontend/index.html."""

    @classmethod
    def setUpClass(cls):
        frontend_path = Path(__file__).resolve().parent.parent.parent / "frontend" / "index.html"
        assert frontend_path.exists(), f"frontend/index.html not found at {frontend_path}"
        with open(frontend_path, "r", encoding="utf-8") as f:
            cls.html_content = f.read()

    def test_screen_result_contains_all_inspected_items_container(self):
        """
        Verify that screen 3 (#screen-result) contains a dedicated container element
        (#all-inspected-container or #all-inspected-list-container) and JavaScript
        function renderAllInspectedChecklist to render all 49+ inspected points.
        """
        # 1. Container element in HTML
        has_container = (
            'id="all-inspected-container"' in self.html_content or
            'id="all-inspected-list-container"' in self.html_content
        )
        self.assertTrue(
            has_container,
            "frontend/index.html must contain an '#all-inspected-container' or '#all-inspected-list-container' "
            "element in #screen-result for rendering all inspection items."
        )

        # 2. JavaScript rendering function
        self.assertIn(
            "renderAllInspectedChecklist",
            self.html_content,
            "frontend/index.html must define 'renderAllInspectedChecklist' to inject inspected items."
        )

    def test_screen_result_contains_print_report_button(self):
        """
        Verify the presence of the dedicated 'طباعة التقرير' button (#btn-print-report)
        configured to trigger window.print().
        """
        self.assertIn(
            'id="btn-print-report"',
            self.html_content,
            "frontend/index.html must contain a button with id='btn-print-report'."
        )
        # Check that window.print is invoked or bound to the print action
        self.assertIn(
            "window.print",
            self.html_content,
            "frontend/index.html must include window.print() invocation for print functionality."
        )

    def test_media_print_css_stylesheet_rules(self):
        """
        Verify that frontend/index.html contains comprehensive @media print CSS rules:
        - Hides UI buttons, headers, and navigation elements.
        - Hides canvases and ensures mirrored signature images are printed.
        - Formats the print layout and checklist table without scroll cutoffs.
        """
        self.assertIn(
            "@media print",
            self.html_content,
            "frontend/index.html must define an '@media print' stylesheet."
        )

        # Extract @media print block
        print_match = re.search(r"@media\s+print\s*\{([\s\S]*?)\}\s*(?:</style>|@media|\n[a-z.#])", self.html_content)
        self.assertIsNotNone(print_match, "Failed to parse @media print block in frontend/index.html")
        print_css = print_match.group(1)

        # Verify UI controls hiding
        for selector in ["btn-print-report", "btn-download-pdf", "btn-restart"]:
            self.assertTrue(
                selector in print_css or "button" in print_css,
                f"@media print must hide interactive control '{selector}'."
            )

        # Canvas must be hidden in print to avoid blank rendering
        self.assertTrue(
            re.search(r"canvas\s*\{[^}]*display:\s*none", print_css),
            "@media print must hide HTML5 <canvas> elements (display: none !important) to avoid blank print rendering."
        )

        # Mirrored signature images (.sig-print-img) must be displayed in print
        self.assertTrue(
            re.search(r"\.sig-print-img\s*\{[^}]*display:\s*block", print_css),
            "@media print must display '.sig-print-img' elements (display: block !important)."
        )

    def test_pointer_events_support_for_signatures(self):
        """
        Verify that signature drawing pads use modern Pointer Events (pointerdown,
        pointermove, pointerup) for unified stylus/touch/mouse precision on tablets.
        """
        self.assertIn(
            "pointerdown",
            self.html_content,
            "Signature pad initialization must listen for 'pointerdown' events."
        )
        self.assertIn(
            "pointermove",
            self.html_content,
            "Signature pad initialization must listen for 'pointermove' events."
        )
        self.assertIn(
            "pointerup",
            self.html_content,
            "Signature pad initialization must listen for 'pointerup' events."
        )

    def test_canvas_to_image_mirroring_elements_and_lifecycle(self):
        """
        Verify that canvas signatures are mirrored to <img> elements for print preview fidelity:
        - Presence of #sig-contractor-img and #sig-client-img.
        - syncSignatureImages function and beforeprint event listener.
        """
        self.assertIn(
            'id="sig-contractor-img"',
            self.html_content,
            "frontend/index.html must contain <img> element with id='sig-contractor-img'."
        )
        self.assertIn(
            'id="sig-client-img"',
            self.html_content,
            "frontend/index.html must contain <img> element with id='sig-client-img'."
        )
        self.assertIn(
            "syncSignatureImages",
            self.html_content,
            "frontend/index.html must define 'syncSignatureImages' function to mirror canvas to <img>."
        )
        self.assertIn(
            "beforeprint",
            self.html_content,
            "frontend/index.html must register a 'beforeprint' event listener to sync signatures before printing."
        )


class TestOfflineBuilderInspectionChecklistContract(unittest.TestCase):
    """Verify that standalone offline builder scripts render all inspected points in print."""

    def test_offline_builder_renders_all_inspected_items_table(self):
        """
        Verify that scripts/build_offline.py includes evalData.all_inspected_items
        in renderPrintableReport to ensure offline reports match online PDF reports.
        """
        builder_path = Path(__file__).resolve().parent.parent.parent / "scripts" / "build_offline.py"
        self.assertTrue(builder_path.exists(), f"scripts/build_offline.py not found at {builder_path}")
        with open(builder_path, "r", encoding="utf-8") as f:
            builder_code = f.read()

        match = re.search(r"function\s+renderPrintableReport\s*\(evalData,\s*payload\)\s*\{([\s\S]*?)\n\s*const\s+origFetch", builder_code)
        self.assertIsNotNone(match, "Could not locate renderPrintableReport function in scripts/build_offline.py")
        func_body = match.group(1)

        self.assertIn(
            "all_inspected_items",
            func_body,
            "scripts/build_offline.py renderPrintableReport must iterate over 'all_inspected_items'."
        )


class TestSecurityControls(unittest.TestCase):
    """Security verification tests for decompression bombs, MIME restrictions, and XSS prevention."""

    def test_security_signature_decompression_bomb_and_bounds_rejection(self):
        """Verify that oversized images, decompression bombs, and non-image MIME types are rejected."""
        # 1. Non-whitelisted MIME type (e.g. HTML or SVG)
        html_payload = "data:text/html;base64," + base64.b64encode(b"<script>alert(1)</script>").decode()
        self.assertIsNone(_decode_signature_image(html_payload), "Non-image MIME types must be rejected")

        # 2. Oversized data URL payload (> 2MB)
        large_payload = "data:image/png;base64," + ("A" * 2_000_001)
        self.assertIsNone(_decode_signature_image(large_payload), "Payloads > 2MB must be rejected")

        # 3. Oversized image dimensions (> 2048px)
        bomb_img = PILImage.new("RGBA", (2500, 100), (0, 0, 0, 0))
        buf = io.BytesIO()
        bomb_img.save(buf, format="PNG")
        bomb_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        self.assertIsNone(_decode_signature_image(bomb_b64), "Images with dimensions > 2048px must be rejected")

    def test_security_frontend_xss_protection_contracts(self):
        """Verify that frontend/index.html uses safe DOM methods (textContent) for checklist items."""
        frontend_path = Path(__file__).resolve().parent.parent.parent / "frontend" / "index.html"
        content = frontend_path.read_text(encoding="utf-8")

        # Must use textContent for question_text and action
        self.assertIn("tdQ.textContent = item.question_text", content)
        self.assertIn("tdAct.textContent = actionText", content)
        self.assertIn("Safe DOM Construction - XSS Protected", content)

    def test_security_offline_builder_sanitization_contracts(self):
        """Verify that scripts/build_offline.py escapes HTML and validates signature URLs."""
        builder_path = Path(__file__).resolve().parent.parent.parent / "scripts" / "build_offline.py"
        content = builder_path.read_text(encoding="utf-8")

        self.assertIn("function esc(str)", content)
        self.assertIn("esc(it.question_text", content)
        self.assertIn("renderSig", content)


if __name__ == "__main__":
    unittest.main()
