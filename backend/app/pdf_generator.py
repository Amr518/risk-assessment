import io
import base64
import textwrap
from pathlib import Path
from typing import Dict, Any
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, Image
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image as PILImage

FONT_REGULAR_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
]
FONT_BOLD_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
]

_font_registered = False


def _register_arabic_fonts():
    global _font_registered
    if _font_registered:
        return
    
    reg_path = next((p for p in FONT_REGULAR_PATHS if Path(p).exists()), None)
    bold_path = next((p for p in FONT_BOLD_PATHS if Path(p).exists()), None)
    
    if reg_path:
        pdfmetrics.registerFont(TTFont("Arabic-Regular", reg_path))
    if bold_path:
        pdfmetrics.registerFont(TTFont("Arabic-Bold", bold_path))
    else:
        pdfmetrics.registerFont(TTFont("Arabic-Bold", reg_path))
        
    _font_registered = True


def ar(text: str) -> str:
    """إعادة تشكيل وعكس النص العربي لسطر واحد"""
    if not text:
        return ""
    try:
        reshaped = arabic_reshaper.reshape(str(text))
        return get_display(reshaped)
    except Exception:
        return str(text)


def ar_wrap(text: str, width: int = 35) -> str:
    """
    تقسيم النص العربي الطويل إلى أسطر كاملة الكلمات أولاً
    ثم تشكيل وعكس كل سطر على حدة لمنع انقلاب الكلمات في تقارير PDF
    """
    if not text:
        return ""
    try:
        if len(text) <= width:
            return ar(text)
        lines = textwrap.wrap(str(text), width=width, break_long_words=False)
        shaped_lines = [get_display(arabic_reshaper.reshape(line)) for line in lines]
        return "<br/>".join(shaped_lines)
    except Exception:
        return ar(text)


# الحد الأقصى لأبعاد وحجم صور التوقيع لمنع هجمات Decompression Bomb و Image Explosion
MAX_SIG_DATA_URL_LEN = 2_000_000  # 2MB
MAX_SIG_RAW_BYTES = 1_500_000     # 1.5MB
MAX_SIG_DIMENSION = 2048          # Max width / height
MAX_SIG_PIXELS = 2_000_000        # Max total pixels (2 megapixels)


def _decode_signature_image(data_url: str):
    """تحويل التوقيع الإلكتروني (Base64 PNG) إلى صورة ReportLab آمنة ومسطحة على خلفية بيضاء مع تدقيق أمني ضد هجمات الإغراق والتفجير التضخيمي"""
    if not data_url or not isinstance(data_url, str):
        return None
    if len(data_url) > MAX_SIG_DATA_URL_LEN:
        return None
    if not data_url.startswith(("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")):
        return None

    try:
        b64_part = data_url.split("base64,", 1)[1]
        img_bytes = base64.b64decode(b64_part)
        if len(img_bytes) > MAX_SIG_RAW_BYTES:
            return None

        raw_buf = io.BytesIO(img_bytes)
        
        # حماية ضد قنابل ضغط الصور Decompression Bomb
        PILImage.MAX_IMAGE_PIXELS = MAX_SIG_PIXELS
        pil_img = PILImage.open(raw_buf)

        # التحقق من أبعاد الصورة وعدد البكسلات
        width, height = pil_img.size
        if width <= 0 or height <= 0 or width > MAX_SIG_DIMENSION or height > MAX_SIG_DIMENSION:
            return None
        if (width * height) > MAX_SIG_PIXELS:
            return None

        # Flatten transparency onto solid white RGB background
        if pil_img.mode in ("RGBA", "LA") or (pil_img.mode == "P" and "transparency" in pil_img.info):
            rgba_img = pil_img.convert("RGBA")
            bg = PILImage.new("RGB", rgba_img.size, (255, 255, 255))
            bg.paste(rgba_img, mask=rgba_img.split()[3])
            final_img = bg
        elif pil_img.mode != "RGB":
            final_img = pil_img.convert("RGB")
        else:
            final_img = pil_img

        out_buf = io.BytesIO()
        final_img.save(out_buf, format="PNG")
        out_buf.seek(0)
        img_obj = Image(out_buf, width=110, height=34)
        img_obj._fn = out_buf
        return img_obj
    except Exception:
        return None


def generate_pdf_report(eval_data: Dict[str, Any]) -> bytes:
    """توليد ملف PDF تنفيذي شامل لكافة بنود التفتيش والإجراءات التصحيحية"""
    _register_arabic_fonts()
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=25,
        leftMargin=25,
        topMargin=22,
        bottomMargin=22
    )

    title_style = ParagraphStyle(
        "ArTitle",
        fontName="Arabic-Bold",
        fontSize=15,
        leading=20,
        alignment=1, # Center
        textColor=colors.HexColor("#0f172a")
    )
    
    subtitle_style = ParagraphStyle(
        "ArSubtitle",
        fontName="Arabic-Regular",
        fontSize=9,
        leading=13,
        alignment=1,
        textColor=colors.HexColor("#475569")
    )

    section_heading = ParagraphStyle(
        "ArSectionHeading",
        fontName="Arabic-Bold",
        fontSize=10,
        leading=14,
        alignment=2, # Right
        textColor=colors.HexColor("#0f172a")
    )

    body_regular_rt = ParagraphStyle(
        "ArBodyRegularRt",
        fontName="Arabic-Regular",
        fontSize=8,
        leading=11,
        alignment=2, # Right
        textColor=colors.HexColor("#1e293b")
    )

    body_bold = ParagraphStyle(
        "ArBodyBoldRt",
        fontName="Arabic-Bold",
        fontSize=8.5,
        leading=12,
        alignment=2, # Right
        textColor=colors.HexColor("#0f172a")
    )

    cell_center = ParagraphStyle(
        "ArCellCenter",
        fontName="Arabic-Regular",
        fontSize=8,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#0f172a")
    )

    cell_header = ParagraphStyle(
        "ArCellHeader",
        fontName="Arabic-Bold",
        fontSize=8.5,
        leading=11,
        alignment=1,
        textColor=colors.white
    )

    cell_priority = ParagraphStyle(
        "ArPriority",
        fontName="Arabic-Bold",
        fontSize=8,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#dc2626")
    )

    status_safe_style = ParagraphStyle(
        "StatusSafe",
        fontName="Arabic-Bold",
        fontSize=8,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#16a34a")
    )

    status_hazard_style = ParagraphStyle(
        "StatusHazard",
        fontName="Arabic-Bold",
        fontSize=8,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#dc2626")
    )

    status_na_style = ParagraphStyle(
        "StatusNA",
        fontName="Arabic-Regular",
        fontSize=8,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#64748b")
    )

    elements = []

    # 1. الترويسة الرئيسية
    elements.append(Paragraph(ar("تقرير تقييم المخاطر وتصاريح العمل (RA / PTW)"), title_style))
    elements.append(Paragraph(ar("AEC Cooling — إدارة السلامة والصحة المهنية"), subtitle_style))
    elements.append(Spacer(1, 8))

    # 2. جدول بيانات الموقع والمقاول والعميل
    contractor = eval_data.get('contractor_name', 'AEC Cooling')
    client_company = eval_data.get('client_company_name', 'الشركة المستضيفة / العميل')
    client_rep = eval_data.get('client_rep_name', 'مسؤول المنشأة / العميل')
    inspector = eval_data.get('inspector_name', 'مفتش السلامة (AEC Cooling)')
    site = eval_data.get('site_name', 'الموقع الميداني')
    date_str = eval_data.get('date_str', '')
    task_desc = eval_data.get('task_description', '')

    meta_data = [
        [
            Paragraph(ar_wrap(f"الشركة المستضيفة / العميل: {client_company}", 35), body_regular_rt),
            Paragraph(ar_wrap(f"شركة المقاولات والتنفيذ: {contractor}", 35), body_bold)
        ],
        [
            Paragraph(ar_wrap(f"مسؤول الموقع / العميل: {client_rep}", 35), body_regular_rt),
            Paragraph(ar_wrap(f"فني / مفتش السلامة: {inspector}", 35), body_regular_rt)
        ],
        [
            Paragraph(ar_wrap(f"التاريخ والوقت: {date_str}", 35), body_regular_rt),
            Paragraph(ar_wrap(f"الموقع والمنشأة: {site}", 35), body_regular_rt)
        ],
        [
            Paragraph(ar_wrap(f"وصف المهمة التنفيذية: {task_desc}", 75), body_regular_rt),
            ""
        ]
    ]
    meta_table = Table(meta_data, colWidths=[270, 275])
    meta_table.setStyle(TableStyle([
        ('SPAN', (0, 3), (1, 3)),
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f8fafc")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#cbd5e1")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
        ('TOPPADDING', (0,0), (-1,-1), 3.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3.5),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 8))


    # 3. شريط مؤشر السلامة وتقييم نقط المخاطر (S x L)
    score = eval_data.get("compliance_score", 100.0)
    acceptance_status = eval_data.get("acceptance_status", eval_data.get("overall_status", ""))
    init_pts = eval_data.get("total_initial_risk_points", 0)
    actual_pts = eval_data.get("total_actual_risk_points", 0)
    acc_pts = eval_data.get("acceptable_max_points", 0)
    max_r = eval_data.get("max_single_risk", 0)

    if "غير مقبول" in acceptance_status or score < 70:
        score_bg = colors.HexColor("#fee2e2")
        score_border = colors.HexColor("#ef4444")
        score_txt_color = colors.HexColor("#b91c1c")
    elif "بشروط" in acceptance_status or score < 90:
        score_bg = colors.HexColor("#fef9c3")
        score_border = colors.HexColor("#eab308")
        score_txt_color = colors.HexColor("#854d0e")
    else:
        score_bg = colors.HexColor("#dcfce7")
        score_border = colors.HexColor("#22c55e")
        score_txt_color = colors.HexColor("#15803d")

    line1 = (
        f"قرار التصريح بالعمل: {acceptance_status} | مؤشر التوافق: %{score} "
        f"(مستوفٍ: {eval_data.get('safe_count', 0)} | مخاطر: {eval_data.get('hazard_count', 0)})"
    )
    line2 = (
        f"تجميع نقط الخطر (S x L): الفعلي = {actual_pts} نقطة | الحد المقبول = {acc_pts} نقطة "
        f"| المبدئي = {init_pts} نقطة | أعلى خطر فردي = {max_r}/25"
    )
    score_style = ParagraphStyle("ScoreTxt", fontName="Arabic-Bold", fontSize=8.5, leading=12, alignment=1, textColor=score_txt_color)
    score_sub_style = ParagraphStyle("ScoreSubTxt", fontName="Arabic-Regular", fontSize=8, leading=11, alignment=1, textColor=score_txt_color)
    score_table = Table(
        [
            [Paragraph(ar(line1), score_style)],
            [Paragraph(ar(line2), score_sub_style)]
        ],
        colWidths=[545]
    )
    score_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), score_bg),
        ('BOX', (0,0), (-1,-1), 1, score_border),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    elements.append(score_table)
    elements.append(Spacer(1, 10))

    # 4. جدول الإجراءات التصحيحية الفورية للمخاطر (Action Items)
    action_items = eval_data.get("action_items", [])
    if action_items:
        elements.append(Paragraph(ar("أولاً: خطة الإجراءات التصحيحية الفورية للمخاطر المرصودة:"), section_heading))
        elements.append(Spacer(1, 4))

        # ترتيب الأعمدة: الأولوية والدرجة | الإجراء | الخطر المرصود | المحور | م
        action_table_rows = [
            [
                Paragraph(ar("الأولوية والدرجة"), cell_header),
                Paragraph(ar("الإجراء التصحيحي الفوري المطلوب"), cell_header),
                Paragraph(ar("الخطر المرصود والمخالفة"), cell_header),
                Paragraph(ar("المحور / النشاط"), cell_header),
                Paragraph(ar("م"), cell_header)
            ]
        ]

        for idx, item in enumerate(action_items, 1):
            prio_color = cell_priority if "عاجل" in item.get("priority", "") else cell_center
            r_score = item.get("risk_score", "")
            prio_txt = f"{item.get('priority', '')} ({r_score} ن)" if r_score else item.get("priority", "")
            action_table_rows.append([
                Paragraph(ar(prio_txt), prio_color),
                Paragraph(ar_wrap(item.get("action", ""), width=32), body_regular_rt),
                Paragraph(ar_wrap(item.get("hazard_desc", ""), width=32), body_regular_rt),
                Paragraph(ar_wrap(item.get("module_name", ""), width=15), cell_center),
                Paragraph(str(idx), cell_center)
            ])

        act_table = Table(action_table_rows, colWidths=[85, 180, 180, 75, 25])
        act_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#7f1d1d")),
            ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e1")),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#b91c1c")),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
            ('LEFTPADDING', (0,0), (-1,-1), 4),
            ('RIGHTPADDING', (0,0), (-1,-1), 4),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#fef2f2")]),
        ]))
        elements.append(act_table)
        elements.append(Spacer(1, 10))

    # 5. جدول سجل التفتيش الميداني الشامل لكافة البنود (Full Inspection Checklist)
    all_items = eval_data.get("all_inspected_items", [])
    if all_items:
        elements.append(Paragraph(ar("ثانياً: سجل التفتيش الميداني الشامل لكافة اشتراطات السلامة المفحوصة:"), section_heading))
        elements.append(Spacer(1, 4))

        # الأعمدة: نقاط الخطر | نتيجة الفحص | بند الفحص | المحور | م
        full_table_rows = [
            [
                Paragraph(ar("الدرجة (S×L)"), cell_header),
                Paragraph(ar("نتيجة الفحص"), cell_header),
                Paragraph(ar("بند الفحص واشتراط السلامة المحدد"), cell_header),
                Paragraph(ar("المحور / التصنيف"), cell_header),
                Paragraph(ar("م"), cell_header)
            ]
        ]

        for idx, item in enumerate(all_items, 1):
            st = item.get("status")
            if st == "safe":
                st_style = status_safe_style
            elif st == "hazard":
                st_style = status_hazard_style
            else:
                st_style = status_na_style

            act_s = item.get("actual_score", 0)
            score_cell_txt = f"{act_s}" if st != "na" else "-"
            full_table_rows.append([
                Paragraph(score_cell_txt, st_style),
                Paragraph(ar(item.get("status_label", "")), st_style),
                Paragraph(ar_wrap(item.get("question_text", ""), width=44), body_regular_rt),
                Paragraph(ar_wrap(item.get("module_name", ""), width=16), cell_center),
                Paragraph(str(idx), cell_center)
            ])

        full_table = Table(full_table_rows, colWidths=[55, 85, 275, 105, 25], repeatRows=1)
        full_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#1e293b")),
            ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#64748b")),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 3.5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 3.5),
            ('LEFTPADDING', (0,0), (-1,-1), 4),
            ('RIGHTPADDING', (0,0), (-1,-1), 4),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
        ]))
        elements.append(full_table)
        elements.append(Spacer(1, 10))

    # 6. تصاريح العمل المرتبطة آلياً وكاشف تعارض الأعمال (Auto-PTW & SIMOPS)
    simops_conflicts = eval_data.get("simops_conflicts", [])
    if simops_conflicts:
        elements.append(Paragraph(ar("تنبيهات تعارض الأعمال المتزامنة (SIMOPS Alerts):"), section_heading))
        elements.append(Spacer(1, 4))
        for c in simops_conflicts:
            is_crit = c.get("severity") == "CRITICAL"
            c_bg = colors.HexColor("#fee2e2") if is_crit else colors.HexColor("#fef9c3")
            c_border = colors.HexColor("#dc2626") if is_crit else colors.HexColor("#eab308")
            c_text_color = colors.HexColor("#991b1b") if is_crit else colors.HexColor("#854d0e")
            c_style = ParagraphStyle("SimopsTxt", fontName="Arabic-Bold", fontSize=8, leading=11, alignment=2, textColor=c_text_color)
            c_box = Table([[Paragraph(ar_wrap(f"{c.get('title', '')} — {c.get('description', '')}", 85), c_style)]], colWidths=[545])
            c_box.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), c_bg),
                ('BOX', (0,0), (-1,-1), 1, c_border),
                ('TOPPADDING', (0,0), (-1,-1), 4),
                ('BOTTOMPADDING', (0,0), (-1,-1), 4),
                ('LEFTPADDING', (0,0), (-1,-1), 6),
                ('RIGHTPADDING', (0,0), (-1,-1), 6),
            ]))
            elements.append(c_box)
            elements.append(Spacer(1, 4))
        elements.append(Spacer(1, 6))

    permits_required = eval_data.get("permits_required", [])
    if permits_required:
        elements.append(Paragraph(ar("ثالثاً: تصاريح العمل المرتبطة آلياً وحالة الاعتماد (Auto-PTW):"), section_heading))
        elements.append(Spacer(1, 4))
        ptw_rows = [
            [
                Paragraph(ar("حالة التصريح"), cell_header),
                Paragraph(ar("اشتراطات الأمان والصلاحية"), cell_header),
                Paragraph(ar("نوع تصريح العمل"), cell_header),
                Paragraph(ar("الرقم المرجعي"), cell_header)
            ]
        ]
        for p in permits_required:
            p_blocked = p.get("is_blocked", False)
            p_style = status_hazard_style if p_blocked else status_safe_style
            ptw_rows.append([
                Paragraph(ar(p.get("status", "")), p_style),
                Paragraph(ar_wrap(p.get("conditions", ""), width=42), body_regular_rt),
                Paragraph(ar_wrap(p.get("permit_name", ""), width=24), body_bold),
                Paragraph(p.get("permit_id", ""), cell_center)
            ])
        ptw_table = Table(ptw_rows, colWidths=[105, 225, 130, 85], repeatRows=1)
        ptw_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#0f172a")),
            ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e1")),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#334155")),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
            ('LEFTPADDING', (0,0), (-1,-1), 4),
            ('RIGHTPADDING', (0,0), (-1,-1), 4),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
        ]))
        elements.append(ptw_table)
        elements.append(Spacer(1, 10))

    # 6.5 جدول بنود فحص تصاريح العمل التفصيلية (Permit Checklists)
    permit_checklists = eval_data.get("permit_checklists", [])
    if permit_checklists:
        elements.append(Paragraph(ar("رابعاً: سجل بنود فحص تصاريح العمل التفصيلية (Permit-to-Work Checklists):"), section_heading))
        elements.append(Spacer(1, 4))
        pc_rows = [
            [
                Paragraph(ar("الحالة"), cell_header),
                Paragraph(ar("بند التحقق داخل التصريح"), cell_header),
                Paragraph(ar("نوع التصريح"), cell_header),
                Paragraph(ar("م"), cell_header)
            ]
        ]
        pc_idx = 1
        for pc in permit_checklists:
            p_name = pc.get("permit_name", pc.get("permit_code", ""))
            for it in pc.get("items", []):
                st = it.get("status", "safe")
                st_style = status_safe_style if st == "safe" else (status_hazard_style if st == "hazard" else status_na_style)
                pc_rows.append([
                    Paragraph(ar(it.get("status_label", "")), st_style),
                    Paragraph(ar_wrap(it.get("text", ""), width=48), body_regular_rt),
                    Paragraph(ar_wrap(p_name, width=20), cell_center),
                    Paragraph(str(pc_idx), cell_center)
                ])
                pc_idx += 1

        if len(pc_rows) > 1:
            pc_table = Table(pc_rows, colWidths=[85, 310, 125, 25], repeatRows=1)
            pc_table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#1e3a8a")),
                ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e1")),
                ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#1e40af")),
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('TOPPADDING', (0,0), (-1,-1), 3.5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 3.5),
                ('LEFTPADDING', (0,0), (-1,-1), 4),
                ('RIGHTPADDING', (0,0), (-1,-1), 4),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor("#f8fafc")]),
            ]))
            elements.append(pc_table)
            elements.append(Spacer(1, 10))

    # 7. مربع الاعتماد والتوقيع المزدوج الإلكتروني أو اليدوي (المقاول والعميل)
    is_hard_stop = eval_data.get("is_hard_stop", False)
    client_sig_img = _decode_signature_image(eval_data.get("client_signature"))
    contractor_sig_img = _decode_signature_image(eval_data.get("contractor_signature"))

    client_sig_cell = client_sig_img if client_sig_img else Paragraph(ar("توقيع مسؤول العميل: ........................................"), body_regular_rt)
    contractor_sig_cell = contractor_sig_img if contractor_sig_img else Paragraph(ar("توقيع منفذ AEC Cooling: ........................................"), body_regular_rt)

    client_decision_txt = "موقوف: يُمنع التصريح بالبدء قبل إغلاق المخاطر (Hard Stop)" if is_hard_stop else "الاعتماد: يُصرح بالبدء في العمل بعد مراجعة اشتراطات الأمان"

    sig_data = [
        [
            Paragraph(ar_wrap(f"مسؤول المنشأة / العميل ({client_company})", 35), body_bold),
            Paragraph(ar_wrap(f"ممثل شركة المقاولات والتنفيذ ({contractor})", 35), body_bold)
        ],
        [
            Paragraph(ar_wrap(f"الاسم: {client_rep}", 35), body_regular_rt),
            Paragraph(ar_wrap(f"الاسم: {inspector}", 35), body_regular_rt)
        ],
        [
            Paragraph(ar(client_decision_txt), body_regular_rt),
            Paragraph(ar("الالتزام: تعهد بتطبيق وتوفير كافة مهمات وإجراءات السلامة"), body_regular_rt)
        ],
        [
            client_sig_cell,
            contractor_sig_cell
        ]
    ]
    sig_table = Table(sig_data, colWidths=[270, 275])
    sig_table.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor("#94a3b8")),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor("#e2e8f0")),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('ALIGN', (0,3), (-1,3), 'CENTER'),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    elements.append(KeepTogether(sig_table))

    audit_hash = eval_data.get("audit_hash")
    if audit_hash:
        elements.append(Spacer(1, 6))
        hash_style = ParagraphStyle("HashTxt", fontName="Arabic-Regular", fontSize=7, leading=9, alignment=1, textColor=colors.HexColor("#64748b"))
        elements.append(Paragraph(f"Audit Tamper-Proof SHA-256: {audit_hash}", hash_style))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
