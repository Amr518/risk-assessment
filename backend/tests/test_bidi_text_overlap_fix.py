"""
TDD Test Suite (Stage 2 - Red Stage): Complete Eradication of BiDi Text Superimposition & Tabular Layout Hardening
Architectural Reference: DECISIONS.md (Decision D-009) & STAGE2_ARCHITECT_FIX_BIDI_TEXT_OVERLAP_2026-11-28.md

This test suite enforces the architectural contract for eradicating text superimposition and BiDi layout collapse
in html2canvas-generated PDF reports:

1. Complete Absence of Parenthesized English Subtitles in Section Titles:
   - Prohibits Latin subtitles in parentheses within Arabic section headers:
     * (Score & Risk Matrix) or (Score &amp; Risk Matrix)
     * (SIMOPS Alerts & Mitigations) or (SIMOPS Alerts &amp; Mitigations)
     * (Associated PTW Permits)
     * (Immediate Corrective Actions)
     * (All Inspected Checkpoints)
   - Enforces pure, authoritative Arabic section titles:
     * مؤشرات تقييم المخاطر ونسبة الامتثال
     * سجل تعارض الأنشطة المتزامنة (SIMOPS)
     * تصاريح العمل المرتبطة بالمهمة الميدانية
     * الإجراءات التصحيحية الفورية المطلوبة
     * سجل التفتيش الميداني الشامل لكافة بنود واشتراطات السلامة

2. Arabic Phrasing for Scores and Ratios:
   - Prohibits fractional slash notation ('/ 25' or '/25') in risk score displays which causes digit swapping in html2canvas (e.g. '2512 /').
   - Enforces pure Arabic phrasing: 'من 25' (e.g. '12 من 25') in both score matrix and corrective actions table.

3. Flexbox Elimination in Document Header & Footer:
   - Prohibits 'display: flex' and 'justify-content: space-between' in header and audit hash footer.
   - Enforces solid two-column HTML <table> structures with explicit percentage widths.
   - Enforces vertical stacking (<div>) in dual signature tables to avoid mixing English and Arabic on the same line.

4. Permit Name Sanitization & Code Isolation Contract:
   - Enforces regex stripping of Latin parentheticals from permit names (e.g. '(General Work Permit)').
   - Enforces wrapping permit IDs/codes in <span dir="ltr"> with monospace font.

5. Offline Builder Parity Contract:
   - Ensures scripts/build_offline.py and offline/PRJ-29-offline.html do not re-introduce forbidden subtitles.
"""

import re
import unittest
from pathlib import Path


class TestBidiTextOverlapFixBase(unittest.TestCase):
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


class TestSectionTitlesPureArabicContract(TestBidiTextOverlapFixBase):
    """
    Validates the complete eradication of parenthesized English subtitles in section titles.
    BiDi mixing inside section titles causes html2canvas to superimpose English text over Arabic text.
    """

    FORBIDDEN_SUBTITLES = [
        r"\(Score\s*&\s*Risk\s*Matrix\)",
        r"\(Score\s*&amp;\s*Risk\s*Matrix\)",
        r"\(SIMOPS\s*Alerts\s*&\s*Mitigations\)",
        r"\(SIMOPS\s*Alerts\s*&amp;\s*Mitigations\)",
        r"\(Associated\s*PTW\s*Permits\)",
        r"\(Immediate\s*Corrective\s*Actions\)",
        r"\(All\s*Inspected\s*Checkpoints\)",
    ]

    REQUIRED_ARABIC_TITLES = [
        "مؤشرات تقييم المخاطر ونسبة الامتثال",
        "سجل تعارض الأنشطة المتزامنة (SIMOPS)",
        "تصاريح العمل المرتبطة بالمهمة الميدانية",
        "الإجراءات التصحيحية الفورية المطلوبة",
        "سجل التفتيش الميداني الشامل لكافة بنود واشتراطات السلامة",
    ]

    def test_forbidden_english_subtitles_absent_in_frontend(self):
        """
        frontend/index.html must not contain parenthesized English subtitles in printable document section titles.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found in frontend/index.html")

        violations = []
        for pattern in self.FORBIDDEN_SUBTITLES:
            matches = re.findall(pattern, self.builder_code, re.IGNORECASE)
            if matches:
                violations.append(f"Found forbidden subtitle '{matches[0]}' matching pattern '{pattern}'")

        self.assertEqual(
            violations,
            [],
            "CRITICAL: Forbidden English subtitles detected in buildPrintableDocumentElement. "
            "These cause html2canvas to superimpose Latin text over Arabic section titles! "
            f"Violations:\n" + "\n".join(violations)
        )

    def test_forbidden_english_subtitles_absent_in_offline_builder_code(self):
        """
        scripts/build_offline.py must not hardcode any of the forbidden English subtitles.
        """
        violations = []
        for pattern in self.FORBIDDEN_SUBTITLES:
            matches = re.findall(pattern, self.build_offline_py, re.IGNORECASE)
            if matches:
                violations.append(f"Found forbidden subtitle in scripts/build_offline.py: '{matches[0]}'")

        self.assertEqual(
            violations,
            [],
            "CRITICAL: Forbidden English subtitles found in scripts/build_offline.py: " + ", ".join(violations)
        )

    def test_pure_arabic_section_titles_present_in_builder(self):
        """
        buildPrintableDocumentElement must contain all 5 standardized pure Arabic section titles.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found in frontend/index.html")

        missing_titles = []
        for title in self.REQUIRED_ARABIC_TITLES:
            if title not in self.builder_code:
                missing_titles.append(title)

        self.assertEqual(
            missing_titles,
            [],
            f"buildPrintableDocumentElement is missing pure Arabic section titles:\n"
            + "\n".join(f"- {t}" for t in missing_titles)
        )


class TestArabicPhrasingForScoresAndRatiosContract(TestBidiTextOverlapFixBase):
    """
    Validates that risk score numbers use Arabic phrasing ('من 25') rather than slashes ('/ 25' or '/25').
    Slash characters trigger Unicode BiDi neutral-character reversal in html2canvas (e.g. rendering '2512 /').
    """

    def test_prohibit_slash_25_format_in_builder(self):
        """
        buildPrintableDocumentElement must not use '/ 25' or '/25' in table cells.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        has_slash_25 = bool(re.search(r"/\s*25", self.builder_code))
        self.assertFalse(
            has_slash_25,
            "CRITICAL: Found '/ 25' or '/25' in buildPrintableDocumentElement. "
            "The slash character causes html2canvas to reverse and superimpose numbers (e.g. '2512 /'). "
            "Per Decision D-009, use 'من 25' instead."
        )

    def test_enforce_min_25_arabic_phrasing_for_risk_scores(self):
        """
        buildPrintableDocumentElement must format max single risk and corrective action scores with 'من 25'.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        # Check max single risk score formatting
        has_max_single_min_25 = bool(
            re.search(r"\$\{\s*esc\(\s*max_single_risk_score\s*\)\s*\}\s*من\s*25", self.builder_code)
            or re.search(r"max_single_risk_score.*من\s*25", self.builder_code)
        )
        self.assertTrue(
            has_max_single_min_25,
            "buildPrintableDocumentElement must format max single risk score using '${esc(max_single_risk_score)} من 25'."
        )

        # Check action item risk score formatting
        has_action_score_min_25 = bool(
            re.search(r"a\.(risk_score|score)[^}]*\}\s*من\s*25", self.builder_code)
        )
        self.assertTrue(
            has_action_score_min_25,
            "buildPrintableDocumentElement must format corrective action risk score cell using '${esc(...)} من 25'."
        )


class TestFlexboxEliminationInHeaderAndFooterContract(TestBidiTextOverlapFixBase):
    """
    Validates the elimination of Flexbox in document header and audit hash footer in favor of solid <table> layouts.
    Flexbox causes column collisions and horizontal overflow in html2canvas inside RTL containers.
    """

    def test_header_prohibits_flexbox_and_uses_table(self):
        """
        The document header in buildPrintableDocumentElement must NOT use display: flex,
        and must use a solid <table> element with explicit column widths.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        # Extract header region (between <!-- Header --> and <!-- Metadata Table -->)
        header_match = re.search(r"<!--\s*Header\s*-->([\s\S]*?)<!--\s*Metadata Table\s*-->", self.builder_code)
        self.assertTrue(bool(header_match), "Header section comment not found in buildPrintableDocumentElement.")
        header_content = header_match.group(1)

        self.assertNotIn(
            "display: flex",
            header_content.lower(),
            "CRITICAL: Document header uses 'display: flex'. In html2canvas, Flexbox inside RTL containers "
            "causes column collisions and text overlap. Must use standard <table> per Decision D-009."
        )
        self.assertNotIn(
            "justify-content",
            header_content.lower(),
            "Document header must not use 'justify-content: space-between'. Must use standard <table>."
        )

        self.assertIn(
            "<table",
            header_content.lower(),
            "Document header must use a <table> element for reliable layout in html2canvas."
        )

        # Verify explicit percentage widths on table cells (e.g. width: 55% / 45% or 60% / 40%)
        has_col_widths = bool(re.search(r"width:\s*(55%|60%|50%)", header_content))
        self.assertTrue(
            has_col_widths,
            "Document header <table> must specify explicit column widths (e.g. width: 55% / 45%) on <td> cells."
        )

    def test_audit_hash_footer_prohibits_flexbox_and_uses_table(self):
        """
        The audit hash footer in buildPrintableDocumentElement must NOT use display: flex,
        and must use a solid <table> element with explicit column widths.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        # Extract footer region (after <!-- Tamper-Proof Audit Hash -->)
        footer_match = re.search(r"<!--\s*Tamper-Proof Audit Hash\s*-->([\s\S]*?)(?:return|`|$)", self.builder_code)
        self.assertTrue(bool(footer_match), "Audit hash footer section not found in buildPrintableDocumentElement.")
        footer_content = footer_match.group(1)

        self.assertNotIn(
            "display: flex",
            footer_content.lower(),
            "CRITICAL: Audit hash footer uses 'display: flex'. This collapses in html2canvas. "
            "Must use a standard <table> layout per Decision D-009."
        )

        self.assertIn(
            "<table",
            footer_content.lower(),
            "Audit hash footer must use a <table> element for reliable layout in html2canvas."
        )

        has_col_widths = bool(re.search(r"width:\s*(65%|60%|70%)", footer_content))
        self.assertTrue(
            has_col_widths,
            "Audit hash footer <table> must specify explicit column widths (e.g. width: 65% / 35%) on <td> cells."
        )

    def test_dual_signatures_vertical_stacking(self):
        """
        Dual signature authorization table must vertically separate Arabic labels from dynamic Latin names
        using discrete <div> blocks instead of inline concatenation like '(${esc(contractor_name)})'.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        sig_match = re.search(r"<!--\s*Dual Signatures Authorization Table\s*-->([\s\S]*?)<!--\s*Tamper-Proof Audit Hash\s*-->", self.builder_code)
        self.assertTrue(bool(sig_match), "Dual signatures table section not found in buildPrintableDocumentElement.")
        sig_content = sig_match.group(1)

        # Prohibit inline parenthetical concatenation in the <th> headers
        has_inline_contractor_in_th = bool(re.search(r"اعتماد وتوقيع المقاول المنفذ\s*\(\$\{", sig_content))
        self.assertFalse(
            has_inline_contractor_in_th,
            "Dual signatures <th> must not concatenate '(${esc(contractor_name)})' on the same line as Arabic text. "
            "Use vertically stacked <div> elements per Decision D-009."
        )

        has_inline_client_in_th = bool(re.search(r"اعتماد وتوقيع ممثل العميل[^\n<]*\(\$\{", sig_content))
        self.assertFalse(
            has_inline_client_in_th,
            "Dual signatures <th> must not concatenate client representative name on the same line as Arabic text. "
            "Use vertically stacked <div> elements per Decision D-009."
        )


class TestPermitNameSanitizationContract(TestBidiTextOverlapFixBase):
    """
    Validates that permit names strip English parentheticals and isolate permit codes in LTR spans.
    """

    def test_builder_strips_english_parentheticals_from_permit_names(self):
        """
        buildPrintableDocumentElement must apply regex sanitization to strip Latin parentheticals
        from permit names before rendering.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        has_permit_sanitization = bool(
            re.search(r"replace\s*\(\s*/\\\([A-Za-z\\s&]+\\\)/g\s*,\s*['\"]['\"]\s*\)", self.builder_code)
            or re.search(r"cleanPermitName", self.builder_code)
            or re.search(r"permit_name.*replace\s*\(.*/g", self.builder_code)
        )
        self.assertTrue(
            has_permit_sanitization,
            "buildPrintableDocumentElement must sanitize permit names to strip Latin parentheticals "
            "(e.g. .replace(/\\([A-Za-z\\s&]+\\)/g, '').trim()) per Decision D-009."
        )

    def test_permit_code_isolated_in_ltr_span(self):
        """
        buildPrintableDocumentElement must wrap permit IDs/codes in a <span dir="ltr"> with monospace font.
        """
        self.assertTrue(bool(self.builder_code), "buildPrintableDocumentElement not found.")

        has_dir_ltr_span = bool(
            re.search(r"<span\s+dir=['\"]ltr['\"][^>]*font-family:\s*monospace[^>]*>\s*\$\{\s*esc\(\s*p\.(permit_id|permit_code)", self.builder_code)
            or re.search(r"dir=['\"]ltr['\"][^>]*>\s*\$\{\s*esc\(\s*p\.(permit_id|permit_code)", self.builder_code)
        )
        self.assertTrue(
            has_dir_ltr_span,
            "buildPrintableDocumentElement must isolate permit ID/code within '<span dir=\"ltr\">' "
            "to prevent alphanumeric bleed into Arabic columns."
        )

    def test_permit_name_sanitizer_regex_logic(self):
        """
        Unit test validating the regex contract for permit name sanitization across standard permit types.
        """
        sample_cases = [
            ("تصريح العمل العام الرئيسي (General Work Permit)", "تصريح العمل العام الرئيسي"),
            ("تصريح الأعمال الساخنة واللحام (Hot Work & Welding)", "تصريح الأعمال الساخنة واللحام"),
            ("تصريح دخول الأماكن المغلقة (Confined Space Entry)", "تصريح دخول الأماكن المغلقة"),
            ("تصريح العمل على الارتفاعات (Working At Height)", "تصريح العمل على الارتفاعات"),
            ("تصريح عزل الطاقة والإغلاق (LOTO)", "تصريح عزل الطاقة والإغلاق"),
        ]

        pattern = r"\([A-Za-z\s&]+\)"
        for raw, expected in sample_cases:
            cleaned = re.sub(pattern, "", raw).strip()
            self.assertEqual(
                cleaned,
                expected,
                f"Permit name '{raw}' was cleaned to '{cleaned}', expected '{expected}'"
            )


class TestOfflineBundleParityContract(TestBidiTextOverlapFixBase):
    """
    Validates that offline files (offline/PRJ-29-offline.html) strictly adhere to Decision D-009 contracts.
    """

    def test_offline_bundle_contains_no_forbidden_subtitles(self):
        """
        offline/PRJ-29-offline.html must not contain forbidden English subtitles.
        """
        if not self.offline_html:
            self.skipTest("offline/PRJ-29-offline.html does not exist yet.")

        offline_builder = self._extract_function(self.offline_html, "buildPrintableDocumentElement")
        self.assertTrue(bool(offline_builder), "buildPrintableDocumentElement not found in offline HTML.")

        violations = []
        for pattern in TestSectionTitlesPureArabicContract.FORBIDDEN_SUBTITLES:
            matches = re.findall(pattern, offline_builder, re.IGNORECASE)
            if matches:
                violations.append(matches[0])

        self.assertEqual(
            violations,
            [],
            f"offline/PRJ-29-offline.html contains forbidden English subtitles: {violations}"
        )

    def test_offline_bundle_has_no_slash_25(self):
        """
        offline/PRJ-29-offline.html must not contain '/ 25' or '/25' in buildPrintableDocumentElement.
        """
        if not self.offline_html:
            self.skipTest("offline/PRJ-29-offline.html does not exist yet.")

        offline_builder = self._extract_function(self.offline_html, "buildPrintableDocumentElement")
        self.assertTrue(bool(offline_builder), "buildPrintableDocumentElement not found in offline HTML.")

        has_slash_25 = bool(re.search(r"/\s*25", offline_builder))
        self.assertFalse(
            has_slash_25,
            "offline/PRJ-29-offline.html still contains '/ 25' or '/25'. Must use 'من 25'."
        )


if __name__ == "__main__":
    unittest.main()
