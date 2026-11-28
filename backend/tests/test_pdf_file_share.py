"""
TDD Test Suite (Stage 2 - Red Stage): Native PDF Document File Sharing via WhatsApp & Web Share API
Architectural Reference: DECISIONS.md (Decision D-005) & STAGE2_ARCHITECT_PDF_SHARE_2026-11-28.md

Covers:
1. Button UI Update & Processing State:
   - #btn-send-whatsapp contains explicit text referencing PDF document file sharing ('PDF' or '📄').
   - Button implements loading state transition (disabled during generation, loading indicator '⏳' / 'جاري تجهيز', re-enabled in finally).
   - Button remains isolated in @media print with 'display: none !important;'.

2. Dual PDF Blob Generation Pipeline:
   - Presence of getReportPdfBlob(evalData, payload) in frontend/index.html.
   - Handles online backend export via POST /api/assessments/export-pdf with application/pdf blob handling.
   - Handles offline / static fallback with client-side PDF generation (generateClientSidePdfBlob / html2pdf / jspdf).

3. Native File Sharing Logic (Web Share API Level 2):
   - Constructs standard File object from blob: new File([blob], filename, { type: 'application/pdf' }).
   - Validates file sharing capability via navigator.canShare && navigator.canShare({ files: [pdfFile] }).
   - Invokes navigator.share with files array: navigator.share({ files: [pdfFile], title: ..., text: ... }).

4. Desktop & Fallback Logic:
   - Automatic browser file download when file sharing is unsupported (canShare is false or desktop browser).
   - Opens WhatsApp URL with executive summary text.
   - Displays guidance notification/toast informing user that PDF was downloaded and can be attached to WhatsApp.

5. Standalone Offline Builder Contract:
   - scripts/build_offline.py includes the PDF file sharing pipeline in the offline bundle.
   - Offline bundle (offline/PRJ-29-offline.html) contains getReportPdfBlob, client-side PDF generation, and Web Share Level 2 capabilities.

6. Backend PDF Generation Integration:
   - POST /api/assessments/export-pdf returns valid application/pdf binary stream with %PDF- header.
"""

import re
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app


class TestPdfFileShareUIContracts(unittest.TestCase):
    """Verifies button UI requirements, text update, loading state, and print isolation."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_path = cls.project_root / "frontend" / "index.html"
        assert cls.frontend_path.exists(), f"frontend/index.html not found at {cls.frontend_path}"
        cls.html_content = cls.frontend_path.read_text(encoding="utf-8")

        # Extract sendWhatsAppReport function body
        match = re.search(
            r"(?:async\s+)?function\s+sendWhatsAppReport\s*\([^)]*\)\s*\{([\s\S]*?)\n\s*\}\n\s*(?:const|let|var)\s+btnWhatsApp",
            cls.html_content,
        )
        cls.handler_code = match.group(1) if match else ""

    def test_whatsapp_button_text_references_pdf_document(self):
        """
        Verify that #btn-send-whatsapp in frontend/index.html contains explicit text
        referencing PDF document file sharing (e.g., 'PDF' or '📄') rather than generic text sharing.
        Per Architect Spec: 'مشاركة تقرير PDF عبر واتساب 📄💬'.
        """
        button_match = re.search(
            r'<button\s+id="btn-send-whatsapp"[^>]*>([\s\S]*?)</button>',
            self.html_content,
        )
        self.assertIsNotNone(
            button_match,
            "frontend/index.html must contain '<button id=\"btn-send-whatsapp\"'",
        )
        button_inner = button_match.group(1)

        # Must explicitly reference PDF or PDF document icon 📄
        has_pdf_ref = "PDF" in button_inner or "📄" in button_inner
        self.assertTrue(
            has_pdf_ref,
            f"Expected #btn-send-whatsapp to contain 'PDF' or '📄' document reference, got: '{button_inner.strip()}'. "
            "Must reflect PDF document file sharing (e.g., 'مشاركة تقرير PDF عبر واتساب 📄💬').",
        )

    def test_whatsapp_button_loading_state_transition(self):
        """
        Verify that sendWhatsAppReport implements a loading state transition for #btn-send-whatsapp:
        - Disables the button while generating the PDF blob.
        - Updates inner text to indicate preparation (e.g. 'جاري تجهيز' or '⏳').
        - Re-enables the button in a finally block.
        """
        self.assertTrue(
            bool(self.handler_code),
            "sendWhatsAppReport function definition not found in frontend/index.html",
        )
        has_button_disable = (
            "btnWhatsApp.disabled = true" in self.handler_code
            or "disabled = true" in self.handler_code
            or "disabled=true" in self.handler_code
        )
        has_loading_text = (
            "جاري تجهيز" in self.handler_code
            or "جاري إنشاء" in self.handler_code
            or "⏳" in self.handler_code
        )
        has_button_reenable = (
            "finally" in self.handler_code
            and (
                "disabled = false" in self.handler_code
                or "disabled=false" in self.handler_code
            )
        )

        self.assertTrue(
            has_button_disable and has_loading_text and has_button_reenable,
            "sendWhatsAppReport must implement loading state transition for #btn-send-whatsapp "
            "(disabling button, displaying loading indicator 'جاري تجهيز... ⏳', and re-enabling in finally).",
        )

    def test_whatsapp_button_isolated_in_media_print(self):
        """
        Verify that #btn-send-whatsapp remains explicitly hidden in @media print
        with display: none !important.
        """
        print_match = re.search(
            r"@media\s+print\s*\{([\s\S]*?)\}\s*(?:</style>|@media|\n[a-z.#])",
            self.html_content,
        )
        self.assertIsNotNone(print_match, "Failed to parse @media print block in frontend/index.html")
        print_css = print_match.group(1)

        self.assertIn(
            "#btn-send-whatsapp",
            print_css,
            "@media print must include #btn-send-whatsapp to ensure it never appears on printed reports or PDFs.",
        )


class TestPdfBlobPipelineContracts(unittest.TestCase):
    """Verifies the dual-engine PDF Blob generation pipeline."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_path = cls.project_root / "frontend" / "index.html"
        cls.html_content = cls.frontend_path.read_text(encoding="utf-8")

    def test_get_report_pdf_blob_function_declared(self):
        """
        Verify that frontend/index.html declares getReportPdfBlob(evalData, payload)
        as an async function or callable returning a PDF Blob.
        """
        has_blob_func = (
            "getReportPdfBlob" in self.html_content
            or "async function getReportPdfBlob" in self.html_content
            or "const getReportPdfBlob" in self.html_content
        )
        self.assertTrue(
            has_blob_func,
            "frontend/index.html must declare 'getReportPdfBlob(evalData, payload)' "
            "as the core pipeline function for generating application/pdf blobs.",
        )

    def test_get_report_pdf_blob_handles_online_backend_export(self):
        """
        Verify that getReportPdfBlob invokes POST /api/assessments/export-pdf
        and checks for a valid blob response with type 'application/pdf'.
        """
        self.assertIn(
            "getReportPdfBlob",
            self.html_content,
            "getReportPdfBlob function missing.",
        )
        # Check that it invokes export-pdf endpoint
        self.assertIn(
            "/api/assessments/export-pdf",
            self.html_content,
            "getReportPdfBlob must invoke POST /api/assessments/export-pdf when online.",
        )
        # Check that it verifies application/pdf or blob.type
        has_pdf_type_check = (
            "application/pdf" in self.html_content
            or "type.includes('pdf')" in self.html_content
            or 'type.includes("pdf")' in self.html_content
        )
        self.assertTrue(
            has_pdf_type_check,
            "getReportPdfBlob must validate that the received blob is of type 'application/pdf'.",
        )

    def test_get_report_pdf_blob_handles_offline_client_side_fallback(self):
        """
        Verify that getReportPdfBlob includes client-side PDF generation fallback
        (e.g., generateClientSidePdfBlob, html2pdf, or jspdf) for offline environments
        and GitHub Pages static hosting.
        """
        self.assertIn(
            "getReportPdfBlob",
            self.html_content,
            "getReportPdfBlob function missing.",
        )
        has_client_fallback = (
            "generateClientSidePdfBlob" in self.html_content
            or "html2pdf" in self.html_content
            or "jspdf" in self.html_content
            or "outputPdf" in self.html_content
        )
        self.assertTrue(
            has_client_fallback,
            "getReportPdfBlob must implement client-side PDF fallback (e.g., generateClientSidePdfBlob) "
            "when backend is unreachable or in offline mode.",
        )


class TestNativeFileSharingContracts(unittest.TestCase):
    """Verifies Web Share API Level 2 native file sharing specifications."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_path = cls.project_root / "frontend" / "index.html"
        cls.html_content = cls.frontend_path.read_text(encoding="utf-8")

    def test_constructs_file_object_with_pdf_mime_type(self):
        """
        Verify that the sharing script constructs a standard File object:
        new File([blob], filename, { type: 'application/pdf' })
        with .pdf extension.
        """
        has_file_constructor = re.search(
            r"new\s+File\s*\(\s*\[[^\]]+\]\s*,\s*[^,]+,\s*\{[^}]*type:\s*['\"]application/pdf['\"]",
            self.html_content,
        )
        self.assertIsNotNone(
            has_file_constructor,
            "frontend/index.html must construct a standard File object with type 'application/pdf' "
            "(e.g., new File([blob], filename, { type: 'application/pdf' })).",
        )

    def test_checks_navigator_can_share_with_files(self):
        """
        Verify that the sharing logic inspects navigator.canShare with files array:
        navigator.canShare && navigator.canShare({ files: [pdfFile] })
        prior to invoking Web Share API.
        """
        has_can_share = (
            "navigator.canShare" in self.html_content
            and "files:" in self.html_content
        )
        self.assertTrue(
            has_can_share,
            "frontend/index.html must check 'navigator.canShare && navigator.canShare({ files: [...] })' "
            "to verify Web Share API Level 2 file sharing support.",
        )

    def test_invokes_navigator_share_with_files_array(self):
        """
        Verify that navigator.share is called with the 'files' parameter containing the PDF File object.
        """
        share_match = re.search(
            r"navigator\.share\s*\(\s*\{[\s\S]*?files:\s*\[[\s\S]*?\]",
            self.html_content,
        )
        self.assertIsNotNone(
            share_match,
            "navigator.share must be called with a 'files' array containing the PDF file object "
            "to attach the document directly in WhatsApp.",
        )


class TestDesktopFallbackContracts(unittest.TestCase):
    """Verifies fallback behaviour when native file sharing is unsupported (e.g. desktop browsers)."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_path = cls.project_root / "frontend" / "index.html"
        cls.html_content = cls.frontend_path.read_text(encoding="utf-8")

        # Extract sendWhatsAppReport function body
        match = re.search(
            r"(?:async\s+)?function\s+sendWhatsAppReport\s*\([^)]*\)\s*\{([\s\S]*?)\n\s*\}\n\s*(?:const|let|var)\s+btnWhatsApp",
            cls.html_content,
        )
        cls.handler_code = match.group(1) if match else ""

    def test_desktop_fallback_triggers_automatic_file_download(self):
        """
        Verify that when file sharing is unsupported, the WhatsApp share flow automatically triggers
        PDF file download to the user device (e.g., via triggerBrowserDownload(blob) or direct anchor click).
        """
        self.assertTrue(
            bool(self.handler_code),
            "sendWhatsAppReport function definition not found in frontend/index.html",
        )
        has_download_trigger = (
            "triggerBrowserDownload" in self.handler_code
            or "downloadPdfBlob" in self.handler_code
            or (
                "createObjectURL" in self.handler_code
                and "download" in self.handler_code
                and ".click()" in self.handler_code
            )
        )
        self.assertTrue(
            has_download_trigger,
            "sendWhatsAppReport fallback path must trigger automatic download of the PDF blob to the user device.",
        )

    def test_desktop_fallback_opens_whatsapp_with_summary_text(self):
        """
        Verify that fallback continues to open WhatsApp (via openWhatsAppDirect or API URL)
        with the executive summary text.
        """
        self.assertIn(
            "openWhatsAppDirect",
            self.html_content,
            "frontend/index.html must retain openWhatsAppDirect to launch WhatsApp Web with summary text.",
        )

    def test_desktop_fallback_displays_guidance_notification_toast(self):
        """
        Verify that desktop/fallback path presents an on-screen guidance notification/toast
        instructing user that the PDF document was downloaded and can be attached to WhatsApp.
        Per Architect Spec: 'تم تنزيل ملف الـ PDF لجهازك بنجاح، ويمكنك إرفاقه مباشرة في محادثة واتساب 📄📎'.
        """
        self.assertTrue(
            bool(self.handler_code),
            "sendWhatsAppReport function definition not found in frontend/index.html",
        )
        has_guidance = (
            "تم تنزيل ملف الـ PDF" in self.handler_code
            or "ويمكنك إرفاقه مباشرة في محادثة واتساب" in self.handler_code
            or "إرفاق" in self.handler_code
        )
        self.assertTrue(
            has_guidance,
            "sendWhatsAppReport fallback path must display guidance notification informing user to attach the downloaded PDF file.",
        )


class TestOfflineBuilderPdfShareContract(unittest.TestCase):
    """Verifies that the standalone offline builder (scripts/build_offline.py) includes PDF file share."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.builder_path = cls.project_root / "scripts" / "build_offline.py"
        cls.offline_bundle_path = cls.project_root / "offline" / "PRJ-29-offline.html"
        assert cls.builder_path.exists(), f"scripts/build_offline.py not found at {cls.builder_path}"
        cls.builder_code = cls.builder_path.read_text(encoding="utf-8")
        cls.offline_bundle_code = (
            cls.offline_bundle_path.read_text(encoding="utf-8")
            if cls.offline_bundle_path.exists()
            else ""
        )

    def test_offline_bundle_contains_pdf_document_share_pipeline(self):
        """
        Verify that offline bundle or builder preserves getReportPdfBlob and native file sharing.
        """
        self.assertTrue(
            bool(self.offline_bundle_code),
            "offline/PRJ-29-offline.html must exist.",
        )
        self.assertIn(
            "getReportPdfBlob",
            self.offline_bundle_code,
            "offline/PRJ-29-offline.html must include getReportPdfBlob function.",
        )
        self.assertIn(
            "canShare",
            self.offline_bundle_code,
            "offline/PRJ-29-offline.html must include Web Share Level 2 canShare logic.",
        )


class TestBackendPdfEndpointIntegration(unittest.TestCase):
    """Integration test verifying the backend /api/assessments/export-pdf endpoint produces valid PDF."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_backend_export_pdf_endpoint_returns_valid_pdf_stream(self):
        """
        Verify that POST /api/assessments/export-pdf returns HTTP 200,
        Content-Type: application/pdf, and a binary stream starting with %PDF-.
        """
        payload = {
            "zone_code": "ROOF-CHILLER-01",
            "site_name": "مصنع أكتوبر الرئيسي",
            "inspector_name": "م. أحمد مصطفى",
            "contractor_name": "AEC Cooling",
            "client_company_name": "الشركة المضيفة",
            "client_rep_name": "أ. محمد عبد الله",
            "task_description": "فحص وصيانة منظومة التبريد",
            "permit_duration_hours": 8,
            "selected_modules": ["step_3_chiller_welding"],
            "selected_worker_ids": ["w-emp-405"],
            "answers": [
                {
                    "question_id": "s3_q1",
                    "module_name": "فحص مبدئي",
                    "category": "سلامة عامة",
                    "question_text": "هل تم عزل مصادر الطاقة وتطبيق إجراءات LOTO؟",
                    "status": "safe",
                }
            ],
            "contractor_signature": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
            "client_signature": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
        }

        response = self.client.post("/api/assessments/export-pdf", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/pdf", response.headers.get("content-type", ""))
        self.assertTrue(
            response.content.startswith(b"%PDF-"),
            "Exported PDF file must start with '%PDF-' magic header bytes.",
        )


if __name__ == "__main__":
    unittest.main()
