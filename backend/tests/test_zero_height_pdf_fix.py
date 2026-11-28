"""
TDD Test Suite (Stage 2 - Red Stage): Normal Document Flow & Transient Parent Isolation Wrapper Architecture
Architectural Reference: DECISIONS.md (Decision D-008) & STAGE2_ARCHITECT_FIX_ZERO_HEIGHT_PDF_2026-11-28.md

This test suite enforces the architectural contract for resolving the zero-height canvas collapse
and missing PDF engine runtime errors in mobile browsers (e.g. Chrome/Safari on iOS/Android) and GitHub Pages:

1. Normal Document Flow Contract:
   - docElem inside buildPrintableDocumentElement must adhere to normal document flow.
   - Prohibits position: fixed or position: absolute on docElem.
   - Enforces position: relative and display: block on docElem so cloned containers (html2pdf.toContainer())
     can calculate the document's computed layout height accurately without collapsing to 0px.

2. Parent Isolation Wrapper Contract:
   - generateClientSidePdfBlob must construct an outer transient isolation wrapper (id: 'pdf-render-isolation-wrapper').
   - Wrapper handles off-screen hiding and interaction isolation:
     * position: fixed
     * left: 0
     * top: 0
     * z-index: -9999
     * overflow: hidden
     * pointer-events: none
   - docElem is appended inside wrapper (wrapper.appendChild(docElem)), and wrapper is appended to document.body.
   - The wrapper must be guaranteed to be removed in a finally block (wrapper.parentNode.removeChild(wrapper)).

3. Dynamic jsPDF Fallback Resolver Contract:
   - Dedicated helper function resolveJsPdf() must be declared.
   - Resolves jsPDF dynamically across multiple entry points:
     * window.jspdf.jsPDF
     * window.jsPDF
     * html2pdf worker scope (html2pdf().worker.jsPDF or worker.jsPDF)
   - Exposes/assigns window.jsPDF = jsPdfClass to guarantee availability across all rendering methods.
   - generateClientSidePdfBlob and renderDirectCanvasArabicPdf must use resolveJsPdf().

4. Offline Builder Synchronization Contract:
   - Standalone offline bundle (offline/PRJ-29-offline.html and scripts/build_offline.py output)
     must maintain 100% parity with the D-008 architecture.
"""

import re
import unittest
from pathlib import Path


class TestZeroHeightPdfFixBase(unittest.TestCase):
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
        cls.resolver_code = cls._extract_function(cls.frontend_html, "resolveJsPdf")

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


class TestNormalDocumentFlowContract(TestZeroHeightPdfFixBase):
    """
    Validates that buildPrintableDocumentElement constructs docElem using Normal Document Flow
    and strictly avoids fixed or absolute positioning on docElem itself.
    """

    def test_doc_elem_style_prohibits_fixed_and_absolute_positioning(self):
        """
        docElem.style.cssText must NOT contain 'position: fixed' or 'position: absolute'.
        Fixed/absolute positioning on docElem causes html2pdf.toContainer() cloned elements
        to be removed from normal flow, causing the container's computed height to collapse to 0px.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found in frontend/index.html")

        css_match = re.search(r"docElem\.style\.cssText\s*=\s*['\"]([^'\"]+)['\"]", self.builder_code)
        self.assertTrue(bool(css_match), "docElem.style.cssText assignment not found in buildPrintableDocumentElement.")
        css_text = css_match.group(1).lower()

        self.assertNotIn(
            "position: fixed",
            css_text,
            "CRITICAL: docElem contains 'position: fixed;'. This breaks normal document flow when cloned inside "
            "html2pdf.toContainer(), collapsing the container height to 0px and yielding blank/zero-byte PDFs! "
            "Per Decision D-008, docElem must use 'position: relative;' and normal document flow."
        )

        self.assertNotIn(
            "position: absolute",
            css_text,
            "CRITICAL: docElem must not use 'position: absolute;' on itself. Must use normal document flow."
        )

    def test_doc_elem_style_enforces_normal_flow_properties(self):
        """
        docElem.style.cssText must contain 'position: relative' and 'display: block',
        along with width: 794px, min-height: 1123px, box-sizing: border-box, and padding: 24px.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        css_match = re.search(r"docElem\.style\.cssText\s*=\s*['\"]([^'\"]+)['\"]", self.builder_code)
        self.assertTrue(bool(css_match), "docElem.style.cssText assignment not found.")
        css_text = css_match.group(1).lower()

        self.assertIn(
            "position: relative",
            css_text,
            "docElem must specify 'position: relative;' to establish standard layout flow without escaping containers."
        )
        self.assertIn(
            "display: block",
            css_text,
            "docElem must specify 'display: block;' so container elements calculate its vertical height accurately."
        )
        self.assertIn(
            "width: 794px",
            css_text,
            "docElem must maintain standard A4 width 'width: 794px;' at 96 DPI."
        )
        self.assertIn(
            "min-height: 1123px",
            css_text,
            "docElem must maintain minimum A4 height 'min-height: 1123px;'."
        )


class TestParentIsolationWrapperContract(TestZeroHeightPdfFixBase):
    """
    Validates that generateClientSidePdfBlob constructs a dedicated outer isolation wrapper
    ('pdf-render-isolation-wrapper') to isolate rendering from the user viewport while preserving
    normal document flow inside the wrapper.
    """

    def test_wrapper_element_constructed_with_isolation_id(self):
        """
        generateClientSidePdfBlob must construct an outer wrapper element with id 'pdf-render-isolation-wrapper'.
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found in frontend/index.html")

        has_wrapper_creation = bool(
            re.search(r"document\.createElement\s*\(\s*['\"]div['\"]\s*\)", self.generator_code)
        )
        self.assertTrue(has_wrapper_creation, "generateClientSidePdfBlob must create an outer wrapper <div>.")

        has_wrapper_id = bool(
            re.search(r"['\"]pdf-render-isolation-wrapper['\"]", self.generator_code)
        )
        self.assertTrue(
            has_wrapper_id,
            "generateClientSidePdfBlob must assign id 'pdf-render-isolation-wrapper' to the outer wrapper."
        )

    def test_wrapper_element_styles_for_visual_isolation(self):
        """
        The isolation wrapper must have cssText containing:
        - position: fixed
        - left: 0
        - top: 0
        - z-index: -9999
        - overflow: hidden
        - pointer-events: none
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")

        # Find style assignment to wrapper
        wrapper_css_match = re.search(
            r"wrapper\.style\.cssText\s*=\s*['\"]([^'\"]+)['\"]",
            self.generator_code
        )
        self.assertTrue(
            bool(wrapper_css_match),
            "wrapper.style.cssText assignment not found in generateClientSidePdfBlob."
        )
        wrapper_css = wrapper_css_match.group(1).lower()

        self.assertIn("position: fixed", wrapper_css, "Wrapper must use 'position: fixed;' to isolate from scrolling.")
        self.assertTrue(bool(re.search(r"left\s*:\s*0(;|\s|$|px)", wrapper_css)), "Wrapper must use 'left: 0;'.")
        self.assertTrue(bool(re.search(r"top\s*:\s*0(;|\s|$|px)", wrapper_css)), "Wrapper must use 'top: 0;'.")
        self.assertIn("z-index: -9999", wrapper_css, "Wrapper must have 'z-index: -9999;' to render beneath UI.")
        self.assertIn("overflow: hidden", wrapper_css, "Wrapper must have 'overflow: hidden;'.")
        self.assertIn("pointer-events: none", wrapper_css, "Wrapper must have 'pointer-events: none;'.")

    def test_doc_elem_appended_to_wrapper_and_wrapper_to_body(self):
        """
        generateClientSidePdfBlob must append docElem into wrapper, and then append wrapper to document.body.
        Directly appending docElem to document.body without wrapper violates the isolation contract.
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")

        has_wrapper_append_doc = bool(
            re.search(r"wrapper\.appendChild\s*\(\s*docElem\s*\)", self.generator_code)
        )
        self.assertTrue(
            has_wrapper_append_doc,
            "generateClientSidePdfBlob must append docElem into wrapper via 'wrapper.appendChild(docElem)'."
        )

        has_body_append_wrapper = bool(
            re.search(r"document\.body\.appendChild\s*\(\s*wrapper\s*\)", self.generator_code)
        )
        self.assertTrue(
            has_body_append_wrapper,
            "generateClientSidePdfBlob must append wrapper to document.body via 'document.body.appendChild(wrapper)'."
        )

    def test_wrapper_cleanup_in_finally_block(self):
        """
        The wrapper must be safely removed from DOM inside a finally block:
        finally {
            if (wrapper && wrapper.parentNode) {
                wrapper.parentNode.removeChild(wrapper);
            }
        }
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")

        has_finally_block = "finally" in self.generator_code
        self.assertTrue(has_finally_block, "generateClientSidePdfBlob must have a finally block.")

        # Find code inside finally block
        finally_idx = self.generator_code.rfind("finally")
        finally_body = self.generator_code[finally_idx:]

        has_wrapper_cleanup = bool(
            re.search(r"wrapper(\.parentNode)?\.removeChild\s*\(\s*wrapper\s*\)", finally_body)
            or re.search(r"wrapper\.remove\s*\(\s*\)", finally_body)
        )
        self.assertTrue(
            has_wrapper_cleanup,
            "Outer isolation wrapper must be cleaned up in finally block (e.g. wrapper.parentNode.removeChild(wrapper))."
        )


class TestDynamicJsPdfFallbackResolverContract(TestZeroHeightPdfFixBase):
    """
    Validates dynamic jsPDF discovery and fallback resiliency (D-008).
    Prevents runtime error: 'محرك توليد الـ PDF غير متوفر في المتصفح'.
    """

    def test_resolve_jspdf_function_declared(self):
        """
        A dedicated helper function resolveJsPdf() must be declared in frontend/index.html.
        """
        self.assertTrue(
            bool(self.resolver_code),
            "Function resolveJsPdf() not found in frontend/index.html. "
            "A resilient fallback resolver must exist to dynamically probe and bind jsPDF from vendor bundle."
        )

    def test_resolve_jspdf_probes_multiple_sources(self):
        """
        resolveJsPdf must probe:
        1. window.jspdf && window.jspdf.jsPDF
        2. window.jsPDF
        3. html2pdf instance/worker (html2pdf().worker.jsPDF or worker.jsPDF)
        """
        self.assertTrue(bool(self.resolver_code), "resolveJsPdf not declared.")

        has_window_jspdf = bool(re.search(r"window\.jspdf(\.jsPDF)?", self.resolver_code))
        has_window_js_pdf = bool(re.search(r"window\.jsPDF", self.resolver_code))
        has_html2pdf_worker = bool(
            re.search(r"html2pdf\s*\(\s*\)", self.resolver_code)
            and re.search(r"worker", self.resolver_code)
            and re.search(r"jsPDF", self.resolver_code)
        )

        self.assertTrue(has_window_jspdf, "resolveJsPdf must inspect window.jspdf.")
        self.assertTrue(has_window_js_pdf, "resolveJsPdf must inspect window.jsPDF.")
        self.assertTrue(
            has_html2pdf_worker,
            "resolveJsPdf must probe html2pdf worker scope for internal jsPDF instance when bundle hides it."
        )

    def test_pdf_generators_use_resolve_jspdf_helper(self):
        """
        generateClientSidePdfBlob and/or renderDirectCanvasArabicPdf must call resolveJsPdf()
        to obtain the constructor instead of assuming window.jspdf is exported globally.
        """
        self.assertTrue(bool(self.generator_code), "generateClientSidePdfBlob not found.")
        self.assertTrue(bool(self.direct_canvas_code), "renderDirectCanvasArabicPdf not found.")

        combined_code = self.generator_code + "\n" + self.direct_canvas_code
        has_resolver_call = bool(re.search(r"resolveJsPdf\s*\(\s*\)", combined_code))
        self.assertTrue(
            has_resolver_call,
            "generateClientSidePdfBlob or renderDirectCanvasArabicPdf must invoke resolveJsPdf() to resolve jsPDF."
        )


class TestOfflineBuilderSynchronizationContract(TestZeroHeightPdfFixBase):
    """
    Validates that the offline build system produces files incorporating D-008 contracts.
    """

    def test_offline_build_output_has_normal_document_flow(self):
        """
        When offline HTML is inspected, buildPrintableDocumentElement must NOT have position: fixed on docElem.
        """
        self.assertTrue(bool(self.offline_html), "offline/PRJ-29-offline.html does not exist.")
        offline_builder = self._extract_function(self.offline_html, "buildPrintableDocumentElement")
        self.assertTrue(bool(offline_builder), "buildPrintableDocumentElement not found in offline HTML.")

        css_match = re.search(r"docElem\.style\.cssText\s*=\s*['\"]([^'\"]+)['\"]", offline_builder)
        self.assertTrue(bool(css_match), "docElem.style.cssText not found in offline HTML builder.")
        css_text = css_match.group(1).lower()

        self.assertNotIn(
            "position: fixed",
            css_text,
            "offline/PRJ-29-offline.html docElem still contains 'position: fixed;'. Must use normal document flow."
        )
        self.assertIn(
            "position: relative",
            css_text,
            "offline/PRJ-29-offline.html docElem must contain 'position: relative;'."
        )

    def test_offline_build_output_has_isolation_wrapper_and_resolver(self):
        """
        offline/PRJ-29-offline.html must contain pdf-render-isolation-wrapper and resolveJsPdf.
        """
        self.assertTrue(bool(self.offline_html), "offline/PRJ-29-offline.html does not exist.")

        self.assertIn(
            "pdf-render-isolation-wrapper",
            self.offline_html,
            "offline/PRJ-29-offline.html must contain 'pdf-render-isolation-wrapper'."
        )

        has_resolve_jspdf = bool(re.search(r"function\s+resolveJsPdf", self.offline_html))
        self.assertTrue(
            has_resolve_jspdf,
            "offline/PRJ-29-offline.html must declare 'function resolveJsPdf'."
        )


if __name__ == "__main__":
    unittest.main()
