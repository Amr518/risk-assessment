"""
TDD Test Suite (Stage 2 - Red Stage): Full-Fidelity Dedicated PDF Document Generator & Vendor Bundle
Architectural Reference: DECISIONS.md (Decision D-006) & STAGE2_ARCHITECT_FIX_BLANK_PDF_2026-11-28.md

Covers:
1. Vendor Bundle Contracts:
   - Existence and file size (>500KB) of frontend/vendor/html2pdf.bundle.min.js.
   - frontend/index.html references the local vendor bundle (vendor/html2pdf.bundle.min.js).
   - scripts/build_offline.py reads and embeds the vendor bundle into standalone offline files.

2. Document Builder Contracts (buildPrintableDocumentElement):
   - Declaration of buildPrintableDocumentElement(evalData, payload).
   - Dedicated off-screen A4 container styling: width 794px, background #ffffff, RTL direction, Cairo font.
   - AEC Cooling & HSE management branding and master title.
   - Comprehensive metadata table: site, zone, contractor, client & rep, inspector, date, task.
   - Score & risk matrix table/box: compliance score, total risk, acceptable risk, max single risk, status.
   - SIMOPS alerts and associated PTW permits tables.
   - Immediate corrective actions table with priorities and assignees.
   - Full checklist inspection log: iterates and renders all 49+ items from all_inspected_items with question text, status badges, S×L scores, and actions.
   - Dual signature authorization table: contractor & client real Base64 PNG images (<img> elements).
   - SHA-256 tamper-proof audit hash and live verification reference.

3. Arabic Text Preservation Contracts:
   - Zero Arabic stripping: absolute ban on regex .replace(/[^\\x20-\\x7E]/g, ' ').
   - Arabic text preservation in client-side generation and canvas fallbacks.
   - Multi-page canvas slicing for A4 pages (210x297mm ratio) and minimum blob size validation (> 20,000 bytes).

4. Dual-Pipeline & Routing Contracts:
   - getReportPdfBlob routes to client-side engine in offline mode (window.__PRJ29_OFFLINE__) and on GitHub Pages (github.io).
   - Signatures are synchronized into payload prior to PDF generation.
   - Standalone offline builder incorporates full-fidelity document generation logic.
"""

import re
import unittest
from pathlib import Path


class TestVendorBundleContracts(unittest.TestCase):
    """Verifies that the self-contained vendor bundle exists locally and is integrated into online and offline builds."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.vendor_bundle_path = cls.project_root / "frontend" / "vendor" / "html2pdf.bundle.min.js"
        cls.frontend_html_path = cls.project_root / "frontend" / "index.html"
        cls.build_offline_path = cls.project_root / "scripts" / "build_offline.py"
        cls.offline_html_path = cls.project_root / "offline" / "PRJ-29-offline.html"

        assert cls.frontend_html_path.exists(), f"frontend/index.html not found at {cls.frontend_html_path}"
        assert cls.build_offline_path.exists(), f"scripts/build_offline.py not found at {cls.build_offline_path}"

        cls.frontend_html = cls.frontend_html_path.read_text(encoding="utf-8")
        cls.build_offline_py = cls.build_offline_path.read_text(encoding="utf-8")
        cls.offline_html = (
            cls.offline_html_path.read_text(encoding="utf-8")
            if cls.offline_html_path.exists()
            else ""
        )

    def test_vendor_bundle_file_exists_and_meets_size_threshold(self):
        """
        Verify that frontend/vendor/html2pdf.bundle.min.js exists locally and is > 500KB.
        Ensures the client engine does not rely on third-party CDNs (cdnjs) in production or field tablets.
        """
        self.assertTrue(
            self.vendor_bundle_path.exists(),
            f"Vendor bundle file missing: {self.vendor_bundle_path}. "
            "Must be placed at frontend/vendor/html2pdf.bundle.min.js for offline self-containment.",
        )
        self.assertTrue(
            self.vendor_bundle_path.is_file(),
            f"Expected {self.vendor_bundle_path} to be a file.",
        )
        file_size = self.vendor_bundle_path.stat().st_size
        min_size = 500 * 1024  # 500 KB threshold (typical html2pdf bundle ~540KB)
        self.assertGreaterEqual(
            file_size,
            min_size,
            f"Vendor bundle file size {file_size} bytes is less than expected minimum {min_size} bytes (>500KB).",
        )

    def test_frontend_html_references_local_vendor_bundle(self):
        """
        Verify that frontend/index.html references the local vendor script:
        <script src="vendor/html2pdf.bundle.min.js"></script>
        and does NOT rely solely on external cloudflare CDN.
        """
        has_local_vendor_script = bool(
            re.search(
                r'<script\s+[^>]*src=["\']vendor/html2pdf\.bundle\.min\.js["\'][^>]*>\s*</script>',
                self.frontend_html,
            )
        )
        self.assertTrue(
            has_local_vendor_script,
            "frontend/index.html must include '<script src=\"vendor/html2pdf.bundle.min.js\"></script>' "
            "to ensure zero-dependency local library loading without CDN failures.",
        )

    def test_build_offline_script_embeds_vendor_bundle(self):
        """
        Verify that scripts/build_offline.py reads and inlines the vendor bundle
        into the offline standalone HTML file (PRJ-29-offline.html).
        """
        references_vendor_bundle = (
            "html2pdf.bundle.min.js" in self.build_offline_py
            or "vendor/html2pdf" in self.build_offline_py
        )
        self.assertTrue(
            references_vendor_bundle,
            "scripts/build_offline.py must read frontend/vendor/html2pdf.bundle.min.js "
            "and embed it inline into the offline standalone build.",
        )

        # If offline HTML exists, verify it contains the bundle marker or content
        if self.offline_html:
            self.assertTrue(
                "html2pdf" in self.offline_html and "html2canvas" in self.offline_html,
                "offline/PRJ-29-offline.html must contain inlined html2pdf & html2canvas bundle.",
            )


class TestDocumentBuilderContracts(unittest.TestCase):
    """Verifies the dedicated off-screen A4 document generation engine and all required sections."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_html_path = cls.project_root / "frontend" / "index.html"
        cls.html_content = cls.frontend_html_path.read_text(encoding="utf-8")

        # Extract buildPrintableDocumentElement function body
        match = re.search(
            r"(?:async\s+)?function\s+buildPrintableDocumentElement\s*\([^)]*\)\s*\{([\s\S]*?)\n\s*\}\n\s*(?:async\s+)?function",
            cls.html_content,
        )
        cls.builder_code = match.group(1) if match else ""

    def test_build_printable_document_element_function_declared(self):
        """
        Verify that frontend/index.html declares buildPrintableDocumentElement(evalData, payload).
        """
        has_builder_func = bool(
            re.search(
                r"(?:function|const|let|var)\s+buildPrintableDocumentElement\s*=?\s*(?:async\s*)?\([^)]*\)",
                self.html_content,
            )
        )
        self.assertTrue(
            has_builder_func,
            "frontend/index.html must declare 'buildPrintableDocumentElement(evalData, payload)' "
            "to construct the dedicated off-screen A4 printable document tree.",
        )

    def test_printable_document_dimensions_styling_and_font(self):
        """
        Verify that buildPrintableDocumentElement creates a container with:
        - Width: 794px (A4 at 96 DPI)
        - Background: solid white #ffffff
        - Direction: RTL (direction: rtl)
        - Font-family: 'Cairo'
        - Off-screen isolation (left: -9999px or position: absolute)
        """
        self.assertTrue(
            bool(self.builder_code),
            "buildPrintableDocumentElement function not implemented or empty.",
        )

        has_width = "794px" in self.builder_code or "794" in self.builder_code
        has_white_bg = (
            "#ffffff" in self.builder_code.lower()
            or "#fff" in self.builder_code.lower()
            or "white" in self.builder_code.lower()
        )
        has_rtl = "rtl" in self.builder_code.lower()
        has_cairo_font = "cairo" in self.builder_code.lower()
        has_offscreen = (
            "-9999px" in self.builder_code
            or "position: absolute" in self.builder_code
            or "position:absolute" in self.builder_code
            or "offscreen" in self.builder_code.lower()
        )

        self.assertTrue(
            has_width,
            "Document container must have fixed standard A4 width '794px' (96 DPI).",
        )
        self.assertTrue(
            has_white_bg,
            "Document container must have solid white background '#ffffff'.",
        )
        self.assertTrue(
            has_rtl,
            "Document container must specify RTL direction ('direction: rtl').",
        )
        self.assertTrue(
            has_cairo_font,
            "Document container must use 'Cairo' font for Arabic typography.",
        )
        self.assertTrue(
            has_offscreen,
            "Document container must be isolated off-screen (e.g. left: -9999px; position: absolute) during rendering.",
        )

    def test_printable_document_corporate_branding_and_title(self):
        """
        Verify that buildPrintableDocumentElement includes official AEC Cooling corporate branding
        and the master report title:
        - AEC Cooling / Industrial Cooling & HSE Management
        - تقرير تقييم المخاطر الميداني وتصاريح العمل / RA & PTW Master Report
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        has_branding = (
            "AEC Cooling" in self.builder_code
            and ("HSE" in self.builder_code or "السلامة" in self.builder_code or "Cooling" in self.builder_code)
        )
        has_title = (
            "تقرير تقييم المخاطر" in self.builder_code
            or "RA & PTW" in self.builder_code
            or "Risk Assessment" in self.builder_code
        )

        self.assertTrue(
            has_branding,
            "Printable document must contain official 'AEC Cooling' & 'HSE Management' branding header.",
        )
        self.assertTrue(
            has_title,
            "Printable document must contain the master report title (تقرير تقييم المخاطر وتصاريح العمل).",
        )

    def test_printable_document_metadata_table_fields(self):
        """
        Verify that buildPrintableDocumentElement renders a comprehensive metadata table containing:
        - Site Name (site_name)
        - Zone (zone_name / zone_code)
        - Contractor Name (contractor_name)
        - Client & Client Representative (client_name, client_representative)
        - Inspector Name (inspector_name)
        - Date & Time
        - Task Description (task_description)
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        required_fields = [
            "site_name",
            "contractor_name",
            "inspector_name",
            "client_name",
            "client_representative",
            "task_description",
        ]
        missing = [f for f in required_fields if f not in self.builder_code]
        self.assertEqual(
            missing,
            [],
            f"buildPrintableDocumentElement missing metadata table fields: {missing}",
        )

    def test_printable_document_score_and_risk_matrix(self):
        """
        Verify that buildPrintableDocumentElement renders the score & risk matrix container:
        - Compliance score (compliance_score)
        - Total actual risk score (total_risk_score)
        - Acceptable risk score (acceptable_risk_score)
        - Maximum single risk score (max_single_risk_score)
        - Assessment decision / status (مستوفٍ / مشروط / مرفوض)
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        score_indicators = [
            "compliance_score",
            "total_risk_score",
            "acceptable_risk_score",
            "max_single_risk_score",
        ]
        missing = [ind for ind in score_indicators if ind not in self.builder_code]
        self.assertEqual(
            missing,
            [],
            f"buildPrintableDocumentElement missing score/risk metrics: {missing}",
        )

    def test_printable_document_simops_and_ptw_permits_sections(self):
        """
        Verify that buildPrintableDocumentElement renders SIMOPS alerts and PTW permits tables:
        - SIMOPS conflicts & mitigation (simops_alerts / simops)
        - Associated permits table (required_permits / permits_checklist)
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        has_simops = "simops" in self.builder_code.lower()
        has_permits = "permit" in self.builder_code.lower() or "تصاريح" in self.builder_code

        self.assertTrue(
            has_simops,
            "buildPrintableDocumentElement must render the SIMOPS alerts and mitigations section.",
        )
        self.assertTrue(
            has_permits,
            "buildPrintableDocumentElement must render the associated PTW permits table.",
        )

    def test_printable_document_immediate_corrective_actions_table(self):
        """
        Verify that buildPrintableDocumentElement renders the immediate corrective actions table:
        - Action items / corrective actions (action_items / immediate_actions / preventive_action)
        - Prioritization (critical / high / medium)
        - Assignee / responsible person
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        has_actions_table = (
            "action_items" in self.builder_code
            or "immediate_actions" in self.builder_code
            or "الإجراءات التصحيحية" in self.builder_code
        )
        self.assertTrue(
            has_actions_table,
            "buildPrintableDocumentElement must render the immediate corrective actions table.",
        )

    def test_printable_document_all_inspected_items_table_completeness(self):
        """
        Verify that buildPrintableDocumentElement iterates through and renders EVERY item
        from all_inspected_items (49+ checklist questions):
        - Iteration over all_inspected_items array
        - Displays item index / number
        - Displays question text in Arabic
        - Displays evaluation status badges (مستوفٍ / خطر مرصود / لا ينطبق)
        - Displays risk severity and likelihood (S x L = Risk)
        - Displays item corrective action if hazard identified
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        has_all_inspected = "all_inspected_items" in self.builder_code
        self.assertTrue(
            has_all_inspected,
            "buildPrintableDocumentElement MUST iterate through 'all_inspected_items' "
            "to ensure all 49+ checklist items appear in the generated PDF.",
        )

        has_status_badge = (
            "مستوفٍ" in self.builder_code
            or "خطر مرصود" in self.builder_code
            or "status" in self.builder_code
        )
        self.assertTrue(
            has_status_badge,
            "Checklist items table must render status badges for each inspected checkpoint.",
        )

    def test_printable_document_dual_signatures_authorization_table(self):
        """
        Verify that buildPrintableDocumentElement contains dual signature authorization table:
        - Contractor signature and Client representative signature
        - Renders real <img> elements with src set to Base64 PNG data URLs
        - No empty dotted lines or missing images
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        has_contractor_sig = (
            "contractor_signature" in self.builder_code
            or "contractorSig" in self.builder_code
        )
        has_client_sig = (
            "client_signature" in self.builder_code
            or "clientSig" in self.builder_code
        )
        has_img_tag = (
            "<img" in self.builder_code
            or "createElement('img')" in self.builder_code
            or 'createElement("img")' in self.builder_code
        )

        self.assertTrue(
            has_contractor_sig and has_client_sig,
            "buildPrintableDocumentElement must handle both contractor and client signatures.",
        )
        self.assertTrue(
            has_img_tag,
            "Dual signature table must render actual <img> elements containing the Base64 signatures.",
        )

    def test_signature_data_url_safety_validation(self):
        """
        Verify that buildPrintableDocumentElement validates signature data URLs
        with a strict regex to only accept safe Base64 image formats (png/jpeg/webp).
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")
        has_safe_sig_validation = (
            "isSafeSignatureDataUrl" in self.builder_code
            or "data:image/" in self.builder_code
        )
        self.assertTrue(
            has_safe_sig_validation,
            "buildPrintableDocumentElement must validate signature data URLs against safe image MIME types.",
        )
        has_base64_mime_regex = (
            "png|jpeg|webp" in self.builder_code
            or "image/(png|jpeg|webp)" in self.builder_code
        )
        self.assertTrue(
            has_base64_mime_regex,
            "buildPrintableDocumentElement must restrict signatures to png/jpeg/webp Base64 data URLs.",
        )

    def test_printable_document_tamper_proof_audit_hash(self):
        """
        Verify that buildPrintableDocumentElement includes SHA-256 tamper-proof audit hash
        and verification URL / reference.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not implemented.")

        has_audit_hash = (
            "audit_hash" in self.builder_code
            or "SHA-256" in self.builder_code
            or "sha256" in self.builder_code
            or "بصمة التدقيق" in self.builder_code
        )
        self.assertTrue(
            has_audit_hash,
            "buildPrintableDocumentElement must display the SHA-256 audit hash for tamper-proof verification.",
        )


class TestArabicTextPreservationContracts(unittest.TestCase):
    """Verifies that Arabic text is NEVER stripped and client-side PDF slicing is robust."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_html_path = cls.project_root / "frontend" / "index.html"
        cls.html_content = cls.frontend_html_path.read_text(encoding="utf-8")

        # Extract generateClientSidePdfBlob function body
        match = re.search(
            r"(?:async\s+)?function\s+generateClientSidePdfBlob\s*\([^)]*\)\s*\{([\s\S]*?)\n\s*\}\n\s*(?:async\s+)?function\s+getReportPdfBlob",
            cls.html_content,
        )
        cls.generator_code = match.group(1) if match else ""

    def test_zero_destructive_regex_stripping_of_arabic_characters(self):
        """
        CRITICAL BUG RCA TEST:
        Verify that frontend/index.html DOES NOT contain .replace(/[^\x20-\x7E]/g, ' ')
        or any regex that strips non-ASCII/Arabic characters into blank spaces.
        This was the root cause of blank white PDFs!
        """
        destructive_regex_pattern = r"\.replace\(\s*\/\[\^\s*\\x20\s*-\s*\\x7E\s*\]\/g\s*,\s*['\"]\s*['\"]\s*\)"
        has_destructive_regex = bool(re.search(destructive_regex_pattern, self.html_content))
        self.assertFalse(
            has_destructive_regex,
            "Root Cause Detected: frontend/index.html contains .replace(/[^\\x20-\\x7E]/g, ' ') "
            "which strips all Arabic text into empty spaces, generating blank white PDFs! This must be eliminated.",
        )

    def test_client_side_pdf_renderer_uses_dedicated_document_builder(self):
        """
        Verify that generateClientSidePdfBlob uses buildPrintableDocumentElement(evalData, payload)
        rather than directly capturing #screen-result (which suffered from scrollbars and clipping).
        """
        self.assertTrue(
            bool(self.generator_code),
            "generateClientSidePdfBlob not found or empty in frontend/index.html.",
        )
        uses_builder = "buildPrintableDocumentElement" in self.generator_code
        self.assertTrue(
            uses_builder,
            "generateClientSidePdfBlob must call 'buildPrintableDocumentElement(evalData, payload)' "
            "to render the dedicated, unclipped A4 document instead of capturing the scrollable #screen-result.",
        )

    def test_client_side_pdf_renderer_configures_high_fidelity_canvas_and_multi_page_slicing(self):
        """
        Verify that client-side rendering uses:
        - html2canvas with scale: 2 (high DPI clarity) and scrollX: 0, scrollY: 0
        - Multi-page A4 canvas slicing via jsPDF (210 x 297 mm aspect ratio)
        - Enforces minimum PDF blob size threshold > 20,000 bytes (size > 20000)
        """
        self.assertTrue(
            bool(self.generator_code),
            "generateClientSidePdfBlob not found or empty in frontend/index.html.",
        )

        has_scale_2 = "scale: 2" in self.generator_code or "scale:2" in self.generator_code
        has_min_size = (
            "20000" in self.generator_code
            or "20480" in self.generator_code
            or "size > 20" in self.generator_code
        )

        self.assertTrue(
            has_scale_2,
            "html2canvas must be configured with 'scale: 2' for crisp high-resolution typography.",
        )
        self.assertTrue(
            has_min_size,
            "generateClientSidePdfBlob must validate that the generated PDF blob size > 20,000 bytes "
            "to guarantee non-empty document generation.",
        )


class TestDualPipelineContracts(unittest.TestCase):
    """Verifies that getReportPdfBlob intelligently routes between backend and client-side engines."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_html_path = cls.project_root / "frontend" / "index.html"
        cls.html_content = cls.frontend_html_path.read_text(encoding="utf-8")

        # Extract getReportPdfBlob function body
        match = re.search(
            r"(?:async\s+)?function\s+getReportPdfBlob\s*\([^)]*\)\s*\{([\s\S]*?)\n\s*\}\n\s*(?:async\s+)?function",
            cls.html_content,
        )
        cls.pipeline_code = match.group(1) if match else ""

    def test_get_report_pdf_blob_routes_to_client_engine_on_github_pages(self):
        """
        Verify that getReportPdfBlob detects static GitHub Pages hosting (e.g. hostname includes 'github.io')
        and routes directly to generateClientSidePdfBlob without failing on backend API calls.
        """
        self.assertTrue(
            bool(self.pipeline_code),
            "getReportPdfBlob not found or empty in frontend/index.html.",
        )
        has_github_io_check = (
            "github.io" in self.pipeline_code
            or "location.hostname" in self.pipeline_code
        )
        self.assertTrue(
            has_github_io_check,
            "getReportPdfBlob must check for GitHub Pages static hosting ('github.io') "
            "and route directly to generateClientSidePdfBlob without attempting backend calls.",
        )

    def test_get_report_pdf_blob_syncs_signatures_into_payload(self):
        """
        Verify that getReportPdfBlob synchronizes live signatures into payload
        (payload.contractor_signature and payload.client_signature) prior to generating the PDF.
        """
        self.assertTrue(
            bool(self.pipeline_code),
            "getReportPdfBlob not found or empty in frontend/index.html.",
        )
        has_sig_sync = (
            "contractor_signature" in self.pipeline_code
            and "client_signature" in self.pipeline_code
        )
        self.assertTrue(
            has_sig_sync,
            "getReportPdfBlob must synchronize contractor and client signatures into the payload "
            "before passing to PDF generators.",
        )


if __name__ == "__main__":
    unittest.main()
