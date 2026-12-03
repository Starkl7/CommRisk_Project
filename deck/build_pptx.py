"""Build deck/CommRisk_10D_Signal.pptx from the slide content (same text and figures as the HTML deck).
Run from the repo root: python deck/build_pptx.py"""
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "figures"
NAVY, TEAL, INK, GREY, CARD = (RGBColor.from_string(c) for c in ("0F1B2D", "5CC5CC", "1B2430", "4B5565", "F1F4F8"))
LIGHT_GREY = RGBColor.from_string("AEB8C7")
DCARD = RGBColor.from_string("18283D")
RED = RGBColor.from_string("C0392B")
FONT = "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, s, size=18, bold=False, color=INK, align=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    paras = s if isinstance(s, list) else [s]
    for i, p_ in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        r = p.add_run()
        r.text = p_.replace("p = ", "p\u00a0=\u00a0")
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
        r.font.color.rgb = color
    return tb


def bullets(slide, x, y, w, h, items, size=20, color=GREY):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, s_ in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", "285750")
        pPr.set("indent", "-285750")
        bu = pPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}buChar", {"char": "\u2022"})
        pPr.append(bu)
        r = p.add_run()
        r.text = s_.replace("p = ", "p\u00a0=\u00a0")
        r.font.size, r.font.name = Pt(size), FONT
        r.font.color.rgb = color


def base(eyebrow, title, dark=False, notes="", title_size=34, foot="Credit card trust 10-D signal"):
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY if dark else RGBColor(255, 255, 255)
    text(s, 0.7, 0.45, 12, 0.4, eyebrow.upper(), 13, True, TEAL)
    if title:
        text(s, 0.7, 0.85, 11.9, 1.2, title, title_size, True, RGBColor(255, 255, 255) if dark else INK)
    if eyebrow != "Financial Risk Management in Commercial Banks · NC State":
        text(s, 0.7, 7.0, 8, 0.3, foot, 11, False, LIGHT_GREY if dark else GREY)
    s.notes_slide.notes_text_frame.text = notes
    return s


def card(s, x, y, w, h, head, body, dark=False, stat=None, tag=None, tagcolor=TEAL, size=18):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = 0.05
    sh.fill.solid()
    sh.fill.fore_color.rgb = DCARD if dark else CARD
    sh.line.fill.background()
    yy = y + 0.25
    if tag:
        text(s, x + 0.25, yy, w - 0.5, 0.3, tag.upper(), 11, True, tagcolor)
        yy += 0.4
    if stat:
        text(s, x + 0.25, yy, w - 0.5, 0.9, stat, 38, True, TEAL)
        yy += 1.0
    if head:
        text(s, x + 0.25, yy, w - 0.5, 0.5, head, 20, True, RGBColor(255, 255, 255) if dark else INK)
        yy += 0.5
    text(s, x + 0.25, yy, w - 0.5, h - (yy - y) - 0.1, body, size, False, LIGHT_GREY if dark else GREY)


def pic(s, name, x, y, maxw, maxh, alt=""):
    w, h = Image.open(FIG / name).size
    sc = min(maxw / w, maxh / h)
    pc = s.shapes.add_picture(str(FIG / name), Inches(x), Inches(y), Inches(w * sc), Inches(h * sc))
    pc._element.nvPicPr.cNvPr.set("descr", alt or name)


def cards3(s, items, dark=False, y=2.5, h=3.4, size=18):
    for i, it in enumerate(items):
        card(s, 0.7 + i * 4.1, y, 3.9, h, dark=dark, size=size, **it)


# 1 cover
s = base("Financial Risk Management in Commercial Banks · NC State", "", dark=True,
         notes="Open with the question: card issuers publish loan performance every month inside their securitization trusts. We tested whether that is an early signal and whether equity already prices it.")
text(s, 0.7, 1.7, 11.5, 2.4, "Do credit card trust filings give an early read on credit risk?", 48, True, RGBColor(255, 255, 255))
text(s, 0.7, 4.2, 11, 1.2, "Monthly SEC 10-D servicer reports for five card issuers, Dec 2015 – Sep 2026: what they show, when they arrive, and whether the stock market prices them.", 20, False, LIGHT_GREY)
text(s, 0.7, 6.3, 11, 0.4, "Dhrubojeet Haldar · Subham Khinchi · Paras Gupta · Nov 18, 2026", 16, False, TEAL)

# 2 question
s = base("The question", "Card trusts report loan performance monthly, weeks before earnings",
         notes="Frame it as a signal study: data that arrives early, then whether equity already reflects it.")
cards3(s, [
    dict(head="What is filed", body="SEC Form 10-D, Exhibit 99: gross charge-offs, recoveries, 30/60/90+ day delinquencies, payment rate and yield for each securitization trust."),
    dict(head="When", body="About two weeks after month end. Earnings come roughly 3 weeks after quarter end."),
    dict(head="What we test", body="Do the filings give an early read on credit risk, and does the stock price them?")], h=2.7)

# 3 data
s = base("Data", "631 issuer-months from six trusts", dark=True,
         notes="Each issuer formats its report differently, which was the main cost of the project. Discover Dec 2020 was image-only and was transcribed from the image files. WFN published no statement Sep 2022 to May 2023.")
cards3(s, [
    dict(stat="631", head="", body="issuer-months, Dec 2015 – Sep 2026: Amex, Capital One, Discover, Synchrony (two trusts, summed), Bread Financial"),
    dict(stat="6", head="", body="trusts, five extractors behind a common schema, each tested against the report's own arithmetic"),
    dict(stat="126", head="", body="tests with hand-read expected values; each extractor re-parsed with a second implementation")], dark=True, y=2.8, h=3.0)

# 4 signal
s = base("The signal", "Charge-offs and delinquencies move together, and with the cycle",
         notes="Point out the 2020 dip then the 2022-23 normalization. Do not compare levels across issuers.")
pic(s, "fig1_credit_metrics.png", 0.7, 2.1, 11.9, 4.2, alt="Net charge-off rate and 30+ day delinquency by issuer, 2016 to 2026")
text(s, 0.7, 6.4, 11.9, 0.6, "Levels differ by issuer (definitions, private-label cards), so the study uses within-issuer changes. Shaded: 2020.", 13, False, GREY)

# 5 timing
s = base("Timing", "Filings are public a median of 67.5, 37.5 and 7 days before earnings",
         notes="The timing result is mechanical: the reports are public before earnings. Whether that is useful is the next two slides.")
pic(s, "fig2_timing.png", 0.7, 2.1, 6.6, 4.6, alt="Median days the trust report is public before earnings: 67.5, 37.5 and 7")
text(s, 7.7, 2.2, 5, 4, ["The first month of a quarter is public a median of 67.5 days before the earnings release, the second 37.5, the quarter-end month 7.",
                         "The quarter-end report lands 0–23 days before the release, so the whole quarter's credit picture is public before earnings.",
                         ], 17)
text(s, 7.7, 6.2, 5, 0.5, "Median over 206–211 reports per month-in-quarter; five issuers.", 12, False, GREY)

# 6 prices
s = base("Does the stock price it?", "No detectable price reaction around the filing",
         notes="Estimates are imprecise: with five issuers and 53–71 test months each we cannot rule out modest underpricing.")
pic(s, "fig3_event_windows.png", 0.7, 2.1, 7.4, 4.6, alt="Excess return per unit of stress before, at and after the filing and on earnings day; all intervals include zero")
text(s, 8.5, 2.2, 4.4, 4.5, ["Before filing: −0.61%", "At filing: +0.06%", "After filing: −0.37%", "Earnings day: −0.19%",
                             "None is significant. Every confidence interval includes zero, and the intervals are wide.",
                             "Per +1 unit of stress, 337 filings. Detectable effect about 1.5% per unit after the filing, 0.5% at filing."], 17)

# 7 surprise
s = base("Does it line up with earnings?", "Higher stress goes with worse EPS surprises",
         notes="Holm-adjusted p is 0.013 within a four-test family chosen after the fact; price scaling is the best of several scalings. Right panel: stress and surprises share a common 2020 swing, so issuer-specific information cannot be separated out.")
pic(s, "fig4_earnings_surprise.png", 0.7, 2.15, 11.9, 4.1, alt="EPS surprise against credit stress, and quarterly mean stress and surprise over time")
text(s, 0.7, 6.4, 11.9, 0.6, "−0.29% of price per unit of stress (p = 0.003, 114 events); highest-stress tercile misses consensus 44% of 143 issuer-quarters vs 22–30%.", 15, True)

# 8 survives
s = base("What holds up", "One result is significant, but not distinguishable from the common cycle",
         notes="About 80 further specifications were examined (scripts not included); everything beyond price-scaled surprise is exploratory. Percent-of-consensus surprise is distorted by near-zero EPS in Q2 2020.")
cards3(s, [
    dict(tag="Strongest", head="EPS surprise", body="−0.29% of price per unit of stress (p = 0.003). One sd ≈ 0.45% of price, about 52% of the average absolute surprise. Holm p = 0.013 in a four-test family."),
    dict(tag="Fragile", tagcolor=RED, head="Sensitivity checks", body="With quarter fixed effects: −0.23%, p = 0.15. 2020 alone: −1.38% (4 quarters). Excluding 2020: −0.22%, p = 0.046. Analyst revisions: not significant pooled; significant only in uncorrected post-hoc subsamples."),
    dict(tag="Not tested", tagcolor=GREY, head="Reported credit", body="No reported net charge-offs or provisions for these issuers in WRDS, so “leads reported credit” is untested.")], size=16, h=3.2)

# 9 limits
s = base("Limits and next steps", "Few issuers, partial trust coverage, no reported-credit data",
         notes="With this power we can only rule out effects larger than about 1.5% per unit of stress.")
text(s, 0.7, 2.3, 5.8, 0.5, "Limits", 22, True)
bullets(s, 0.7, 2.9, 5.8, 4, ["Five issuers, 53–71 test months each, one dominant episode (2020)",
                              "Trusts cover part of each book; Synchrony's two trusts hold $8B to $18B",
                              "Definitions differ by issuer; two Synchrony trusts with breaks in 2018 and 2023",
                              "CRSP ends Dec 2024; filing times unknown"], 20)
text(s, 7.0, 2.3, 5.6, 0.5, "Next", 22, True)
bullets(s, 7.0, 2.9, 5.6, 4, ["FFIEC call-report card charge-offs by issuing bank",
                              "Bond and ABS spreads as a pricing test",
                              "EDGAR acceptance timestamps for sharper event windows",
                              "Re-test as 2025+ quarters accrue (six so far, opposite sign, p = 0.49)"], 20)

# 10 takeaway
s = base("Takeaway", "Filings are public weeks before earnings and co-move with credit; we find no detectable market reaction.", dark=True,
         notes="Close with the summary: early data that moves with credit and earnings surprises; no detectable mispricing at this sample size.", title_size=30, foot="Code, notebook and writeup in the repo")
cards3(s, [
    dict(stat="67.5/37.5/7", head="", body="median days public before earnings"),
    dict(stat="p = 0.003", head="", body="stress vs EPS surprise, not separable from the common cycle"),
    dict(stat="~1.5%", head="", body="smallest after-filing price effect we could detect")], dark=True, y=3.3, h=2.6)

prs.core_properties.title = "Credit Card Trust 10-D Signal"
prs.core_properties.author = "Dhrubojeet Haldar, Subham Khinchi, Paras Gupta"
prs.core_properties.last_modified_by = "Project team"
out = ROOT / "deck" / "CommRisk_10D_Signal.pptx"
prs.save(out)
print("saved", out)
