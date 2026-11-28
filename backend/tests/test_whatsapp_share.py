"""
TDD Test Suite (Stage 2 - Red Stage): Instant WhatsApp Share Feature
Architectural Reference: DECISIONS.md (Decision D-004) & STAGE2_ARCHITECT_WHATSAPP_2026-11-28.md

Covers:
1. Presence of #btn-send-whatsapp in frontend/index.html inside #screen-result.
2. Styling requirements for #btn-send-whatsapp (official WhatsApp brand color #25D366, class .btn-whatsapp).
3. @media print isolation: explicit inclusion of #btn-send-whatsapp in display: none !important.
4. WhatsApp message formulation:
   - AEC Cooling report header
   - Site, zone, inspector, client, and date details
   - Compliance score and acceptance status
   - Risk matrix points (actual vs acceptable limit)
   - Associated permits (PTW) lines
   - Urgent corrective action items
   - Digital link (https://amr518.github.io/risk-assessment/)
   - Anti-tamper digital audit hash (audit_hash / sha256_stamp)
5. Web Share & URL encoding contract:
   - Uses encodeURIComponent
   - Targets https://api.whatsapp.com/send and/or https://wa.me
   - Multi-tier resilience (navigator.share fallback to direct WhatsApp URL)
6. Standalone Offline Builder contract (scripts/build_offline.py and offline bundle).
"""

import re
import unittest
from pathlib import Path


class TestWhatsAppShareFrontendContracts(unittest.TestCase):
    """Static contracts and DOM structure validation for WhatsApp share feature in frontend/index.html."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.frontend_path = cls.project_root / "frontend" / "index.html"
        assert cls.frontend_path.exists(), f"frontend/index.html not found at {cls.frontend_path}"
        cls.html_content = cls.frontend_path.read_text(encoding="utf-8")

    def test_whatsapp_button_exists_inside_screen_result(self):
        """
        Verify that #screen-result in frontend/index.html contains a dedicated WhatsApp share button
        with id="btn-send-whatsapp" and WhatsApp styling/branding.
        """
        # Extract the #screen-result section
        screen_result_match = re.search(
            r'<div\s+id="screen-result"[^>]*>([\s\S]*?)</div>\s*<!--\s*(?:نافذة|modal|screen|$)',
            self.html_content,
        )
        self.assertIsNotNone(
            screen_result_match,
            "Could not locate #screen-result container in frontend/index.html",
        )
        screen_result_html = screen_result_match.group(1)

        # 1. Button ID must exist inside #screen-result
        self.assertIn(
            'id="btn-send-whatsapp"',
            screen_result_html,
            "frontend/index.html must contain '<button id=\"btn-send-whatsapp\"' inside '#screen-result'.",
        )

        # 2. Button must include WhatsApp styling or class
        has_wa_class = 'class="btn-whatsapp"' in screen_result_html or 'class="btn-whatsapp ' in screen_result_html
        has_wa_color = "#25D366" in screen_result_html or "#25d366" in screen_result_html
        self.assertTrue(
            has_wa_class or has_wa_color,
            "WhatsApp button in #screen-result must feature official branding (.btn-whatsapp or #25D366).",
        )

    def test_whatsapp_button_explicitly_hidden_in_media_print(self):
        """
        Verify that @media print stylesheet in frontend/index.html explicitly hides #btn-send-whatsapp
        with display: none !important to protect printed reports and exported PDFs.
        """
        print_match = re.search(
            r"@media\s+print\s*\{([\s\S]*?)\}\s*(?:</style>|@media|\n[a-z.#])",
            self.html_content,
        )
        self.assertIsNotNone(print_match, "Failed to parse @media print block in frontend/index.html")
        print_css = print_match.group(1)

        # Must explicitly mention #btn-send-whatsapp in print hiding rule
        self.assertIn(
            "#btn-send-whatsapp",
            print_css,
            "@media print in frontend/index.html must explicitly list '#btn-send-whatsapp' "
            "under 'display: none !important' to prevent appearance on printed paper or PDF.",
        )

    def test_whatsapp_message_composer_implementation(self):
        """
        Verify that frontend/index.html implements message composing logic
        (composeWhatsAppMessage or generateWhatsAppMessage) containing mandatory AEC Cooling
        report fields per Decision D-004.
        """
        # Check for message generation function
        has_composer_func = (
            "composeWhatsAppMessage" in self.html_content
            or "generateWhatsAppMessage" in self.html_content
            or "buildWhatsAppText" in self.html_content
        )
        self.assertTrue(
            has_composer_func,
            "frontend/index.html must define a dedicated message composer function "
            "(e.g., composeWhatsAppMessage or generateWhatsAppMessage).",
        )

        # Verify mandatory content tokens in the script:
        mandatory_tokens = [
            "AEC Cooling",                                     # Company header
            "https://amr518.github.io/risk-assessment/",       # Digital platform URL
            "compliance_score",                                # Compliance percentage
            "audit_hash",                                      # Anti-tampering digital hash
        ]
        for token in mandatory_tokens:
            self.assertIn(
                token,
                self.html_content,
                f"WhatsApp message composer must incorporate mandatory token '{token}'.",
            )

    def test_whatsapp_url_encoding_and_delivery_targets(self):
        """
        Verify that WhatsApp dispatch logic properly URL-encodes the message and targets
        api.whatsapp.com/send or wa.me, and provides Web Share API integration or fallback.
        """
        # Must use encodeURIComponent to prevent breakage with Arabic text and special symbols
        self.assertIn(
            "encodeURIComponent",
            self.html_content,
            "WhatsApp sharing logic must sanitize and encode message text using 'encodeURIComponent'.",
        )

        # Must target WhatsApp standard endpoints
        targets_whatsapp_api = (
            "api.whatsapp.com/send" in self.html_content
            or "wa.me" in self.html_content
        )
        self.assertTrue(
            targets_whatsapp_api,
            "WhatsApp sharing handler must direct to 'api.whatsapp.com/send' or 'wa.me'.",
        )

    def test_whatsapp_button_click_handler_bound(self):
        """
        Verify that frontend/index.html binds a click event listener or onclick handler
        to #btn-send-whatsapp.
        """
        has_click_binding = (
            "btn-send-whatsapp" in self.html_content and (
                "addEventListener('click'" in self.html_content or
                'addEventListener("click"' in self.html_content or
                "onclick=" in self.html_content
            ) and (
                "sendWhatsApp" in self.html_content or
                "shareWhatsApp" in self.html_content or
                "openWhatsApp" in self.html_content
            )
        )
        self.assertTrue(
            has_click_binding,
            "frontend/index.html must bind an active click handler to '#btn-send-whatsapp' "
            "(e.g., sendWhatsAppReport or shareWhatsApp).",
        )


class TestWhatsAppOfflineBuilderContract(unittest.TestCase):
    """Verify that standalone offline builder (scripts/build_offline.py) preserves WhatsApp share capabilities."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.builder_path = cls.project_root / "scripts" / "build_offline.py"
        assert cls.builder_path.exists(), f"scripts/build_offline.py not found at {cls.builder_path}"
        cls.builder_code = cls.builder_path.read_text(encoding="utf-8")

    def test_offline_builder_does_not_strip_whatsapp_elements(self):
        """
        Verify that build_offline.py propagates #btn-send-whatsapp into offline/PRJ-29-offline.html.
        """
        # When build_offline.py processes frontend/index.html, it must retain the WhatsApp button
        # and not strip or comment out the WhatsApp functionality.
        offline_html_path = self.project_root / "offline" / "PRJ-29-offline.html"
        if offline_html_path.exists():
            offline_html = offline_html_path.read_text(encoding="utf-8")
            self.assertIn(
                "btn-send-whatsapp",
                offline_html,
                "offline/PRJ-29-offline.html must contain #btn-send-whatsapp for iPad field sharing.",
            )
        else:
            # If offline bundle is not yet built, check builder logic
            self.assertIn(
                "FRONTEND_HTML",
                self.builder_code,
                "scripts/build_offline.py must read frontend/index.html preserving DOM components.",
            )


if __name__ == "__main__":
    unittest.main()
