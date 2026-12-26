"""CFO-ready summary and PDF for whatever is currently filtered."""
import io

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import config as C
from . import insights as I
from . import metrics as M
from .formatting import inr, inr2, num, pct

pdfmetrics.registerFont(TTFont("DejaVu", str(C.ASSETS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(C.ASSETS / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")

INK, ACCENT = colors.HexColor("#171E31"), colors.HexColor("#6D3FD9")
BODY = ParagraphStyle("body", fontName="DejaVu", fontSize=9, leading=12.5, textColor=INK, spaceAfter=3)
H1 = ParagraphStyle("h1", parent=BODY, fontName="DejaVu-Bold", fontSize=15, leading=19, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=BODY, fontName="DejaVu-Bold", fontSize=10.5, textColor=ACCENT, spaceBefore=7)


def table(rows, widths=None):
    t = Table([[Paragraph(str(c), BODY) for c in r] for r in rows], colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, 0), 1, ACCENT), ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#D5D9E4")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    return t


def document(story, margin=42) -> bytes:
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=34, bottomMargin=30,
                      title="NightPulse", author="NightPulse").build(story)
    return buf.getvalue()


def summary_rows(df: pd.DataFrame):
    night, day = df[df.is_night & df.since_launch], df[~df.is_night]
    cols = [("Selection", df), ("Night", night), ("Day", day)]
    ks = [M.kpis(d) for _, d in cols]
    rows = [["Metric", *[n for n, _ in cols]]]
    for label, key, fmt in [("Delivered orders", "orders", num), ("GMV", "gmv", inr), ("Net GMV", "net_gmv", inr),
                            ("AOV", "aov", inr2), ("Contribution / order", "margin", inr2),
                            ("Total contribution", "total_margin", inr), ("On-time", "on_time", pct),
                            ("Customer repeat rate", "repeat", pct), ("Refund rate", "refund_rate", lambda v: pct(v, 2))]:
        rows.append([label, *[fmt(k.get(key)) if k["orders"] else "n/a" for k in ks]])
    return rows


def scope_line(f: M.Filters) -> str:
    groups = ", ".join(C.GROUP_LABELS[g] for g in f.groups)
    weeks = f" · weeks {', '.join(map(str, f.weeks))}" if f.weeks else ""
    return (f"{f.start:%d %b %Y} to {f.end:%d %b %Y}{weeks} · {', '.join(f.cities)} · {', '.join(f.bands)} · "
            f"{groups} · {f.refund_mode}")


def cfo_summary(df: pd.DataFrame, f: M.Filters) -> str:
    if df.empty:
        return "No delivered orders match the current filters."
    night = df[df.is_night & df.since_launch]
    lines = [f"NightPulse summary: {scope_line(f)}", ""]
    k = M.kpis(df)
    lines.append(f"{num(k['orders'])} delivered orders, net GMV {inr(k['net_gmv'])}, contribution {inr2(k['margin'])} per order.")
    if len(night):
        n = M.kpis(night)
        lines.append(f"Night: {num(n['orders'])} orders at {inr2(n['margin'])} per order ({inr(n['total_margin'])} in total).")
        lines += [f"- {r.city}: {r.verdict}. {r.reason}" for r in I.decisions(df).itertuples()]
    else:
        lines.append("The selection has no night orders.")
    return "\n".join(lines)


def performance_pdf(df: pd.DataFrame, f: M.Filters) -> bytes:
    story = [Image(str(C.ASSETS / "nightpulse_mark.png"), width=48, height=44, hAlign="LEFT"),
             Paragraph("NightPulse business performance summary", H1), Paragraph(scope_line(f), BODY), Spacer(1, 8)]
    if df.empty:
        return document(story + [Paragraph("No delivered orders match the current filters.", BODY)])
    story.append(table(summary_rows(df), [150, 115, 115, 115]))
    d = I.decisions(df)
    if len(d):
        story += [Paragraph("Night decision by city", H2),
                  table([["City", "Verdict", "Why"], *d[["city", "verdict", "reason"]].values.tolist()], [80, 80, 350])]
        c = M.by(df[df.is_night & df.since_launch], "city")
        story += [Paragraph("Night unit economics per order", H2),
                  table([["City", "Orders", "Net revenue", "Rider", "Packaging", "Store", "Contribution"]] +
                        [[r.city, num(r.orders), inr2(r.net_revenue), inr2(r.rider_cost), inr2(r.packaging_cost),
                          inr2(r.store_cost), inr2(r.margin)] for r in c.itertuples()])]
    return document(story)
