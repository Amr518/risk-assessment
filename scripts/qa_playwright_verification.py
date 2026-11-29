import asyncio
import json
import base64
from playwright.async_api import async_playwright

TEST_PAYLOAD = {
    "site_name": "محطة الشيلر المركزية - مبنى B2",
    "contractor_name": "AEC Cooling",
    "client_name": "شركة القاهرة للصناعات الدوائية والغذائية",
    "client_representative": "م. أحمد محمود عثمان (رئيس قسم السلامة)",
    "inspector_name": "م. عمرو عبد الفتاح (مفتش معتمد)",
    "task_description": "صيانة دورية وقائية للشيلر المركزي واستبدال صمامات الضغط العالي واللحام بالأكسجين"
}

TEST_EVAL_DATA = {
    "site_name": "محطة الشيلر المركزية - مبنى B2",
    "compliance_score": 88,
    "acceptance_status": "مرتفع — يتطلب موافقة مزدوجة (مشرف السلامة + مدير الموقع)",
    "total_actual_risk_points": 65,
    "acceptable_max_points": 30,
    "max_single_risk": 15,
    "max_single_risk_score": 15,
    "simops_conflicts": [
        {
            "activity_1": "لحام ساخن وتفريغ شحنة",
            "activity_2": "أعمال تنظيف بمذيبات كيميائية متطايرة",
            "risk_level": "مرتفع",
            "mitigation": "تنسيق توقيت العمل وفصل النطاقات بحاجز مقاوم للحريق 10 أمتار"
        }
    ],
    "permits_required": [
        { "permit_id": "PTW-HOT-20261128-09A", "permit_name": "تصريح عمل ساخن ولحام (Hot Work)", "status": "معتمد ومستوفٍ", "conditions": "طفايات حريق بودرة 12 كجم + مراقب حريق دائم" },
        { "permit_id": "PTW-GEN-20261128-11B", "permit_name": "تصريح عمل عام للدخول (General Permit)", "status": "معتمد ومستوفٍ", "conditions": "ارتداء مهمات الوقاية بالكامل" }
    ],
    "action_items": [
        { "question_text": "هل تم استيفاء تصريح العمل الساخن وتجهيز طفايات الحريق؟", "hazard_desc": "خطر اندلاع حريق أو شرر بجوار عوازل الشيلر", "action": "تأمين موقع اللحام ببطانية حريق وفحص ضغط الطفايات فوراً", "priority": "حرجة فوراً", "risk_score": 15 },
        { "question_text": "هل تم عزل وفصل الطاقة الكهربائية LOTO؟", "hazard_desc": "خطر الصعق الكهربائي أثناء فك لوحة التحكم", "action": "تطبيق إجراءات القفل والوسم LOTO والتأكد من انعدام الجهد", "priority": "عالية جداً", "risk_score": 12 }
    ],
    "all_inspected_items": [
        { "module_name": "اللحام والقطع", "question_text": "هل تم استيفاء تصريح العمل الساخن وتجهيز طفايات الحريق؟", "status": "hazard", "status_label": "خطر مرصود ⚠️", "actual_score": 15, "action": "تأمين موقع اللحام ببطانية حريق وفحص ضغط الطفايات" },
        { "module_name": "عزل الطاقة LOTO", "question_text": "هل تم عزل وفصل الطاقة الكهربائية؟", "status": "hazard", "status_label": "خطر مرصود ⚠️", "actual_score": 12, "action": "تطبيق القفل والوسم LOTO" },
        { "module_name": "مهمات الوقاية PPE", "question_text": "هل تم ارتداء كافة مهمات الوقاية المقررة؟", "status": "pass", "status_label": "مستوفٍ تماماً ✅", "actual_score": 0, "action": "استمرار الالتزام" },
        { "module_name": "تصاريح الدخول", "question_text": "هل تم اعتماد تصريح العمل العام للدخول؟", "status": "pass", "status_label": "مستوفٍ تماماً ✅", "actual_score": 0, "action": "مستوفٍ" }
    ]
}

async def verify_target(page, target_name):
    print(f"\n========================================================")
    print(f"VERIFYING TARGET: {target_name}")
    print(f"========================================================")

    res = await page.evaluate("""async ([evalData, payload]) => {
        const report = {
            target: window.location.href,
            checks: {},
            errors: []
        };

        // 1. Check if buildPrintableDocumentElement is available
        let docElem;
        if (typeof window.buildPrintableDocumentElement === 'function') {
            docElem = window.buildPrintableDocumentElement(evalData, payload);
        } else if (typeof buildPrintableDocumentElement === 'function') {
            docElem = buildPrintableDocumentElement(evalData, payload);
        } else if (window.AecApp && typeof window.AecApp.buildPrintableDocumentElement === 'function') {
            docElem = window.AecApp.buildPrintableDocumentElement(evalData, payload);
        } else {
            report.errors.push("buildPrintableDocumentElement function not found");
            return report;
        }

        // Mount docElem to inspect layout & bounding boxes
        const wrapper = document.createElement('div');
        wrapper.id = 'qa-verification-wrapper';
        wrapper.style.cssText = 'position: fixed; left: 0; top: 0; width: 794px; min-height: 1123px; overflow: visible; z-index: 1000; background: #ffffff;';
        wrapper.appendChild(docElem);
        document.body.appendChild(wrapper);

        try {
            const html = docElem.innerHTML;

            // 2. Check 5 Section Titles
            const expectedTitles = [
                "مؤشرات تقييم المخاطر ونسبة الامتثال",
                "سجل تعارض الأنشطة المتزامنة (SIMOPS)",
                "تصاريح العمل المرتبطة بالمهمة الميدانية",
                "الإجراءات التصحيحية الفورية المطلوبة",
                "سجل التفتيش الميداني الشامل لكافة بنود واشتراطات السلامة"
            ];
            
            const prohibitedSubstrings = [
                "(Score & Risk Matrix)",
                "(Score &amp; Risk Matrix)",
                "Alerts & Mitigations",
                "(Associated PTW Permits)",
                "(Immediate Corrective Actions)",
                "(All Inspected Checkpoints)"
            ];

            report.checks.sectionTitles = {};
            for (const title of expectedTitles) {
                const found = html.includes(title);
                report.checks.sectionTitles[title] = found;
                if (!found) {
                    report.errors.push(`Missing expected section title: ${title}`);
                }
            }

            report.checks.prohibitedSubstrings = {};
            for (const bad of prohibitedSubstrings) {
                const found = html.includes(bad);
                report.checks.prohibitedSubstrings[bad] = !found; // true means correctly absent
                if (found) {
                    report.errors.push(`Prohibited English subtitle found: ${bad}`);
                }
            }

            // 3. Check Score Ratios "من 25" vs prohibited slashes
            const scoreRatioPattern = /من 25/;
            const hasScoreMin25 = scoreRatioPattern.test(html);
            report.checks.hasMin25 = hasScoreMin25;
            if (!hasScoreMin25) {
                report.errors.push("Missing 'من 25' ratio phrasing");
            }

            const prohibitedSlashScore = /(\d+)\s*\/\s*25|25\s*\/\s*(\d+)/;
            const hasProhibitedSlash = prohibitedSlashScore.test(html);
            report.checks.prohibitedSlashScoreAbsent = !hasProhibitedSlash;
            if (hasProhibitedSlash) {
                report.errors.push("Found prohibited slash score syntax (e.g. / 25 or 25 /)");
            }

            // 4. Check PTW permit names stripped of Latin parentheticals
            const hasParenthesizedHotWork = /تصريح عمل ساخن ولحام\s*\(Hot Work\)/.test(html);
            report.checks.ptwCleaned = !hasParenthesizedHotWork;
            if (hasParenthesizedHotWork) {
                report.errors.push("PTW permit name still has English parentheticals (Hot Work)");
            }

            // 5. Check Table column collisions & overlapping elements
            const tables = docElem.querySelectorAll('table');
            report.checks.tableCount = tables.length;
            report.checks.tablesOverlapFree = true;
            
            let tableIndex = 0;
            const tableDetails = [];
            for (const tbl of tables) {
                tableIndex++;
                const tblRect = tbl.getBoundingClientRect();
                const rows = tbl.querySelectorAll('tr');
                const rowCollisions = [];

                for (let r = 0; r < rows.length; r++) {
                    const cells = Array.from(rows[r].children).filter(c => c.tagName === 'TD' || c.tagName === 'TH');
                    for (let i = 0; i < cells.length - 1; i++) {
                        const c1 = cells[i].getBoundingClientRect();
                        const c2 = cells[i + 1].getBoundingClientRect();
                        // In RTL, c1 is to the right of c2: c1.left >= c2.right (or c2.left >= c1.right in LTR)
                        // An overlap occurs if horizontal spans intersect with more than 1px tolerance
                        const horizontalOverlap = Math.max(0, Math.min(c1.right, c2.right) - Math.max(c1.left, c2.left));
                        if (horizontalOverlap > 1.5) {
                            rowCollisions.push({
                                row: r,
                                cell1: cells[i].textContent.trim().substring(0, 20),
                                cell2: cells[i + 1].textContent.trim().substring(0, 20),
                                overlapWidth: horizontalOverlap
                            });
                        }
                    }
                }

                tableDetails.push({
                    tableIndex,
                    rowCount: rows.length,
                    width: tblRect.width,
                    collisions: rowCollisions
                });

                if (rowCollisions.length > 0) {
                    report.checks.tablesOverlapFree = false;
                    report.errors.push(`Table ${tableIndex} has colliding cells: ${JSON.stringify(rowCollisions)}`);
                }
            }
            report.tableDetails = tableDetails;

            // 6. Check dual signatures layout (table with 2 vertical columns)
            const sigThs = docElem.querySelectorAll('th');
            let sigHeadersFound = false;
            for (const th of sigThs) {
                if (th.textContent.includes('اعتماد وتوقيع المقاول المنفذ')) {
                    sigHeadersFound = true;
                }
            }
            report.checks.signatureHeadersProper = sigHeadersFound;

            // 7. Test PDF Generation and Blob Size
            let pdfBlobSize = 0;
            if (typeof html2pdf !== 'undefined') {
                const opt = {
                    margin: [6, 6, 6, 6],
                    filename: 'qa_verification_test.pdf',
                    image: { type: 'jpeg', quality: 0.98 },
                    html2canvas: { scale: 2, useCORS: true, allowTaint: true, backgroundColor: '#ffffff', windowWidth: 794 },
                    jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' }
                };
                const pdfBlob = await html2pdf().from(docElem).set(opt).outputPdf('blob');
                pdfBlobSize = pdfBlob.size;
            }
            report.checks.pdfBlobSize = pdfBlobSize;
            report.checks.pdfSizeValid = pdfBlobSize > 500000;
            if (pdfBlobSize <= 500000) {
                report.errors.push(`Generated PDF blob size too small: ${pdfBlobSize} bytes (expected > 500,000 bytes)`);
            }

            return report;
        } finally {
            document.body.removeChild(wrapper);
        }
    }""", [TEST_EVAL_DATA, TEST_PAYLOAD])

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return res

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=['--no-sandbox'])
        
        # Target 1: Local frontend index.html
        page1 = await browser.new_page()
        local_url = "file:///home/agent-ai/Documents/antigravity/clever-galileo/workspace/PRJ-29-enterprise-ra-ptw/frontend/index.html"
        await page1.goto(local_url, wait_until='networkidle')
        res1 = await verify_target(page1, f"Local Frontend ({local_url})")

        # Target 2: Live GitHub Pages
        page2 = await browser.new_page()
        live_url = "https://amr518.github.io/risk-assessment/"
        await page2.goto(live_url, wait_until='networkidle')
        res2 = await verify_target(page2, f"Live Production GitHub Pages ({live_url})")

        await browser.close()

        # Final Verification Assertion
        all_passed = (len(res1['errors']) == 0 and res1['checks']['pdfSizeValid'] and
                      len(res2['errors']) == 0 and res2['checks']['pdfSizeValid'])
        
        print("\n========================================================")
        print(f"OVERALL QA VERIFICATION: {'SUCCESS (100% PASS)' if all_passed else 'FAILED'}")
        print("========================================================")
        return all_passed

if __name__ == "__main__":
    success = asyncio.run(main())
    exit(0 if success else 1)
