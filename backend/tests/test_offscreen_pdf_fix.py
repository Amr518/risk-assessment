"""
TDD Test Suite (Stage 2 - Red Stage): Zero-Coordinate Off-Screen Stacking Architecture & Canvas Viewport Alignment
Architectural Reference: DECISIONS.md (Decision D-007) & STAGE2_ARCHITECT_FIX_OFFSCREEN_PDF_2026-11-28.md

Covers:
1. Prohibition of Negative Coordinate Offscreen Offsets:
   - Absolute prohibition of 'left: -9999px' or negative offsets in buildPrintableDocumentElement.
   - Enforcing docElem.style.cssText to use:
     * position: fixed;
     * left: 0;
     * top: 0;
     * z-index: -9999;
     * pointer-events: none;
     * opacity: 1;
     * visibility: visible;
   - Ensuring offline standalone scripts and generated offline bundles also enforce this standard.

2. Explicit Canvas Coordinate Alignment:
   - Ensuring opt.html2canvas in generateClientSidePdfBlob passes explicit x: 0, y: 0 alongside scrollX: 0, scrollY: 0 and windowWidth: 794.
   - Ensuring direct html2canvas call passes explicit x: 0, y: 0 alongside scrollX: 0, scrollY: 0 and windowWidth: 794.

3. Fallback Engine Integrity:
   - Absolute prohibition of wrapping raw JPEG image blobs into 'application/pdf' MIME type (new Blob([b], { type: 'application/pdf' })).
   - Enforcing jsPDF usage (new jsPdfClass('p', 'mm', 'a4')) or raising an explicit rejection/error when PDF engine is unavailable.

4. Microtask & Layout Stabilization:
   - Ensuring generateClientSidePdfBlob awaits layout and font stabilization (e.g. setTimeout delay >= 50ms) after DOM mount and before rasterization.
"""

import re
import unittest
from pathlib import Path


class TestOffscreenPdfFixBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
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

        cls.builder_code = cls._extract_function(cls.frontend_html, "buildPrintableDocumentElement")
        cls.generator_code = cls._extract_function(cls.frontend_html, "generateClientSidePdfBlob")
        cls.direct_canvas_code = cls._extract_function(cls.frontend_html, "renderDirectCanvasArabicPdf")

    @classmethod
    def _extract_function(cls, source: str, func_name: str) -> str:
        """Extracts function block body by matching brackets."""
        patterns = [
            rf"function\s+{func_name}\s*\([^)]*\)\s*\{{",
            rf"async\s+function\s+{func_name}\s*\([^)]*\)\s*\{{",
        ]
        start_idx = -1
        for pat in patterns:
            m = re.search(pat, source)
            if m:
                start_idx = m.end() - 1
                break

        if start_idx == -1:
            return ""

        brace_count = 0
        end_idx = -1
        for i in range(start_idx, len(source)):
            if source[i] == "{":
                brace_count += 1
            elif source[i] == "}":
                brace_count -= 1
                if brace_count == 0:
                    end_idx = i + 1
                    break

        if end_idx != -1:
            return source[start_idx:end_idx]
        return ""


class TestNegativeCoordinateOffsetProhibition(TestOffscreenPdfFixBase):
    """
    Verifies that the old off-screen hiding trick (left: -9999px) is strictly prohibited,
    and the Zero-Coordinate Off-Screen Stacking Architecture is enforced.
    """

    def test_prohibition_of_negative_left_offsets_in_builder(self):
        """
        buildPrintableDocumentElement must NOT contain 'left: -9999px' or any negative left/top offset.
        Negative offsets cause html2canvas to compute rect.left = -9999px, pushing content out of canvas bounds.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found in frontend/index.html")

        has_negative_left = bool(re.search(r"left\s*:\s*-\s*[0-9]+px", self.builder_code))
        self.assertFalse(
            has_negative_left,
            "CRITICAL: buildPrintableDocumentElement contains negative left offset (e.g. left: -9999px). "
            "This causes html2canvas to render text and tables 9999px outside the raster canvas, producing blank white PDFs! "
            "Negative coordinates must be replaced by Zero-Coordinate Off-Screen Stacking (left: 0; top: 0; z-index: -9999;).",
        )

        has_negative_top = bool(re.search(r"top\s*:\s*-\s*[0-9]+px", self.builder_code))
        self.assertFalse(
            has_negative_top,
            "CRITICAL: buildPrintableDocumentElement contains negative top offset. Must be top: 0.",
        )

    def test_doc_elem_style_uses_zero_coordinate_fixed_stacking(self):
        """
        docElem.style.cssText must enforce:
        - position: fixed
        - left: 0
        - top: 0
        - z-index: -9999
        - pointer-events: none
        - opacity: 1
        - visibility: visible
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found in frontend/index.html")

        # Extract cssText assigned to docElem
        css_match = re.search(r"docElem\.style\.cssText\s*=\s*['\"]([^'\"]+)['\"]", self.builder_code)
        self.assertTrue(
            bool(css_match),
            "docElem.style.cssText assignment not found in buildPrintableDocumentElement.",
        )
        css_text = css_match.group(1).lower()

        self.assertIn(
            "position: fixed",
            css_text,
            "docElem must use 'position: fixed;' to guarantee viewport coordinates rect.left = 0 and rect.top = 0.",
        )
        self.assertTrue(
            bool(re.search(r"left\s*:\s*0(;|\s|$|px)", css_text)),
            "docElem must use 'left: 0;' (origin alignment).",
        )
        self.assertTrue(
            bool(re.search(r"top\s*:\s*0(;|\s|$|px)", css_text)),
            "docElem must use 'top: 0;' (origin alignment).",
        )
        self.assertIn(
            "z-index: -9999",
            css_text,
            "docElem must use 'z-index: -9999;' to stack beneath all UI components and prevent flicker.",
        )
        self.assertIn(
            "pointer-events: none",
            css_text,
            "docElem must use 'pointer-events: none;' to avoid intercepting user interactions.",
        )
        self.assertIn(
            "opacity: 1",
            css_text,
            "docElem must have 'opacity: 1;' because html2canvas renders elements with opacity: 0 as transparent.",
        )
        self.assertIn(
            "visibility: visible",
            css_text,
            "docElem must have 'visibility: visible;' because html2canvas ignores hidden elements.",
        )

    def test_offline_bundle_and_script_prohibits_negative_left_offsets(self):
        """
        Ensures that neither scripts/build_offline.py nor offline/PRJ-29-offline.html contain 'left: -9999px'.
        """
        has_negative_left_offline_script = bool(
            re.search(r"left\s*:\s*-\s*9999px", self.build_offline_py)
        )
        self.assertFalse(
            has_negative_left_offline_script,
            "scripts/build_offline.py contains 'left: -9999px'. Offline generator must not use negative offsets.",
        )

        if self.offline_html:
            has_negative_left_offline_html = bool(
                re.search(r"left\s*:\s*-\s*9999px", self.offline_html)
            )
            self.assertFalse(
                has_negative_left_offline_html,
                "offline/PRJ-29-offline.html contains 'left: -9999px'. Offline bundle must be updated.",
            )


class TestCanvasCoordinateAlignment(TestOffscreenPdfFixBase):
    """
    Verifies explicit canvas coordinate origin alignment (x: 0, y: 0)
    for both html2pdf options and direct html2canvas invocation in generateClientSidePdfBlob.
    """

    def test_html2pdf_options_include_explicit_origin_coordinates(self):
        """
        In generateClientSidePdfBlob, opt.html2canvas must explicitly define x: 0 and y: 0.
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")

        # Check html2canvas options inside opt definition
        h2c_opt_match = re.search(r"html2canvas\s*:\s*\{([^}]+)\}", self.generator_code)
        self.assertTrue(
            bool(h2c_opt_match),
            "opt.html2canvas configuration object not found in generateClientSidePdfBlob.",
        )
        h2c_opt_body = h2c_opt_match.group(1)

        has_x_zero = bool(re.search(r"\bx\s*:\s*0\b", h2c_opt_body))
        has_y_zero = bool(re.search(r"\by\s*:\s*0\b", h2c_opt_body))
        has_scroll_x = bool(re.search(r"\bscrollX\s*:\s*0\b", h2c_opt_body))
        has_scroll_y = bool(re.search(r"\bscrollY\s*:\s*0\b", h2c_opt_body))
        has_window_width = bool(re.search(r"\bwindowWidth\s*:\s*794\b", h2c_opt_body))

        self.assertTrue(
            has_x_zero,
            "opt.html2canvas must explicitly specify 'x: 0' to anchor canvas rasterization at horizontal origin.",
        )
        self.assertTrue(
            has_y_zero,
            "opt.html2canvas must explicitly specify 'y: 0' to anchor canvas rasterization at vertical origin.",
        )
        self.assertTrue(has_scroll_x, "opt.html2canvas must specify 'scrollX: 0'.")
        self.assertTrue(has_scroll_y, "opt.html2canvas must specify 'scrollY: 0'.")
        self.assertTrue(has_window_width, "opt.html2canvas must specify 'windowWidth: 794'.")

    def test_direct_html2canvas_call_includes_explicit_origin_coordinates(self):
        """
        In generateClientSidePdfBlob (Method 2 manual slicing), html2canvas(docElem, { ... })
        must explicitly define x: 0 and y: 0 alongside scrollX: 0, scrollY: 0, and windowWidth: 794.
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")

        # Find direct html2canvas invocation
        direct_call_match = re.search(r"html2canvas\s*\(\s*docElem\s*,\s*\{([^}]+)\}\s*\)", self.generator_code)
        self.assertTrue(
            bool(direct_call_match),
            "Direct html2canvas(docElem, { ... }) call not found in generateClientSidePdfBlob.",
        )
        call_options = direct_call_match.group(1)

        has_x_zero = bool(re.search(r"\bx\s*:\s*0\b", call_options))
        has_y_zero = bool(re.search(r"\by\s*:\s*0\b", call_options))
        has_scroll_x = bool(re.search(r"\bscrollX\s*:\s*0\b", call_options))
        has_scroll_y = bool(re.search(r"\bscrollY\s*:\s*0\b", call_options))
        has_window_width = bool(re.search(r"\bwindowWidth\s*:\s*794\b", call_options))

        self.assertTrue(
            has_x_zero,
            "Direct html2canvas call must explicitly specify 'x: 0' to prevent coordinate misalignment.",
        )
        self.assertTrue(
            has_y_zero,
            "Direct html2canvas call must explicitly specify 'y: 0' to prevent coordinate misalignment.",
        )
        self.assertTrue(has_scroll_x, "Direct html2canvas call must specify 'scrollX: 0'.")
        self.assertTrue(has_scroll_y, "Direct html2canvas call must specify 'scrollY: 0'.")
        self.assertTrue(has_window_width, "Direct html2canvas call must specify 'windowWidth: 794'.")


class TestFallbackEngineIntegrity(TestOffscreenPdfFixBase):
    """
    Verifies that the canvas fallback engine never packages raw JPEG data into an 'application/pdf' Blob,
    and adheres to genuine PDF binary generation via jsPDF or explicit failure handling.
    """

    def test_render_direct_canvas_prohibits_raw_jpeg_as_pdf_blob(self):
        """
        renderDirectCanvasArabicPdf must NOT return new Blob([b], { type: 'application/pdf' })
        where b is canvas.toBlob(..., 'image/jpeg'). That produces corrupted, unreadable PDF blobs.
        """
        self.assertTrue(bool(self.direct_canvas_code), "renderDirectCanvasArabicPdf not found.")

        # Search for pattern wrapping canvas blob into application/pdf
        has_corrupt_blob_wrap = bool(
            re.search(
                r"canvas\.toBlob\s*\(\s*\w+\s*=>\s*\{[^}]*new\s+Blob\s*\(\s*\[\s*\w+\s*\]\s*,\s*\{\s*type\s*:\s*['\"]application/pdf['\"]\s*\}\s*\)",
                self.direct_canvas_code,
            )
        )
        self.assertFalse(
            has_corrupt_blob_wrap,
            "CRITICAL INTEGRITY VIOLATION: renderDirectCanvasArabicPdf packages raw JPEG data into 'application/pdf' Blob. "
            "This produces invalid, corrupted PDF files that cannot be opened by PDF readers. "
            "Must use genuine jsPDF document packaging or reject with an explicit error.",
        )

    def test_render_direct_canvas_requires_jspdf_or_explicit_error(self):
        """
        renderDirectCanvasArabicPdf must verify jsPdfClass availability and create genuine PDF pages,
        or reject/throw an explicit Error instead of sending damaged bytes.
        """
        self.assertTrue(bool(self.direct_canvas_code), "renderDirectCanvasArabicPdf not found.")

        has_jspdf_usage = "jsPdfClass" in self.direct_canvas_code or "new jsPDF" in self.direct_canvas_code
        self.assertTrue(
            has_jspdf_usage,
            "renderDirectCanvasArabicPdf must utilize jsPDF to generate a valid PDF binary.",
        )

        # Must not have any standalone fallback returning JPEG disguised as PDF
        has_disguised_pdf = "resolve(new Blob([b], { type: 'application/pdf' }))" in self.direct_canvas_code
        self.assertFalse(
            has_disguised_pdf,
            "Found 'resolve(new Blob([b], { type: 'application/pdf' }))' in renderDirectCanvasArabicPdf. "
            "Must be removed completely.",
        )


class TestMicrotaskStabilization(TestOffscreenPdfFixBase):
    """
    Verifies that generateClientSidePdfBlob introduces layout & font stabilization delay
    between document.body.appendChild(docElem) and canvas rasterization.
    """

    def test_layout_stabilization_delay_present_before_rasterization(self):
        """
        generateClientSidePdfBlob must pause execution for a micro-delay (>= 50ms)
        after document.body.appendChild(docElem) to allow layout reflow, Cairo font loading,
        and Base64 signature rendering to settle before html2canvas execution.
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")

        # Search for appendChild followed by a delay promise before html2pdf / html2canvas
        append_pos = self.generator_code.find("document.body.appendChild(docElem)")
        self.assertGreaterEqual(
            append_pos,
            0,
            "document.body.appendChild(docElem) must be called in generateClientSidePdfBlob.",
        )

        after_append = self.generator_code[append_pos:]

        # Check for setTimeout or requestAnimationFrame delay
        has_delay = bool(
            re.search(
                r"await\s+new\s+Promise\s*\(\s*(resolve|r)\s*=>\s*setTimeout\s*\(\s*(resolve|r)\s*,\s*(5[0-9]|[6-9][0-9]|[1-9][0-9]{2,})\s*\)\s*\)",
                after_append,
            )
        )
        self.assertTrue(
            has_delay,
            "generateClientSidePdfBlob must await a layout stabilization delay (e.g. await new Promise(resolve => setTimeout(resolve, 60))) "
            "immediately after appending docElem to document.body and before triggering html2canvas/html2pdf.",
        )


if __name__ == "__main__":
    unittest.main()
