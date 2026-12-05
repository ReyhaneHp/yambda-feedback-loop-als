"""Build the 16-slide Big Data presentation for the Yambda project.

Run from this folder:
    python build_deck.py

The script reads the figures from the canonical project folder and writes
`slides.pptx` next to this file. Export to PDF with PowerPoint for a backup.

The deck is bilingual: Persian titles and narrative, English technical bullets
where mixing scripts would break the bidi order in PowerPoint.
"""
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
FIG = HERE.parent / "figures"
OUT = HERE / "slides.pptx"

# Palette
NAVY = RGBColor(0x14, 0x21, 0x3D)
TEAL = RGBColor(0x2A, 0x9D, 0x8F)
ORANGE = RGBColor(0xE7, 0x6F, 0x51)
GOLD = RGBColor(0xE9, 0xC4, 0x6A)
LIGHT = RGBColor(0xFB, 0xF8, 0xEE)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GRAY = RGBColor(0x6B, 0x70, 0x80)
PALE = RGBColor(0xEE, 0xE9, 0xDC)

FONT = "Tahoma"
SW, SH = 13.333, 7.5

prs = Presentation()
prs.slide_width = Inches(SW)
prs.slide_height = Inches(SH)
BLANK = prs.slide_layouts[6]


def set_bg(slide, color=LIGHT):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def rtl(p):
    p._p.get_or_add_pPr().set("rtl", "1")


def textbox(slide, text, left, top, width, height, size=20, color=NAVY,
            bold=False, align=PP_ALIGN.RIGHT, font=FONT, anchor=MSO_ANCHOR.TOP,
            ltr=False):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT if ltr else align
    if not ltr:
        rtl(p)
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    return box


def bullets(slide, items, left, top, width, height, size=19, color=NAVY,
            line_spacing=1.0, space_after=7, ltr=False):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    first = True
    for item in items:
        text, level = item if isinstance(item, tuple) else (item, 0)
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = PP_ALIGN.LEFT if ltr else PP_ALIGN.RIGHT
        if not ltr:
            rtl(p)
        p.level = level
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = ("•  " if level == 0 else "–  ") + text
        r.font.name = FONT
        r.font.size = Pt(size if level == 0 else size - 2)
        r.font.color.rgb = color
    return box


def card(slide, left, top, width, height, fill, title, body="", title_size=20,
         body_size=15, title_color=WHITE, body_color=WHITE,
         title_ltr=False, body_ltr=False):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top),
                                   Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    shape.adjustments[0] = 0.08
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.12)
    tf.margin_top = tf.margin_bottom = Inches(0.08)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    if not title_ltr:
        rtl(p)
    r = p.add_run()
    r.text = title
    r.font.name = FONT
    r.font.size = Pt(title_size)
    r.font.bold = True
    r.font.color.rgb = title_color
    if body:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        if not body_ltr:
            rtl(p2)
        p2.space_before = Pt(3)
        r2 = p2.add_run()
        r2.text = body
        r2.font.name = FONT
        r2.font.size = Pt(body_size)
        r2.font.color.rgb = body_color
    return shape


def number_card(slide, left, top, width, height, number, label, color, number_size=30):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top),
                                   Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.adjustments[0] = 0.08
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = number
    r.font.name = "Arial"
    r.font.size = Pt(number_size)
    r.font.bold = True
    r.font.color.rgb = WHITE
    if label:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        p2.space_before = Pt(2)
        rl = p2.add_run()
        rl.text = label
        rl.font.name = FONT
        rl.font.size = Pt(13)
        rl.font.color.rgb = WHITE
    return shape


def title(slide, text, kicker=None, color=NAVY):
    if kicker:
        textbox(slide, kicker, 0.55, 0.28, 12.2, 0.35, size=13, color=TEAL, bold=True)
    textbox(slide, text, 0.55, 0.62, 12.2, 0.9, size=30, color=color, bold=True)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(11.7), Inches(1.52),
                                  Inches(1.0), Inches(0.05))
    line.fill.solid()
    line.fill.fore_color.rgb = GOLD
    line.line.fill.background()


def footer(slide, n, section=""):
    textbox(slide, f"{n} / 16", 0.55, 7.05, 1.0, 0.25, size=11, color=GRAY,
            align=PP_ALIGN.LEFT, ltr=True)
    textbox(slide, section or "Yambda-50M · PySpark ALS", 4.2, 7.05, 8.5, 0.25,
            size=11, color=GRAY, align=PP_ALIGN.RIGHT, ltr=True)


def add_pic(slide, name, left, top, max_w, max_h, border=True):
    path = FIG / name
    with Image.open(path) as im:
        iw, ih = im.size
    scale = min(max_w / iw, max_h / ih)
    w, h = iw * scale, ih * scale
    x = left + (max_w - w) / 2
    y = top + (max_h - h) / 2
    if border:
        rect = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x - 0.03), Inches(y - 0.03),
                                      Inches(w + 0.06), Inches(h + 0.06))
        rect.fill.solid()
        rect.fill.fore_color.rgb = WHITE
        rect.line.color.rgb = PALE
        rect.line.width = Pt(1)
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def new_slide(bg=LIGHT):
    s = prs.slides.add_slide(BLANK)
    set_bg(s, bg)
    return s


# ---------------------------------------------------------------- slide 1
s = new_slide(NAVY)
bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(SH))
bar.fill.solid(); bar.fill.fore_color.rgb = GOLD; bar.line.fill.background()
textbox(s, "درس تحلیل کلان‌داده‌ها  ·  ۸ دی ۱۴۰۵", 0.9, 1.05, 11.8, 0.4,
        size=16, color=GOLD, bold=True)
textbox(s, "ممیزی و کاهش آلودگی حلقه‌ی بازخورد\nو سوگیری محبوبیت در سیستم‌های پیشنهاددهنده",
        0.9, 1.65, 11.8, 1.8, size=36, color=WHITE, bold=True)
textbox(s, "با PySpark ALS  ·  دیتاست Yambda-50M", 0.9, 3.55, 11.8, 0.5,
        size=22, color=GOLD)
textbox(s, "Auditing and Mitigating Feedback-Loop Contamination and Popularity Bias in Recommenders with PySpark ALS",
        0.9, 4.15, 11.8, 0.7, size=15, color=PALE, ltr=True)
textbox(s, "عرفان شفیعی مقدم   ·   ریحانه هادی‌پور", 0.9, 5.45, 11.8, 0.5,
        size=22, color=WHITE, bold=True)
textbox(s, "47.8M events  ·  10K users  ·  934K tracks  ·  301 days",
        0.9, 6.15, 11.8, 0.4, size=15, color=PALE, ltr=True)
notes(s, "شروع: معرفی پروژه در یک نفس. این پروژه درباره‌ی حلقه‌ی بازخورد در سیستم‌های پیشنهاددهنده است و با PySpark ALS روی Yambda-50M اجرا شده. تأکید کنید که داده‌ی واقعی و بزرگ است و کل خط لوله روی یک لپ‌تاپ ۱۶ گیگابایتی اجرا شده.")

# ---------------------------------------------------------------- slide 2
s = new_slide()
title(s, "حلقه‌ی بازخورد: مدل از رفتاری یاد می‌گیرد که خودش ساخته", "مفهوم اصلی")
steps = [("پیشنهاد", TEAL), ("گوش دادن", TEAL), ("ثبت در داده", ORANGE), ("آموزش مدل", NAVY)]
for i, (label, color) in enumerate(steps):
    left = 0.8 + (3 - i) * 3.05
    card(s, left, 1.85, 2.45, 1.05, color, label, title_size=19)
    if i < 3:
        textbox(s, "←", left - 0.55, 2.05, 0.5, 0.5, size=28, color=GOLD, bold=True,
                align=PP_ALIGN.CENTER)
card(s, 0.8, 3.35, 11.7, 1.15, GOLD,
     "Yambda: برای هر رویداد می‌دانیم کاربر خودش آهنگ را پیدا کرده یا از پیشنهاد آمده — is_organic",
     title_size=19, title_color=NAVY)
bullets(s, [
    "بدون این برچسب، آلودگی حلقه را فقط می‌توان شبیه‌سازی کرد.",
    "با این برچسب، می‌توان مستقیم اندازه گرفت: مصرف پیشنهادمحور در برابر مصرف ارگانیک.",
    "سؤال پروژه: آیا این حلقه سوگیری محبوبیت را تشدید می‌کند؟",
], 0.8, 4.9, 11.7, 1.5, size=18)
footer(s, 2)
notes(s, "حلقه را با یک مثال ساده توضیح دهید: سیستم آهنگ X را نشان می‌دهد، کاربر گوش می‌دهد، این گوش دادن در داده ثبت می‌شود، مدل بعدی یاد می‌گیرد X خوب است. تأکید کنید که Yambda این را قابل اندازه‌گیری می‌کند.")

# ---------------------------------------------------------------- slide 3
s = new_slide()
title(s, "سه سؤال پژوهش", "از ممیزی داده تا راه‌حل")
rq = [
    ("RQ1 — ممیزی داده", "آیا مصرف پیشنهادمحور از مصرف ارگانیک پرطرفدارتر است؟", TEAL),
    ("RQ2 — ممیزی مدل", "آیا آموزش فقط روی داده‌ی ارگانیک سوگیری را کم می‌کند؟", ORANGE),
    ("RQ3 — کاهش", "کدام راهکار سوگیری را با کمترین افت دقت کم می‌کند؟", NAVY),
]
for i, (head, body, color) in enumerate(rq):
    left = 0.7 + i * 4.05
    card(s, left, 2.0, 3.75, 2.5, color, head, body, title_size=19, body_size=16)
card(s, 0.7, 5.0, 11.95, 0.95, GOLD,
     "یک دیتاست · یک مدل · یک خط لوله؛ هر بار فقط یک چیز تغییر می‌کند.",
     title_size=20, title_color=NAVY)
footer(s, 3)
notes(s, "هر RQ را در یک جمله توضیح دهید. RQ1 داده را ممیزی می‌کند، RQ2 مدل را، RQ3 راه‌حل را. تأکید کنید که طراحی کنترل‌شده اجازه می‌دهد اثر حجم داده را از اثر نوع داده جدا کنیم.")

# ---------------------------------------------------------------- slide 4
s = new_slide()
title(s, "داده: Yambda-50M", "دیتاست · Yandex Music 2025")
for i, (num, lab, color) in enumerate([
    ("47.8M", "events", TEAL), ("10K", "users", TEAL),
    ("934K", "tracks", ORANGE), ("301", "days", NAVY),
]):
    number_card(s, 0.65 + i * 3.05, 1.85, 2.75, 1.25, num, lab, color)
bullets(s, [
    "48.3% of listens and 43.0% of likes are rec-driven.",
    "Listen+ = at least 50% played → 29.4M events (63% of listens).",
    "8.96M user–item pairs · 9,208 users · 628K tracks.",
    "Official GTS: 300 days train · 30-min gap · 1 day test.",
], 0.7, 3.55, 11.9, 2.2, size=18, ltr=True)
card(s, 0.7, 5.95, 11.9, 0.75, GOLD,
     "Raw data is not in git; the download script fetches it from Hugging Face. Check the dataset license.",
     title_size=15, title_color=NAVY, title_ltr=True)
footer(s, 4)
notes(s, "عددها را با تأکید روی مقیاس بگویید. نکته‌ی مهم: is_organic است. بگویید داده فقط مصرف را نشان می‌دهد، نه نمایش؛ این یک محدودیت مهم است.")

# ---------------------------------------------------------------- slide 5
s = new_slide()
title(s, "خط لوله: از ۴۷.۸ میلیون رویداد تا نتیجه", "PySpark")
flow = [("Ingest", "Parquet\n+ validation"), ("Split + pairs", "GTS · Listen+\ndislike removal"), ("ALS", "Full · dw_0.5\nOrganic · full_sub"), ("Evaluate", "NDCG · PopLift\nbootstrap"), ("Report", "Tables\n+ figures")]
for i, (head, body) in enumerate(flow):
    left = 0.45 + (4 - i) * 2.55
    card(s, left, 1.95, 2.2, 1.45, TEAL if i < 2 else ORANGE if i < 4 else NAVY, head, body,
         title_size=17, body_size=12, title_ltr=True, body_ltr=True)
    if i < 4:
        arrow = s.shapes.add_shape(MSO_SHAPE.LEFT_ARROW, Inches(left - 0.33), Inches(2.55),
                                   Inches(0.28), Inches(0.25))
        arrow.fill.solid()
        arrow.fill.fore_color.rgb = GOLD
        arrow.line.fill.background()
bullets(s, [
    "9 numbered scripts; each stage writes its output to disk, so runs are resumable.",
    "Pair weight: log1p(n_org + w · n_rec) — log prevents a few heavy users from dominating.",
    "Whole pipeline: 58 min · 122 GB shuffle · 0 spill.",
], 0.7, 3.9, 11.9, 1.9, size=18, ltr=True)
card(s, 0.7, 5.95, 11.9, 0.75, GOLD,
     "هدف: کامل‌ترین خط لوله‌ی ممکن با PySpark، نه فقط یک مدل در نوت‌بوک.",
     title_size=16, title_color=NAVY)
footer(s, 5)
notes(s, "خط لوله را از راست به چپ دنبال کنید. تأکید کنید که هر مرحله خروجی مستقل دارد و کل اجرا ۵۸ دقیقه است. این عدد برای درس Big Data مهم است.")

# ---------------------------------------------------------------- slide 6
s = new_slide()
title(s, "مهندسی Spark: shuffle را اندازه بگیر", "Big Data")
add_pic(s, "perf_stages.png", 7.55, 1.75, 5.25, 4.9)
bullets(s, [
    "PySpark 4.3.0 · local[4] · Java 17 · Python 3.12",
    "6 GB driver · 16 shuffle partitions · AQE / Kryo / Arrow",
    "ALS: numBlocks = 8×8 · checkpoint every 5 iterations",
    "Custom top-K: 16.8 s vs 61.9 s (3.7× faster)",
    "Heaviest stage: ALS rank 128 (~225 s, 9.7 GB shuffle)",
], 0.7, 1.9, 6.55, 2.8, size=17, ltr=True)
card(s, 0.7, 5.0, 6.55, 1.15, TEAL,
     "Zero spill · 122 GB shuffle · 47.8M rows on a 16 GB laptop",
     title_size=18, title_ltr=True)
footer(s, 6)
notes(s, "این اسلاید برای درس Big Data کلیدی است: فقط مدل نیست، مهندسی Spark هم هست. بگویید shuffle گران‌ترین عملیات است و ما آن را برای هر مرحله اندازه گرفتیم. روش top-K ما ۳.۷ برابر سریع‌تر از تابع آماده است.")

# ---------------------------------------------------------------- slide 7
s = new_slide()
title(s, "سناریوها: کنترل حجم، نه فقط حذف داده", "طراحی آزمایش")
scen = [
    ("Full", "all data\nw = 1", TEAL),
    ("dw_0.5", "rec data\nweight 0.5", TEAL),
    ("Organic", "organic only\nw = 0", ORANGE),
    ("full_sub", "random sample\nsame size as Organic", NAVY),
]
for i, (head, body, color) in enumerate(scen):
    left = 0.55 + i * 3.05
    card(s, left, 1.9, 2.75, 1.55, color, head, body, title_size=18, body_size=13,
         title_ltr=True, body_ltr=True)
bullets(s, [
    "60.7% of training pairs come only from recommendations; removing them halves the data.",
    "full_sub has the same volume as Organic but the mix of Full — the difference isolates data type.",
    "Re-rank: score′ = ŝ − λ · log(1 + pop) on Full's top-500.",
], 0.7, 4.0, 11.9, 1.8, size=18, ltr=True)
card(s, 0.7, 5.95, 11.9, 0.75, GOLD,
     "بدون کنترل هم‌حجم، نمی‌دانستیم کاهش سوگیری از داده‌ی پاک می‌آید یا از داده‌ی کمتر.",
     title_size=16, title_color=NAVY)
footer(s, 7)
notes(s, "این مهم‌ترین اسلاید طراحی است. تأکید کنید که full_sub کنترل حجم است. اگر حذف داده سوگیری را تغییر داد، باید بدانیم چقدر از آن به خاطر کم شدن حجم است و چقدر به خاطر نوع داده.")

# ---------------------------------------------------------------- slide 8
s = new_slide()
title(s, "معیارها: دقت، سوگیری، و عدم قطعیت", "ارزیابی")
card(s, 0.7, 1.85, 5.7, 1.35, TEAL, "دقت", "NDCG@10 · Recall@10/100 · Coverage@100", title_size=19, body_size=14, body_ltr=True)
card(s, 6.9, 1.85, 5.7, 1.35, ORANGE, "سوگیری", "PopLift · head share · Gini (saturated)", title_size=19, body_size=14, body_ltr=True)
card(s, 0.7, 3.45, 11.9, 1.15, GOLD,
     "PopLift = mean popularity(recommended) ÷ mean popularity(user history) − 1",
     title_size=17, title_color=NAVY, title_ltr=True)
bullets(s, [
    "Two modes: repeat (official) and novel (seen items masked).",
    "Three targets: all · organic · rec.",
    "Stats: paired bootstrap 1,000 · 3 seeds (42/43/44) · 4 hyper-parameter sets.",
], 0.7, 4.9, 11.9, 1.4, size=17, ltr=True)
textbox(s, "PopLift = 0 means recommendations are as popular as the user's own history; 1.66 means 2.66×.",
        0.7, 6.35, 11.9, 0.35, size=13, color=GRAY, ltr=True)
footer(s, 8)
notes(s, "توضیح دهید چرا PopLift را ساختیم: Gini اشباع می‌شود. دو حالت repeat و novel را توضیح دهید و بگویید تحلیل سوگیری روی novel است چون repeat بیشتر تکرار را می‌سنجد.")

# ---------------------------------------------------------------- slide 9
s = new_slide()
title(s, "بررسی سلامت: ۹۴٪ عدد مقاله", "آیا پیاده‌سازی درست است؟")
rows, cols = 4, 4
tbl_shape = s.shapes.add_table(rows, cols, Inches(0.7), Inches(1.9), Inches(7.1), Inches(2.4))
tbl = tbl_shape.table
tbl.columns[0].width = Inches(2.4)
tbl.columns[1].width = Inches(1.5)
tbl.columns[2].width = Inches(1.5)
tbl.columns[3].width = Inches(1.3)
data = [
    ("Model", "Ours", "Paper", "Ratio"),
    ("ALS Full (H1)", "0.0385", "0.0407", "94%"),
    ("MostPop", "0.0166", "0.0186", "89%"),
    ("Recency", "0.147", "—", "—"),
]
for r, row in enumerate(data):
    for c, val in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = val
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r == 0 else (WHITE if r % 2 else PALE)
        for p in cell.text_frame.paragraphs:
            p.alignment = PP_ALIGN.CENTER
            for run in p.runs:
                run.font.name = FONT
                run.font.size = Pt(16 if r == 0 else 15)
                run.font.bold = (r == 0)
                run.font.color.rgb = WHITE if r == 0 else NAVY
bullets(s, [
    "The ~10% gap is the same for ALS and MostPop → evaluation-set details, not the implementation.",
    "Recency is 3.8× ALS: the official protocol mostly rewards replay, not discovery.",
    "That is why the bias analysis uses novel mode.",
], 8.1, 1.9, 4.5, 3.2, size=16, ltr=True)
card(s, 0.7, 5.0, 11.9, 1.0, GOLD,
     "قبل از هر ادعایی، پیاده‌سازی را با عدد مقاله چک کردیم.",
     title_size=18, title_color=NAVY)
footer(s, 9)
notes(s, "این اسلاید اعتماد می‌سازد. بگویید NDCG ما ۹۴٪ مقاله است و MostPop هم ۸۹٪؛ چون هر دو به یک نسبت پایین‌ترند، مشکل از ALS نیست. Recency هم نشان می‌دهد پروتکل رسمی بیشتر تکرار را می‌سنجد.")

# ---------------------------------------------------------------- slide 10
s = new_slide()
title(s, "RQ1: داده شرور نیست", "نتیجه‌ی اول")
add_pic(s, "rq1_longtail.png", 0.55, 1.75, 4.9, 3.6)
add_pic(s, "rq1_decomposition.png", 5.55, 1.75, 7.2, 3.6)
bullets(s, [
    "Gini 0.911 (rec) vs 0.897 (organic) · head share 18.8% vs 21.3%.",
    "87% of the small gap is compositional: who uses recommendations, not what they listen to.",
    "Top-1000 Jaccard = 0.35: the two worlds consume different tracks.",
], 0.7, 5.45, 11.9, 1.35, size=17, ltr=True)
footer(s, 10)
notes(s, "نتیجه غیرشهودی است: مصرف پیشنهادمحور پرطرفدارتر نیست. اما بگویید که این به معنی سالم بودن کل سیستم نیست؛ RQ2 نشان می‌دهد مشکل جای دیگری است. تأکید کنید ۸۷٪ اثر ترکیبی است.")

# ---------------------------------------------------------------- slide 11
s = new_slide()
title(s, "RQ2: حجم داده دو سوم اثر است", "نتیجه‌ی دوم")
add_pic(s, "rq2_components.png", 6.7, 1.8, 6.1, 3.4)
bullets(s, [
    "Organic − Full: +0.30 PopLift [0.25, 0.35].",
    "Volume effect (full_sub − Full): +0.20 [0.18, 0.23] = 67%.",
    "Residual data-type effect: +0.10 [0.05, 0.15] = 33%.",
    "128 users without organic history add a separate +0.18 cold-start component.",
], 0.7, 1.9, 5.8, 3.6, size=17, ltr=True)
card(s, 0.7, 5.35, 5.8, 1.2, ORANGE,
     "حذف ساده‌ی داده‌ی پیشنهادمحور، سوگیری را بیشتر می‌کند — چون داده نصف می‌شود.",
     title_size=16)
footer(s, 11)
notes(s, "اینجا مهم‌ترین نتیجه‌ی RQ2 است: حذف داده‌ی پیشنهادمحور سوگیری را کم نمی‌کند، بیشتر می‌کند. دو سوم آن فقط اثر حجم است. یک سوم باقی‌مانده اثر نوع داده است. این را با کنترل full_sub نشان دادیم.")

# ---------------------------------------------------------------- slide 12
s = new_slide()
title(s, "RQ2: مدل چه چیزی یاد می‌گیرد؟", "نتیجه‌ی دوم — مکانیزم")
bullets(s, [
    "Organic model on organic targets: +35% NDCG [0.0017, 0.0081].",
    "On rec-driven targets: −39%.",
    "On all targets: −2% (not significant) — the two effects cancel.",
], 0.7, 1.8, 11.9, 1.4, size=18, ltr=True)
add_pic(s, "rq2_target_alignment.png", 0.55, 3.35, 12.2, 2.65)
textbox(s, "Full learns to imitate the previous recommender; the official evaluation rewards it.",
        0.7, 6.15, 11.9, 0.45, size=16, color=ORANGE, bold=True, ltr=True)
footer(s, 12)
notes(s, "این اسلاید مکانیزم را نشان می‌دهد: مدل organic سلیقه‌ی واقعی را بهتر می‌فهمد ولی رفتار سیستم قبلی را بدتر پیش‌بینی می‌کند. یعنی داده‌ی پیشنهادمحور مدل را به تقلید سیستم قبلی سوق می‌دهد. این همان «آلودگی» است، حتی اگر سوگیری محبوبیت را بالا نبرد.")

# ---------------------------------------------------------------- slide 13
s = new_slide()
title(s, "RQ3: یک re-rank ساده، بدون افت دقت", "نتیجه‌ی سوم")
add_pic(s, "test_frontier.png", 6.55, 1.75, 6.3, 3.6)
rows = [("λ", "NDCG", "PopLift", "Head", "Cov."),
        ("0", "0.0136", "1.66", "0.61", "0.047"),
        ("1", "0.0139", "1.09", "0.49", "0.061"),
        ("2", "0.0141", "0.53", "0.35", "0.074"),
        ("4", "0.0118", "−0.48", "0.08", "0.083")]
tbl = s.shapes.add_table(len(rows), 5, Inches(0.7), Inches(1.9), Inches(5.5), Inches(2.6)).table
for r, row in enumerate(rows):
    for c, val in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = val
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r == 0 else (GOLD if r == 2 else (WHITE if r % 2 else PALE))
        for p in cell.text_frame.paragraphs:
            p.alignment = PP_ALIGN.CENTER
            for run in p.runs:
                run.font.name = FONT
                run.font.size = Pt(14 if r else 15)
                run.font.bold = (r == 0 or r == 2)
                run.font.color.rgb = WHITE if r == 0 else NAVY
bullets(s, [
    "λ = 1: PopLift 1.66 → 1.09 · head 61% → 49% · coverage +30% · NDCG flat.",
    "λ = 2: PopLift 0.53 · head 35% · coverage 0.074 · NDCG slightly better.",
    "λ = 4: over-corrects; PopLift goes negative and NDCG drops.",
], 0.7, 4.9, 11.9, 1.4, size=17, ltr=True)
footer(s, 13)
notes(s, "این اسلاید راه‌حل است: بازرتبه‌بندی با جریمه‌ی محبوبیت. λ=1 سوگیری را یک‌سوم کم می‌کند بدون افت دقت. λ=2 هم جواب می‌دهد. λ=4 زیادی است. تأکید کنید که این یک راه‌حل پس‌پردازشی است و به آموزش دوباره نیاز ندارد.")

# ---------------------------------------------------------------- slide 14
s = new_slide()
title(s, "RQ3: ابرپارامتر هم اهرم است", "نتیجه‌ی سوم — گزینه‌ی دوم")
add_pic(s, "tuning_frontier.png", 6.4, 1.8, 6.4, 3.5)
bullets(s, [
    "H1 (α=1): NDCG 0.0136 · PopLift 1.66.",
    "H4 (α=10): NDCG 0.0133 · PopLift 0.92 — ~45% lower, almost the same accuracy.",
    "H3 (α=40): NDCG 0.0118 · PopLift 0.45 — much less bias, lower accuracy.",
    "Tuning only on NDCG selects H1, the more biased model.",
], 0.7, 1.9, 5.6, 3.6, size=17, ltr=True)
card(s, 0.7, 5.4, 5.6, 1.1, TEAL,
     "هدف تنظیم باید دوگانه باشد: دقت + سوگیری، نه فقط دقت.",
     title_size=17)
footer(s, 14)
notes(s, "این اسلاید درس مهمی برای Big Data/ML دارد: اگر فقط NDCG را بهینه کنید، مدل سوگیرتر را انتخاب می‌کنید. α بزرگ‌تر سوگیری را کم می‌کند ولی دقت را هم کمی پایین می‌آورد. H4 نقطه‌ی خوبی است.")

# ---------------------------------------------------------------- slide 15
s = new_slide()
title(s, "محدودیت‌ها و درس‌ها", "صداقت علمی")
# Left card
left = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.65), Inches(1.8), Inches(5.85), Inches(3.45))
left.fill.solid(); left.fill.fore_color.rgb = ORANGE; left.line.fill.background(); left.adjustments[0] = 0.06
textbox(s, "محدودیت‌ها", 0.9, 1.95, 5.35, 0.4, size=21, color=WHITE, bold=True)
bullets(s, [
    "One test day; results may vary on other days.",
    "No impression logs; findings are correlational, not causal.",
    "Offline evaluation; no A/B test.",
    "ALS only; deeper models may behave differently.",
    "Gini is saturated; we rely on PopLift and head share.",
], 0.9, 2.55, 5.35, 2.4, size=14, color=WHITE, ltr=True, space_after=4)
# Right card
right = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.8), Inches(1.8), Inches(5.85), Inches(3.45))
right.fill.solid(); right.fill.fore_color.rgb = TEAL; right.line.fill.background(); right.adjustments[0] = 0.06
textbox(s, "درس‌ها", 7.05, 1.95, 5.35, 0.4, size=21, color=WHITE, bold=True)
bullets(s, [
    "Data matters, but data volume matters too.",
    "The official evaluation can reward imitating the old system.",
    "A simple, cheap re-rank can be effective.",
    "In Spark, measure shuffle; it is the hidden cost.",
], 7.05, 2.55, 5.35, 2.4, size=14, color=WHITE, ltr=True, space_after=4)
card(s, 0.7, 5.5, 11.9, 0.8, GOLD,
     "نتایج همبستگی‌اند، نه علّی — ولی برای طراحی و ارزیابی سیستم واقعی جهت می‌دهند.",
     title_size=16, title_color=NAVY)
footer(s, 15)
notes(s, "محدودیت‌ها را صادقانه بگویید. تأکید کنید که این یک ارزیابی آفلاین است و بدون impression logs نمی‌توان علت را ثابت کرد. درس‌ها را به عمل گره بزنید: حجم داده، ارزیابی، re-rank، و Spark shuffle.")

# ---------------------------------------------------------------- slide 16
s = new_slide(NAVY)
bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(SH))
bar.fill.solid(); bar.fill.fore_color.rgb = GOLD; bar.line.fill.background()
textbox(s, "جمع‌بندی", 0.9, 0.8, 11.8, 0.8, size=34, color=WHITE, bold=True)
items = [
    ("1", "داده شرور نیست", "Rec-driven listening is not more popular; 87% of the gap is user composition.", GOLD),
    ("2", "خود ALS سوگیری را تقویت می‌کند", "Removing rec-driven data makes it worse; the data-type effect is real: +35% organic, −39% rec.", TEAL),
    ("3", "یک راه‌حل ارزان وجود دارد", "λ=1 cuts bias by 34%, raises coverage +30%, with no accuracy loss.", ORANGE),
]
for i, (num, head, body, color) in enumerate(items):
    top = 1.85 + i * 1.35
    number_card(s, 0.9, top, 0.9, 0.9, num, "", color, number_size=28)
    textbox(s, head, 2.05, top - 0.03, 10.6, 0.4, size=21, color=WHITE, bold=True)
    textbox(s, body, 2.05, top + 0.35, 10.6, 0.6, size=14, color=PALE, ltr=True)
textbox(s, "PySpark full 6  ·  6+ to 8 with an IEEE paper", 0.9, 6.1, 11.8, 0.4,
        size=17, color=GOLD, bold=True, ltr=True)
textbox(s, "Questions?", 0.9, 6.55, 11.8, 0.5, size=24, color=WHITE, bold=True, ltr=True)
footer(s, 16, "github.com/ReyhaneHp/yambda-feedback-loop-als")
notes(s, "جمع‌بندی سه‌گانه: داده شرور نیست، خود ALS سوگیری را تقویت می‌کند، و یک re-rank ساده جواب می‌دهد. در پایان بگویید پروژه ۶ از ۶ دوره را با PySpark پوشش می‌دهد و پتانسیل مقاله‌ی ۶ تا ۸ دارد. سپس دعوت به پرسش.")

prs.save(OUT)
print(f"wrote {OUT} ({len(prs.slides)} slides)")
