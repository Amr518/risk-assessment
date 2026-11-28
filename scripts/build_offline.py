#!/usr/bin/env python3
"""
Builds a 100% standalone, offline-capable HTML file (offline/PRJ-29-offline.html)
for iPad / mobile field usage without any backend server or network connection.
"""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_HTML = ROOT / "frontend" / "index.html"
QUESTIONS_JSON = ROOT / "data" / "questions.json"
PERMITS_JSON = ROOT / "data" / "permits.json"
VENDOR_BUNDLE = ROOT / "frontend" / "vendor" / "html2pdf.bundle.min.js"
OUT_FILE = ROOT / "offline" / "PRJ-29-offline.html"


def get_seed_data():
    now = datetime.now()
    zones = [
        {
            "zone_id": "zone-roof-chiller-01",
            "zone_code": "ROOF-CHILLER-01",
            "zone_name": "سطح المبنى عند الشيلرات (Trane Chillers Roof)",
            "is_hazardous_area": 0,
        },
        {
            "zone_id": "zone-prod-line-02",
            "zone_code": "PROD-LINE-02",
            "zone_name": "خط الإنتاج رقم 2 (Production Line 02)",
            "is_hazardous_area": 0,
        },
        {
            "zone_id": "zone-tank-farm-01",
            "zone_code": "TANK-FARM-01",
            "zone_name": "منطقة التنكات والمذيبات (Tank Farm - ATEX)",
            "is_hazardous_area": 1,
        },
        {
            "zone_id": "zone-main-substation",
            "zone_code": "MAIN-SUBSTATION",
            "zone_name": "محطة المحولات واللوحات الرئيسية (Substation)",
            "is_hazardous_area": 1,
        },
    ]
    workers = [
        {
            "worker_id": "w-emp-405",
            "badge_qr_code": "EMP-405",
            "full_name": "أحمد محمود",
            "company_name": "AEC Cooling",
            "role": "لحام أرجون وأكسي أسيتيلين",
            "certifications": {
                "Certified_Welder_6G": (now + timedelta(days=180)).isoformat(),
                "Hot_Work_Safety": (now + timedelta(days=180)).isoformat(),
            },
        },
        {
            "worker_id": "w-emp-406",
            "badge_qr_code": "EMP-406",
            "full_name": "سامي إبراهيم",
            "company_name": "AEC Cooling",
            "role": "فني تبريد وشيلرات",
            "certifications": {
                "LOTO_Authorized": (now + timedelta(days=120)).isoformat(),
                "Refrigerant_Recovery": (now + timedelta(days=200)).isoformat(),
                "Working_At_Height": (now + timedelta(days=90)).isoformat(),
            },
        },
        {
            "worker_id": "w-emp-407",
            "badge_qr_code": "EMP-407",
            "full_name": "كريم حسن",
            "company_name": "AEC Cooling",
            "role": "فني تركيبات ورفع",
            "certifications": {
                "Working_At_Height": (now - timedelta(days=10)).isoformat(),
                "Rigger_Level_1": (now + timedelta(days=150)).isoformat(),
            },
        },
    ]
    return zones, workers


OFFLINE_PRINT_CSS = """
<style id="offline-print-style">
#offline-print-report { display: none; }
@media print {
    body > *:not(#offline-print-report) { display: none !important; }
    #offline-print-report {
        display: block !important;
        background: #ffffff !important;
        color: #0f172a !important;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Tahoma, Arial, sans-serif;
        padding: 18px;
        direction: rtl;
    }
    #offline-print-report table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 12px; }
    #offline-print-report th, #offline-print-report td { border: 1px solid #cbd5e1; padding: 6px; text-align: right; }
    #offline-print-report th { background: #f1f5f9; }
}
</style>
"""


def build_offline_script(questions_data, permits_data, zones_data, workers_data):
    payload_json = json.dumps(
        {
            "questions": questions_data,
            "permits": permits_data,
            "zones": zones_data,
            "workers": workers_data,
        },
        ensure_ascii=False,
    )

    return f"""
<div id="offline-print-report"></div>
<script>
(function() {{
    window.__PRJ29_OFFLINE__ = true;
    const OFFLINE_DATA = {payload_json};
    window.__OFFLINE_DATA__ = OFFLINE_DATA;
    const PERMITS_STORE_KEY = "prj29_offline_permits_v1";
    const ASSESSMENTS_STORE_KEY = "prj29_offline_assessments_v1";

    function loadStoredPermits() {{
        try {{
            return JSON.parse(localStorage.getItem(PERMITS_STORE_KEY) || "[]");
        }} catch (_) {{
            return [];
        }}
    }}

    function saveStoredPermits(list) {{
        try {{
            localStorage.setItem(PERMITS_STORE_KEY, JSON.stringify(list));
        }} catch (_) {{}}
    }}

    function uuid4() {{
        if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
        return "off-" + Math.random().toString(16).slice(2) + "-" + Date.now().toString(16);
    }}

    function makeJsonResponse(obj, status = 200) {{
        return {{
            ok: status >= 200 && status < 300,
            status: status,
            json: async () => obj,
            text: async () => JSON.stringify(obj),
            blob: async () => new Blob([JSON.stringify(obj)], {{ type: "application/json" }})
        }};
    }}

    function evaluateOfflineAssessment(payload) {{
        const qIndex = {{}};
        (OFFLINE_DATA.questions.modules || []).forEach(mod => {{
            const rInit = (mod.risk_initial && mod.risk_initial.result) || 8;
            const rRes = (mod.risk_residual && mod.risk_residual.result) || 4;
            (mod.questions || []).forEach(q => {{
                qIndex[q.id] = {{
                    module_name: mod.name,
                    category: q.category || "سلامة",
                    text: q.text,
                    hazard_desc: q.hazard_desc || "",
                    default_action: q.default_action || "معالجة الخطر فوراً وتأمين الموقع",
                    priority: q.priority || "عاجل فوراً",
                    risk_initial: rInit,
                    risk_residual: rRes,
                }};
            }});
        }});

        let totalEvaluated = 0, safeCount = 0, hazardCount = 0;
        let totalInitialRisk = 0, acceptableMax = 0, totalActualRisk = 0, maxSingleRisk = 0;
        const actionItems = [];
        const allItems = [];

        (payload.answers || []).forEach(ans => {{
            const qid = ans.question_id || "";
            const status = ans.status || "na";
            const info = qIndex[qid] || {{
                module_name: ans.module_name || "بند مخصص",
                category: ans.category || "فحص ميداني",
                text: ans.question_text || qid,
                hazard_desc: "خطر ميداني مرصود",
                default_action: "معالجة الخطر فوراً",
                priority: "عاجل فوراً",
                risk_initial: 12,
                risk_residual: 4,
            }};
            const initPts = Number(info.risk_initial || 8);
            const resPts = Number(info.risk_residual || 4);
            let statusLabel = "لا ينطبق ⚪", action = null, priority = null, actualPts = 0;

            if (status === "safe") {{
                totalEvaluated++; safeCount++;
                totalInitialRisk += initPts; acceptableMax += resPts; totalActualRisk += resPts;
                actualPts = resPts;
                if (actualPts > maxSingleRisk) maxSingleRisk = actualPts;
                statusLabel = "مستوفٍ وآمن ✅";
            }} else if (status === "hazard") {{
                totalEvaluated++; hazardCount++;
                totalInitialRisk += initPts; acceptableMax += resPts; totalActualRisk += initPts;
                actualPts = initPts;
                if (actualPts > maxSingleRisk) maxSingleRisk = actualPts;
                statusLabel = "يوجد خطر ⚠️";
                action = ans.action || info.default_action;
                priority = ans.priority || info.priority;
                actionItems.push({{
                    question_id: qid,
                    module_name: info.module_name,
                    category: info.category,
                    question_text: info.text,
                    hazard_desc: info.hazard_desc,
                    action,
                    priority,
                    risk_score: actualPts,
                    risk_initial: initPts,
                }});
            }}

            allItems.push({{
                question_id: qid,
                module_name: info.module_name,
                category: info.category,
                question_text: info.text,
                status,
                status_label: statusLabel,
                action,
                priority,
                actual_score: actualPts,
            }});
        }});

        const selectedModules = payload.selected_modules || [];
        const hasHotWork = selectedModules.includes("step_3_chiller_welding") || selectedModules.includes("step_6_bucket_elevator_installation");
        const hasPainting = selectedModules.includes("step_8_painting_supports");
        const hasHeightsCrane = selectedModules.includes("step_7_piping_heights_crane_scaffold");
        const hasGroundTraffic = selectedModules.includes("step_1_workers_entry") || selectedModules.includes("step_2_tools_materials_entry");

        const now = new Date();
        const dateCode = now.toISOString().slice(0, 10).replace(/-/g, "");
        const permitDurationHours = Number(payload.permit_duration_hours || 8);
        const permitDefs = [];

        if (hasHotWork) {{
            permitDefs.push({{
                permit_code: "HOT_WORK",
                permit_id: `PTW-HW-${{dateCode}}-${{Math.random().toString(16).slice(2, 6).toUpperCase()}}`,
                permit_name: "تصريح عمل ساخن (Hot Work Permit)",
                conditions: "طفايتي بودرة 6 كجم + بطانية حريق 11 م + مراقبة حريق 60 دقيقة بعد الانتهاء + فحص LEL < 10%",
            }});
        }}
        if (selectedModules.includes("step_5_chiller_vacuum_charging")) {{
            permitDefs.push({{
                permit_code: "LOTO",
                permit_id: `PTW-LOTO-${{dateCode}}-${{Math.random().toString(16).slice(2, 6).toUpperCase()}}`,
                permit_name: "تصريح عزل الطاقة والأقفال (LOTO Permit)",
                conditions: "عزل القاطع الرئيسي + تسجيل رقم القفل الفعلي + Test-Verify-Test + تصفير الفريون",
            }});
        }}
        if (selectedModules.includes("step_4_chiller_vibration_isolators") || selectedModules.includes("step_6_bucket_elevator_installation") || hasHeightsCrane) {{
            permitDefs.push({{
                permit_code: "WORKING_AT_HEIGHT",
                permit_id: `PTW-WAH-${{dateCode}}-${{Math.random().toString(16).slice(2, 6).toUpperCase()}}`,
                permit_name: "تصريح عمل على ارتفاعات ورفع (Height & Rigging Permit)",
                conditions: "فحص السقالة/المان ليفت/الونش + ربط حزام الأمان بنقطة ثابتة + عزل المنطقة السفلية",
            }});
        }}
        if (hasPainting) {{
            permitDefs.push({{
                permit_code: "CHEMICAL",
                permit_id: `PTW-CHEM-${{dateCode}}-${{Math.random().toString(16).slice(2, 6).toUpperCase()}}`,
                permit_name: "تصريح مواد كيميائية ودهانات (Chemical Permit)",
                conditions: "توفر صحائف MSDS + تهوية ميكانيكية/طبيعية + حظر تام للأعمال الساخنة المجاورة",
            }});
        }}
        permitDefs.push({{
            permit_code: "GENERAL_PTW",
            permit_id: `PTW-GEN-${{dateCode}}-${{Math.random().toString(16).slice(2, 6).toUpperCase()}}`,
            permit_name: "تصريح العمل العام الرئيسي (General Work Permit)",
            conditions: `صلاحية التصريح ${{permitDurationHours}} ساعات — التزام بمهمات الوقاية ومسالك الطوارئ`,
        }});

        const permitChecklists = [];
        const failedPermits = new Set();
        const uncheckedPermits = new Set();
        const existingCodes = new Set(permitDefs.map(p => p.permit_code));

        (payload.permit_checklists || []).forEach(pc => {{
            const pCode = pc.permit_code || "";
            const pName = pc.permit_name || pCode;
            const itemsOut = [];
            let hasFail = false;
            let hasUnchecked = false;

            (pc.items || []).forEach(it => {{
                const st = it.status || "unchecked";
                let lbl = "مستوفٍ ✅";
                if (st === "hazard") {{
                    hasFail = true;
                    lbl = "غير مستوفٍ ❌";
                    totalEvaluated++; hazardCount++;
                    totalInitialRisk += 16; acceptableMax += 4; totalActualRisk += 16;
                    if (16 > maxSingleRisk) maxSingleRisk = 16;
                    actionItems.push({{
                        question_id: it.id || pCode,
                        module_name: `تصريح: ${{pName}}`,
                        category: "بنود تصريح العمل",
                        question_text: it.text || "",
                        hazard_desc: "بند تصريح عمل غير مستوفٍ (خطر حرج)",
                        action: "استيفاء اشتراط التصريح فوراً وإيقاف العمل لحين المعالجة",
                        priority: "عاجل فوراً",
                        risk_score: 16,
                        risk_initial: 16,
                    }});
                }} else if (st === "unchecked") {{
                    hasUnchecked = true;
                    lbl = "غير معلّم (لم يُفحص) ⚠️";
                    totalEvaluated++; hazardCount++;
                    totalInitialRisk += 12; acceptableMax += 3; totalActualRisk += 12;
                    if (12 > maxSingleRisk) maxSingleRisk = 12;
                    actionItems.push({{
                        question_id: it.id || pCode,
                        module_name: `تصريح: ${{pName}}`,
                        category: "بنود تصريح العمل",
                        question_text: it.text || "",
                        hazard_desc: "بند تصريح عمل غير معلّم (لم يتم فحصه)",
                        action: "فحص البند وتحديد حالته (مستوفٍ أو غير مستوفٍ) قبل اعتماد التصريح",
                        priority: "إلزامي قبل البدء",
                        risk_score: 12,
                        risk_initial: 12,
                    }});
                }} else if (st === "na") {{
                    lbl = "لا ينطبق ⚪";
                }} else {{
                    totalEvaluated++; safeCount++;
                    totalInitialRisk += 4; acceptableMax += 2; totalActualRisk += 2;
                    if (2 > maxSingleRisk) maxSingleRisk = 2;
                }}
                itemsOut.push({{ id: it.id || "", text: it.text || "", status: st, status_label: lbl }});
            }});

            if (hasFail) failedPermits.add(pCode);
            if (hasUnchecked) uncheckedPermits.add(pCode);
            if (pCode && !existingCodes.has(pCode)) {{
                permitDefs.push({{
                    permit_code: pCode,
                    permit_id: `PTW-${{pCode.slice(0, 4)}}-${{dateCode}}`,
                    permit_name: pName,
                    conditions: `فحص بنود التصريح (${{itemsOut.length}} بنود)`,
                }});
                existingCodes.add(pCode);
            }}
            permitChecklists.push({{
                permit_code: pCode,
                permit_name: pName,
                has_failed_item: hasFail,
                has_unchecked_item: hasUnchecked,
                items: itemsOut,
            }});
        }});

        const complianceScore = totalEvaluated > 0 ? Math.round((safeCount / totalEvaluated) * 1000) / 10 : 100.0;
        const riskReductionPct = totalInitialRisk > 0 ? Math.round(((totalInitialRisk - totalActualRisk) / totalInitialRisk) * 1000) / 10 : 0.0;

        // SIMOPS المحلي + المخزن محلياً على الجهاز
        const simopsConflicts = [];
        if (hasHotWork && hasPainting) {{
            simopsConflicts.push({{
                conflict_id: "SIMOPS-01",
                severity: "CRITICAL",
                title: "تعارض حرج: أعمال ساخنة/لحام مع دهانات ومذيبات قابلة للاشتعال (10% LEL Hard Stop)",
                description: "لا يجوز اجتماع أعمال اللحام والقطع الساخنة مع أعمال الدهانات في نفس النطاق والوقت.",
                blocked_permits: ["HOT_WORK", "CHEMICAL"],
            }});
        }}
        if (hasHeightsCrane && hasGroundTraffic) {{
            simopsConflicts.push({{
                conflict_id: "SIMOPS-02",
                severity: "HIGH",
                title: "تداخل نطاق رأسي: أعمال أوناش وارتفاعات فوق حركة أفراد ومعدات",
                description: "يلزم عزل المنطقة السفلية بالكامل بشريط تحذيري وأقماع.",
                blocked_permits: [],
            }});
        }}

        const zoneCode = payload.zone_code || "ROOF-CHILLER-01";
        const zoneInfo = OFFLINE_DATA.zones.find(z => z.zone_code === zoneCode || z.zone_id === zoneCode) || OFFLINE_DATA.zones[0];
        const storedPermits = loadStoredPermits();
        const zoneActive = storedPermits.filter(p => p.zone_code === zoneInfo.zone_code && (p.status === "ACTIVE" || p.status === "PENDING_LOTO"));
        const requestedCodes = permitDefs.map(p => p.permit_code);

        zoneActive.forEach(ap => {{
            if (requestedCodes.includes("HOT_WORK") && (ap.permit_type === "CHEMICAL" || ap.permit_type === "CONFINED_SPACE")) {{
                simopsConflicts.push({{
                    conflict_id: "SIMOPS-DB-OFFLINE",
                    severity: "CRITICAL",
                    title: `تعارض منطقة (${{zoneInfo.zone_code}}): تصريح ${{ap.permit_id}} (${{ap.permit_type}}) نشط حالياً`,
                    description: "يمنع فتح تصريح عمل ساخن مع وجود دهانات/مذيبات أو مكان مغلق نشط في نفس المنطقة.",
                    blocked_permits: ["HOT_WORK"],
                }});
            }}
            if (requestedCodes.includes("CHEMICAL") && ap.permit_type === "HOT_WORK") {{
                simopsConflicts.push({{
                    conflict_id: "SIMOPS-DB-OFFLINE",
                    severity: "CRITICAL",
                    title: `تعارض منطقة (${{zoneInfo.zone_code}}): تصريح عمل ساخن ${{ap.permit_id}} نشط حالياً`,
                    description: "يمنع استخدام دهانات/مذيبات أثناء نشاط أعمال ساخنة في نفس المنطقة.",
                    blocked_permits: ["CHEMICAL"],
                }});
            }}
        }});

        // فحص أهلية العامل
        let workerComp = null;
        if (payload.worker_badge && payload.required_cert) {{
            const w = OFFLINE_DATA.workers.find(x => x.badge_qr_code === payload.worker_badge);
            if (!w) {{
                workerComp = {{
                    badge: payload.worker_badge,
                    worker_name: "غير مسجل",
                    required_cert: payload.required_cert,
                    is_competent: false,
                    message: `❌ مرفوض: الكود (${{payload.worker_badge}}) غير مسجل.`,
                }};
            }} else {{
                const expStr = (w.certifications || {{}})[payload.required_cert];
                if (!expStr) {{
                    workerComp = {{
                        badge: payload.worker_badge,
                        worker_name: w.full_name,
                        required_cert: payload.required_cert,
                        is_competent: false,
                        message: `❌ مرفوض: العامل ${{w.full_name}} لا يملك شهادة (${{payload.required_cert}}).`,
                    }};
                }} else {{
                    const expDate = new Date(expStr);
                    const isOk = expDate >= now;
                    workerComp = {{
                        badge: payload.worker_badge,
                        worker_name: w.full_name,
                        required_cert: payload.required_cert,
                        is_competent: isOk,
                        message: isOk
                            ? `✅ مؤهل: ${{w.full_name}} — شهادة (${{payload.required_cert}}) سارية.`
                            : `❌ مرفوض: شهادة (${{payload.required_cert}}) للعامل ${{w.full_name}} منتهية الصلاحية.`,
                    }};
                }}
            }}
        }}

        const hasCriticalSimops = simopsConflicts.some(c => c.severity === "CRITICAL");
        const compFailed = workerComp !== null && !workerComp.is_competent;

        let riskTier = "LOW_GREEN", isHardStop = false;
        let acceptanceStatus = "مقبول ومصرح بالعمل فوراً 🟢";
        let acceptanceNote = `نقاط الخطر الفعلية (${{totalActualRisk}}) تطابق الحد المقبول (${{acceptableMax}}) في النطاق الأخضر.`;
        let overallStatus = "مطابق ومستوفٍ للاشتراطات (آمن 🟢)";

        if (hasCriticalSimops || maxSingleRisk >= 15 || compFailed) {{
            riskTier = "CRITICAL_RED";
            isHardStop = true;
            acceptanceStatus = "غير مقبول — إيقاف إجباري (Hard Stop) 🔴";
            acceptanceNote = compFailed
                ? workerComp.message
                : (hasCriticalSimops ? "تم رصد تعارض أعمال متزامنة حرج (SIMOPS)." : `رصد خطر حرج (${{maxSingleRisk}}/25)؛ إيقاف إجباري حتى المعالجة.`);
            overallStatus = "غير مطابق — إيقاف إجباري يمنع إصدار التصريح (حظر 🔴)";
        }} else if (maxSingleRisk >= 10 || (acceptableMax > 0 && totalActualRisk > acceptableMax * 1.5)) {{
            riskTier = "HIGH_ORANGE";
            acceptanceStatus = "مرتفع — يتطلب موافقة مزدوجة (مشرف السلامة + مدير الموقع) 🟠";
            acceptanceNote = `أعلى درجة خطر (${{maxSingleRisk}}/25)؛ يتطلب استكمال التصاريح وموافقة مزدوجة.`;
            overallStatus = "خطر مرتفع — يتطلب اعتماداً مزدوجاً 🟠";
        }} else if (maxSingleRisk >= 5 || hazardCount > 0) {{
            riskTier = "MEDIUM_YELLOW";
            acceptanceStatus = "متوسط — يُسمح بالتصريح بشرط توثيق إجراءات التحكم 🟡";
            acceptanceNote = `نقاط الخطر الفعلية (${{totalActualRisk}}) مقابل الحد المقبول (${{acceptableMax}}).`;
            overallStatus = "مقبول مشروطاً بتوثيق تنفيذ إجراءات التحكم 🟡";
        }}

        const blockedBySimops = new Set();
        simopsConflicts.forEach(c => (c.blocked_permits || []).forEach(bp => blockedBySimops.add(bp)));

        const permitsRequired = permitDefs.map(p => {{
            const pCode = p.permit_code;
            const pFailed = failedPermits.has(pCode);
            const pUnchecked = uncheckedPermits.has(pCode);
            const pBlocked = isHardStop || blockedBySimops.has(pCode) || pFailed || pUnchecked;
            let pStatus = `نشط ومعتمد (${{permitDurationHours}} ساعات) 🟢`;
            let dbStatus = "ACTIVE";
            if (pFailed) {{
                pStatus = "موقوف — بند غير مستوفٍ بالتصريح 🔴";
                dbStatus = "SUSPENDED";
            }} else if (pUnchecked) {{
                pStatus = "معلق — بنود التصريح غير معلّمة ⚠️";
                dbStatus = "PENDING_APPROVAL";
            }} else if (pBlocked) {{
                pStatus = "موقوف / مرفوض (Hard Stop) 🔴";
                dbStatus = "SUSPENDED";
            }} else if (pCode === "LOTO") {{
                pStatus = "معلق حتى تسجيل قفل LOTO (PENDING_LOTO) 🔒";
                dbStatus = "PENDING_LOTO";
            }} else if (riskTier === "HIGH_ORANGE") {{
                pStatus = "معلق — يتطلب موافقة مزدوجة 🟠";
                dbStatus = "PENDING_APPROVAL";
            }}
            const permitUuid = uuid4();
            if (payload.persist !== false && (dbStatus === "ACTIVE" || dbStatus === "PENDING_LOTO")) {{
                storedPermits.unshift({{
                    permit_id: permitUuid,
                    permit_code: p.permit_id,
                    permit_type: pCode,
                    zone_id: zoneInfo.zone_id,
                    zone_code: zoneInfo.zone_code,
                    status: dbStatus,
                    fire_watch_minutes: pCode === "HOT_WORK" ? 60 : 0,
                    loto_locks: [],
                    created_at: now.toISOString(),
                }});
            }}
            return {{
                ...p,
                permit_uuid: permitUuid,
                is_blocked: pBlocked,
                status: pStatus,
                db_status: dbStatus,
                validity_hours: permitDurationHours,
            }};
        }});

        if (payload.persist !== false) {{
            saveStoredPermits(storedPermits.slice(0, 50));
        }}

        const resultObj = {{
            assessment_id: uuid4(),
            offline_mode: true,
            date_str: now.toISOString().slice(0, 16).replace("T", " "),
            contractor_name: payload.contractor_name || "AEC Cooling",
            client_company_name: payload.client_company_name || "الشركة المستضيفة / العميل",
            client_rep_name: payload.client_rep_name || "مسؤول المنشأة / العميل",
            site_name: payload.site_name || zoneInfo.zone_name,
            zone_code: zoneInfo.zone_code,
            inspector_name: payload.inspector_name || "مفتش السلامة",
            task_description: payload.task_description || "فحص سلامة ميداني",
            compliance_score: complianceScore,
            risk_reduction_pct: riskReductionPct,
            total_evaluated: totalEvaluated,
            safe_count: safeCount,
            hazard_count: hazardCount,
            total_initial_risk_points: totalInitialRisk,
            total_actual_risk_points: totalActualRisk,
            acceptable_max_points: acceptableMax,
            max_single_risk: maxSingleRisk,
            risk_tier: riskTier,
            is_hard_stop: isHardStop,
            acceptance_status: acceptanceStatus,
            acceptance_note: acceptanceNote,
            overall_status: overallStatus,
            action_items: actionItems,
            all_inspected_items: allItems,
            simops_conflicts: simopsConflicts,
            worker_competency: workerComp,
            permit_checklists: permitChecklists,
            permits_required: permitsRequired,
            sha256_stamp: "AEC-RA-" + new Date().toISOString().slice(0, 10).replace(/-/g, "") + "-" + Math.random().toString(16).slice(2, 6).toUpperCase(),
        }};
        window.__LAST_OFFLINE_EVAL__ = resultObj;
        return resultObj;
    }}

    function renderPrintableReport(evalData, payload) {{
        const container = document.getElementById("offline-print-report");
        if (!container) return;

        function esc(str) {{
            if (str === null || str === undefined) return "";
            return String(str)
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/"/g, "&quot;")
                .replace(/'/g, "&#39;");
        }}

        function renderSig(dataUrl) {{
            if (dataUrl && typeof dataUrl === "string" && /^data:image[/](png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(dataUrl.trim())) {{
                return `<img src="${{dataUrl.trim()}}" style="max-height:70px;border:1px solid #cbd5e1;" />`;
            }}
            return "<em>غير موقع</em>";
        }}

        const cSig = renderSig(payload.contractor_signature);
        const clSig = renderSig(payload.client_signature);

        const permitsHtml = (evalData.permits_required || []).map(p => {{
            const cleanPermitName = (p.permit_name || p.permit_code || '-').replace(/\\([A-Za-z\\s&]+\\)/g, '').trim();
            return `
            <tr>
                <td><span dir="ltr" style="display:inline-block; font-family:monospace;">${{esc(p.permit_id)}}</span></td>
                <td>${{esc(cleanPermitName)}}</td>
                <td>${{esc(p.status)}}</td>
                <td>${{esc(p.conditions)}}</td>
            </tr>
        `;
        }}).join("");

        const actionsHtml = (evalData.action_items || []).length === 0
            ? "<p style='margin:6px 0;font-size:12px;'>كافة اشتراطات السلامة مستوفاة.</p>"
            : `<table><thead><tr><th>البند</th><th>الخطر</th><th>الإجراء المطلوب</th><th>الدرجة</th></tr></thead><tbody>
                ${{evalData.action_items.map(a => `<tr><td>${{esc(a.question_text)}}</td><td>${{esc(a.hazard_desc)}}</td><td>${{esc(a.action)}}</td><td>${{esc(a.risk_score)}} من 25</td></tr>`).join("")}}
              </tbody></table>`;

        const inspectedHtml = (evalData.all_inspected_items || []).length === 0
            ? "<p style='margin:6px 0;font-size:12px;'>لا توجد بنود مفحوصة.</p>"
            : `<table><thead><tr><th>م</th><th>المحور</th><th>بند الفحص</th><th>نتيجة الفحص</th><th>الدرجة (من 25)</th><th>الإجراء</th></tr></thead><tbody>
                ${{evalData.all_inspected_items.map((it, idx) => `<tr><td style="text-align:center;">${{idx + 1}}</td><td>${{esc(it.module_name || "-")}}</td><td>${{esc(it.question_text || "-")}}</td><td style="text-align:center;">${{esc(it.status_label || (it.status === "safe" ? "مستوفٍ وآمن ✅" : (it.status === "hazard" ? "يوجد خطر ⚠️" : "لا ينطبق ⚪")))}}</td><td style="text-align:center;">${{esc(it.actual_score !== undefined ? it.actual_score : (it.status === "safe" ? 0 : (it.risk_score || 0)))}}</td><td>${{esc(it.action || (it.status === "safe" ? "مستوفٍ" : (it.status === "na" ? "غير مطلوب" : "-")))}}</td></tr>`).join("")}}
              </tbody></table>`;

        container.innerHTML = `
            <table style="width: 100%; border-collapse: collapse; table-layout: fixed; border-bottom: 2px solid #0f2942; padding-bottom: 8px; margin-bottom: 12px;">
                <tr>
                    <td style="width: 58%; text-align: right;">
                        <div style="font-size: 15px; font-weight: 800; color: #0f2942;">تقرير تقييم المخاطر الميداني وتصاريح العمل</div>
                        <div style="font-size: 10px; color: #475569;">إدارة السلامة والصحة المهنية (HSE Management)</div>
                    </td>
                    <td style="width: 42%; text-align: left;">
                        <div style="font-size: 17px; font-weight: 800; color: #0f4c81;">AEC Cooling</div>
                        <div style="font-size: 9.5px; color: #64748b;">أنظمة السلامة والتبريد الصناعي</div>
                    </td>
                </tr>
            </table>
            <p style="font-size:11px;color:#475569;margin:0 0 10px 0;">التاريخ: ${{esc(evalData.date_str)}} | رقم المرجع: ${{esc(evalData.sha256_stamp)}}</p>
            <table>
                <tr><th>الشركة المنفذة</th><td>${{esc(evalData.contractor_name)}}</td><th>الموقع / المنطقة</th><td>${{esc(evalData.site_name)}} (${{esc(evalData.zone_code)}})</td></tr>
                <tr><th>المفتش</th><td>${{esc(evalData.inspector_name)}}</td><th>العميل</th><td>${{esc(evalData.client_company_name)}} — ${{esc(evalData.client_rep_name)}}</td></tr>
                <tr><th>درجة الامتثال</th><td>%${{esc(evalData.compliance_score)}}</td><th>أعلى خطر / الحالة</th><td>${{esc(evalData.max_single_risk)}} من 25 — ${{esc(evalData.acceptance_status)}}</td></tr>
            </table>
            <h3>تصاريح العمل المرتبطة بالمهمة الميدانية</h3>
            <table><thead><tr><th>رقم التصريح</th><th>النوع</th><th>الحالة</th><th>الاشتراطات</th></tr></thead><tbody>${{permitsHtml}}</tbody></table>
            <h3>الإجراءات التصحيحية الفورية المطلوبة</h3>
            ${{actionsHtml}}
            <h3>سجل التفتيش الميداني الشامل لكافة بنود واشتراطات السلامة</h3>
            ${{inspectedHtml}}
            <table style="margin-top:16px;">
                <tr><th style="width:50%;">اعتماد وتوقيع المقاول المنفذ</th><th style="width:50%;">اعتماد وتوقيع ممثل العميل وإدارة السلامة</th></tr>
                <tr><td style="text-align:center;">${{cSig}}</td><td style="text-align:center;">${{clSig}}</td></tr>
            </table>
        `;
        window.print();
    }}

    const origFetch = window.fetch ? window.fetch.bind(window) : null;
    window.fetch = async function(url, options) {{
        const u = String(url || "");
        const opts = options || {{}};
        const method = (opts.method || "GET").toUpperCase();

        if (u === "/api/questions") return makeJsonResponse(OFFLINE_DATA.questions);
        if (u === "/api/permits") return makeJsonResponse(OFFLINE_DATA.permits);
        if (u === "/api/enterprise/zones") return makeJsonResponse({{ zones: OFFLINE_DATA.zones }});
        if (u === "/api/enterprise/workers") return makeJsonResponse({{ workers: OFFLINE_DATA.workers }});
        if (u === "/api/enterprise/permits") return makeJsonResponse({{ permits: loadStoredPermits() }});

        if (u === "/api/enterprise/permits/create" && method === "POST") {{
            const body = JSON.parse(opts.body || "{{}}");
            const permits = loadStoredPermits();
            const now = new Date();
            const pType = body.permit_type || "GENERAL_PTW";
            const pId = uuid4();
            const pNum = (body.permit_number || "").trim() || `PTW-${{pType.slice(0, 4).toUpperCase()}}-${{now.toISOString().slice(0, 10).replace(/-/g, "")}}-${{Math.random().toString(16).slice(2, 6).toUpperCase()}}`;
            const status = pType === "LOTO" ? "PENDING_LOTO" : "ACTIVE";
            permits.unshift({{
                permit_id: pId,
                permit_number: pNum,
                permit_code: pNum,
                permit_type: pType,
                zone_code: body.zone_code || "ROOF-CHILLER-01",
                status,
                loto_locks: [],
                created_at: now.toISOString(),
            }});
            saveStoredPermits(permits.slice(0, 50));
            return makeJsonResponse({{ permit_id: pId, permit_number: pNum, permit_type: pType, status }});
        }}

        if (u === "/api/enterprise/loto/lock" && method === "POST") {{
            const body = JSON.parse(opts.body || "{{}}");
            const permits = loadStoredPermits();
            const target = permits.find(p => p.permit_id === body.permit_id);
            if (!target) return makeJsonResponse({{ detail: "التصريح غير موجود" }}, 404);
            target.status = "ACTIVE";
            target.loto_locks = target.loto_locks || [];
            target.loto_locks.push({{
                equipment_tag: body.equipment_tag,
                padlock_serial: body.padlock_serial,
                energy_type: body.energy_type || "ELECTRICAL",
                locked_by: body.locked_by,
                unlocked: false,
            }});
            saveStoredPermits(permits);
            return makeJsonResponse({{ status: "ACTIVE", permit_id: target.permit_id }});
        }}

        if (u.startsWith("/api/enterprise/permits/") && u.endsWith("/close") && method === "POST") {{
            const pid = u.split("/")[4];
            const body = JSON.parse(opts.body || "{{}}");
            const permits = loadStoredPermits();
            const target = permits.find(p => p.permit_id === pid);
            if (!target) return makeJsonResponse({{ closed: false, message: "التصريح غير موجود" }});
            const hasLocks = (target.loto_locks || []).some(l => !l.unlocked);
            if (hasLocks && !body.unlock_all_loto) {{
                return makeJsonResponse({{ closed: false, message: "❌ ممنوع إغلاق التصريح قبل فك أقفال LOTO المسجلة." }});
            }}
            (target.loto_locks || []).forEach(l => {{ l.unlocked = true; }});
            target.status = "CLOSED";
            saveStoredPermits(permits);
            return makeJsonResponse({{ closed: true, message: "✅ تم إغلاق التصريح وفك أقفال LOTO." }});
        }}

        if (u === "/api/assessments" && method === "POST") {{
            const body = JSON.parse(opts.body || "{{}}");
            return makeJsonResponse(evaluateOfflineAssessment(body));
        }}

        if (u === "/api/assessments/export-pdf" && method === "POST") {{
            const body = JSON.parse(opts.body || "{{}}");
            const evalData = window.__LAST_OFFLINE_EVAL__ || evaluateOfflineAssessment(body);
            // If called from WhatsApp PDF file sharing pipeline, return 503 so getReportPdfBlob cleanly generates client-side PDF without triggering print
            const isShare = opts.headers && (opts.headers["X-Purpose"] === "share" || opts.headers["x-purpose"] === "share");
            if (isShare) {{
                return {{
                    ok: false,
                    status: 503,
                    statusText: "Offline client generation",
                    json: async () => ({{ error: "offline_client_generation" }}),
                    text: async () => "offline_client_generation",
                    blob: async () => new Blob([], {{ type: "application/json" }})
                }};
            }}
            renderPrintableReport(evalData, body);
            return makeJsonResponse({{ ok: true }});
        }}

        if (origFetch) return origFetch(url, options);
        return makeJsonResponse({{ detail: "Offline mode" }}, 404);
    }};

    document.addEventListener("DOMContentLoaded", () => {{
        const pdfBtn = document.getElementById("btn-download-pdf");
        if (pdfBtn) {{
            pdfBtn.textContent = "حفظ / طباعة التقرير (PDF)";
        }}
    }});
}})();
</script>
"""


def main():
    html = FRONTEND_HTML.read_text(encoding="utf-8")
    questions_data = json.loads(QUESTIONS_JSON.read_text(encoding="utf-8"))
    permits_data = json.loads(PERMITS_JSON.read_text(encoding="utf-8"))
    zones_data, workers_data = get_seed_data()

    offline_block = OFFLINE_PRINT_CSS + build_offline_script(
        questions_data, permits_data, zones_data, workers_data
    )

    # Inject before the first <script> in the HTML body
    marker = "<script>"
    if marker not in html:
        raise RuntimeError("Could not find <script> tag in frontend/index.html")
    idx = html.index(marker)
    out_html = html[:idx] + offline_block + "\n" + html[idx:]

    # Replace startup Promise.all(fetch(...)) with direct synchronous __OFFLINE_DATA__
    old_startup = """            const [qRes, pRes, zRes, wRes] = await Promise.all([
                fetch('/api/questions'),
                fetch('/api/permits'),
                fetch('/api/enterprise/zones'),
                fetch('/api/enterprise/workers')
            ]);
            questionBank = await qRes.json();
            permitsBank = await pRes.json();
            const zData = await zRes.json();
            const wData = await wRes.json();"""

    new_startup = """            questionBank = window.__OFFLINE_DATA__.questions;
            permitsBank = window.__OFFLINE_DATA__.permits;
            const zData = { zones: window.__OFFLINE_DATA__.zones };
            const wData = { workers: window.__OFFLINE_DATA__.workers };"""

    if old_startup not in out_html:
        raise RuntimeError("Could not find startup fetch block in frontend/index.html")
    out_html = out_html.replace(old_startup, new_startup, 1)

    # In offline mode, prevent the native blob download alert/error if browser print was used
    old_download = """            const blob = await res.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `AEC_Cooling_Report_${new Date().toISOString().slice(0, 10)}.pdf`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);"""

    new_download = """            if (window.__PRJ29_OFFLINE__) {
                return;
            }
            const blob = await res.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `AEC_Cooling_Report_${new Date().toISOString().slice(0, 10)}.pdf`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);"""

    # Inline vendor bundle html2pdf.bundle.min.js into offline build
    if VENDOR_BUNDLE.exists():
        vendor_code = VENDOR_BUNDLE.read_text(encoding="utf-8")
        inlined_vendor_tag = f"<script>\n/* Inlined html2pdf.bundle.min.js */\n{vendor_code}\n</script>"
        out_html = re.sub(
            r'<script\s+[^>]*src=["\']vendor/html2pdf\.bundle\.min\.js["\'][^>]*>\s*</script>',
            lambda _: inlined_vendor_tag,
            out_html,
        )
        out_html = re.sub(
            r'<script\s+id=["\']html2pdf-fallback["\']>[\s\S]*?<\/script>',
            '',
            out_html,
        )

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(out_html, encoding="utf-8")
    print(f"Generated {OUT_FILE} ({OUT_FILE.stat().st_size} bytes)")
    offline_index = ROOT / "offline" / "index.html"
    offline_index.write_text(out_html, encoding="utf-8")
    print(f"Generated {offline_index} ({offline_index.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
