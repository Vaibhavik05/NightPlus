"""Look and feel: CSS, KPI cards and chart styling."""
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

NIGHT, DAY = "#8B5CF6", "#0891B2"          # validated as a colour-blind-safe pair on the card colour
GOOD, BAD, WARN, SOFT = "#34D399", "#FB7185", "#FBBF24", "#60A5FA"
BG, CARD, GRID, MUTED, TEXT = "#090D1B", "#171E31", "#27304A", "#9AA3BD", "#E8EBF5"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]) {{ font-family: 'Inter', sans-serif; }}
.stApp {{ background: radial-gradient(1200px 500px at 85% -10%, rgba(139,92,246,.14), transparent 60%), {BG}; }}
.block-container {{ padding-top: 2.2rem; max-width: 1440px; }}
.np-brand {{ font-size: 1.9rem; font-weight: 800; line-height: 1.15; }}
.np-brand span {{ background: linear-gradient(90deg,#A78BFA,#22D3EE); -webkit-background-clip: text; color: transparent; }}
.np-sub {{ color: {MUTED}; font-size: .9rem; margin: .1rem 0 .5rem; }}
.np-chip {{ display:inline-block; padding:.18rem .65rem; margin:0 .35rem .35rem 0; border:1px solid {GRID};
  border-radius:99px; font-size:.75rem; color:{MUTED}; background:{CARD}; }}
.np-chip.on {{ color:{TEXT}; border-color:{NIGHT}; }}
.np-kpi {{ background: linear-gradient(160deg,#1B2339,{CARD}); border:1px solid {GRID}; border-radius:16px;
  padding:1rem 1.05rem; min-height:150px; margin-bottom:.8rem; box-shadow:0 8px 24px rgba(0,0,0,.25);
  transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease; position:relative; }}
.np-kpi:hover {{ transform: translateY(-2px); border-color:{NIGHT}; box-shadow:0 10px 28px rgba(139,92,246,.18); }}
.np-kpi .label {{ color:{MUTED}; font-size:.78rem; font-weight:600; }}
.np-kpi .value {{ font-size:1.85rem; font-weight:700; margin:.15rem 0; white-space:nowrap; }}
.np-kpi .value.good {{ color:{GOOD}; }} .np-kpi .value.bad {{ color:{BAD}; }}
.np-kpi .note {{ color:{MUTED}; font-size:.74rem; line-height:1.35; }}
.np-kpi .delta {{ font-size:.76rem; font-weight:600; margin-bottom:.2rem; }}
.np-kpi .tip {{ position:absolute; top:.7rem; right:.8rem; color:{MUTED}; cursor:help; font-size:.8rem; }}
.np-card {{ background:{CARD}; border:1px solid {GRID}; border-left:4px solid {SOFT}; border-radius:14px;
  padding:.9rem 1.1rem; margin-bottom:.8rem; }}
.np-card.good {{ border-left-color:{GOOD}; }} .np-card.bad {{ border-left-color:{BAD}; }} .np-card.warn {{ border-left-color:{WARN}; }}
.np-card .tag {{ font-size:.72rem; font-weight:700; color:{MUTED}; }}
.np-card .title {{ font-weight:700; margin:.15rem 0 .25rem; }}
.np-card .body {{ font-size:.86rem; color:#C9CFE2; line-height:1.45; }}
.np-card .act {{ font-size:.82rem; margin-top:.35rem; color:#C4B5FD; }}
.np-read {{ color:#C9CFE2; font-size:.86rem; border-left:2px solid {NIGHT}; padding:.1rem 0 .1rem .7rem; margin:.1rem 0 1.2rem; }}
[data-testid="stSidebar"] {{ border-right:1px solid {GRID}; }}
[data-testid="stPopover"] button {{ white-space:nowrap; min-width:160px; }}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def kpi(col, label, value, note, tip, tone="", delta=None):
    """delta = (text, is_good) or None. Nothing is shown when there is no comparable period."""
    d = ""
    if delta:
        d = f'<div class="delta" style="color:{GOOD if delta[1] else BAD}">{html.escape(delta[0])}</div>'
    col.markdown(f'<div class="np-kpi"><span class="tip" title="{html.escape(tip)}">ⓘ</span>'
                 f'<div class="label">{label}</div><div class="value {tone}">{value}</div>{d}'
                 f'<div class="note">{note}</div></div>', unsafe_allow_html=True)


def card(tone, tag, title, body, action=None, where=st):
    act = f'<div class="act">→ {html.escape(action)}</div>' if action else ""
    where.markdown(f'<div class="np-card {tone}"><div class="tag">{html.escape(tag)}</div><div class="title">{html.escape(title)}</div>'
                   f'<div class="body">{html.escape(body)}</div>{act}</div>', unsafe_allow_html=True)


def read(text, where=st):
    where.markdown(f'<div class="np-read">{html.escape(text)}</div>', unsafe_allow_html=True)


def style(fig: go.Figure, title: str, height=340, x=None, y=None):
    fig.update_layout(
        template="plotly_dark", height=height, paper_bgcolor=CARD, plot_bgcolor=CARD,
        font=dict(family="Inter, sans-serif", color=TEXT, size=12),
        title=dict(text=title, x=0.01, xref="paper", font=dict(size=14)),
        margin=dict(l=12, r=16, t=64, b=12), bargap=0.35, barcornerradius=4,
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right", title_text=""),
        hoverlabel=dict(bgcolor="#0F1424", font_family="Inter"),
    )
    fig.update_xaxes(title_text=x, gridcolor=GRID, zerolinecolor=MUTED, automargin=True)
    fig.update_yaxes(title_text=y, gridcolor=GRID, zerolinecolor=MUTED, automargin=True)
    return fig


def chart(fig, data: pd.DataFrame = None, key: str = None, where=st):
    where.plotly_chart(fig, width="stretch", key=key, theme=None, config={
        "displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 2, "filename": key or "nightpulse_chart"},
        "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"],
    })
    if data is not None:
        with where.expander("View data"):
            st.dataframe(data, hide_index=True, width="stretch")


def empty(message="No data for this selection. Widen the filters or press Reset all filters."):
    st.info(message, icon=":material/filter_alt_off:")
