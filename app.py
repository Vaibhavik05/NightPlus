
"""NightPulse: Understanding the Pulse of Night Commerce.
Run: streamlit run app.py
"""

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))

from nightpulse import config as C  # noqa: E402
from nightpulse import metrics as M  # noqa: E402
from nightpulse import reporting, theme  # noqa: E402
from nightpulse.views import common, people, performance, system  # noqa: E402


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="NightPlus",
    page_icon=str(C.ASSETS / "nightpulse_mark.png"),
    layout="wide",
)

theme.inject()


# --------------------------------------------------
# LOAD CLEANED DATA
# --------------------------------------------------

@st.cache_data(show_spinner="Loading cleaned orders…")
def load():
    P = C.PROCESSED

    return common.Data(
        orders=pd.read_parquet(P / "orders_clean.parquet"),
        users=pd.read_parquet(P / "users.parquet"),
        cancelled=pd.read_parquet(P / "cancelled.parquet"),
        stores=pd.read_csv(P / "stores.csv"),
        audit=pd.read_csv(P / "data_quality_report.csv"),
        funnel=pd.read_csv(P / "cleaning_funnel.csv"),
        facts=json.loads((P / "facts.json").read_text()),
    )


if not (C.PROCESSED / "orders_clean.parquet").exists():
    st.error(
        "Cleaned data is missing. Run "
        "`python scripts/get_data.py` and "
        "`python scripts/build_data.py` first."
    )
    st.stop()

data = load()


# --------------------------------------------------
# NAVIGATION
# --------------------------------------------------

pages = [
    st.Page(
        performance.overview,
        title="Executive Overview",
        icon=":material/space_dashboard:",
        default=True,
    ),
    st.Page(
        performance.night_day,
        title="Night vs Day",
        icon=":material/dark_mode:",
        url_path="night-vs-day",
    ),
    st.Page(
        performance.cities,
        title="City Performance",
        icon=":material/location_city:",
        url_path="cities",
    ),
    st.Page(
        performance.economics,
        title="Unit Economics",
        icon=":material/payments:",
        url_path="unit-economics",
    ),
    st.Page(
        people.customers,
        title="Customer Intelligence",
        icon=":material/group:",
        url_path="customers",
    ),
    st.Page(
        people.experiment,
        title="Experiment Analysis",
        icon=":material/science:",
        url_path="experiment",
    ),
    st.Page(
        system.forecast,
        title="Demand Forecast",
        icon=":material/trending_up:",
        url_path="forecast",
    ),
    st.Page(
        system.quality,
        title="Data Quality",
        icon=":material/verified:",
        url_path="data-quality",
    ),
    st.Page(
        system.intelligence,
        title="AI Business Insights",
        icon=":material/auto_awesome:",
        url_path="insights",
    ),
    st.Page(
        system.ask,
        title="Ask NightPlus",
        icon=":material/forum:",
        url_path="ask",
    ),
]

st.logo(str(C.ASSETS / "nightpulse_mark.png"), size="large")

page = st.navigation(pages)


# --------------------------------------------------
# GLOBAL FILTERS
# --------------------------------------------------

LAST = data.orders.order_date.max()

PERIODS = {
    "Since launch (8 weeks)": (C.LAUNCH, LAST),
    "All 16 weeks": (C.DATA_START, LAST),
    "Before launch (8 weeks)": (
        C.DATA_START,
        C.LAUNCH - pd.Timedelta(days=1),
    ),
    "Custom dates": None,
}

DEFAULTS = {
    "period": "Since launch (8 weeks)",
    "dates": (C.LAUNCH.date(), LAST.date()),
    "cities": C.CITIES,
    "weeks": [],
    "bands": C.HOUR_BANDS,
    "groups": list(C.GROUP_LABELS),
    "refund_mode": "Cost-sheet definition",
}

for k, v in DEFAULTS.items():
    st.session_state.setdefault(
        k,
        list(v) if isinstance(v, list) else v,
    )


def reset():
    for k, v in DEFAULTS.items():
        st.session_state[k] = (
            list(v) if isinstance(v, list) else v
        )


with st.sidebar:

    st.markdown("**NightPlus Global Filters**")

    st.selectbox(
        "Period",
        list(PERIODS),
        key="period",
    )

    if st.session_state.period == "Custom dates":

        st.date_input(
            "Date range",
            key="dates",
            min_value=C.DATA_START.date(),
            max_value=LAST.date(),
        )

        picked = st.session_state.dates

        if picked and len(picked) == 2:
            start, end = (
                pd.Timestamp(picked[0]),
                pd.Timestamp(picked[-1]),
            )
        else:
            start, end = PERIODS["All 16 weeks"]

    else:
        start, end = PERIODS[st.session_state.period]

    st.multiselect(
        "City",
        C.CITIES,
        key="cities",
        placeholder="All cities",
    )

    st.multiselect(
        "Week",
        list(range(1, 17)),
        key="weeks",
        placeholder="All weeks in period",
        format_func=lambda w: (
            f"Week {w} · "
            f"{C.DATA_START + pd.Timedelta(weeks=w - 1):%d %b}"
        ),
    )

    st.multiselect(
        "Hour band",
        C.HOUR_BANDS,
        key="bands",
        placeholder="All hour bands",
        help=(
            "Night 00–04 · Morning 04–12 · "
            "Afternoon 12–18 · Evening 18–24 (IST)"
        ),
    )

    st.multiselect(
        "Experiment group",
        list(C.GROUP_LABELS),
        key="groups",
        format_func=C.GROUP_LABELS.get,
        placeholder="Both groups",
    )

    st.selectbox(
        "Margin definition",
        list(M.REFUND_MODES),
        key="refund_mode",
        help=(
            "The cost sheet ignores refunds. "
            "The other two options stress-test margin by charging them."
        ),
    )

    st.button(
        "Reset all filters",
        on_click=reset,
        width="stretch",
        icon=":material/restart_alt:",
    )

    st.caption("An empty box means everything is included.")


# --------------------------------------------------
# APPLY FILTERS
# --------------------------------------------------

ss = st.session_state

filters = M.Filters(
    start=start,
    end=end,
    cities=tuple(ss.cities or C.CITIES),
    weeks=tuple(sorted(ss.weeks)),
    bands=tuple(ss.bands or C.HOUR_BANDS),
    groups=tuple(ss.groups or C.GROUP_LABELS),
    refund_mode=ss.refund_mode,
)

df = M.apply(data.orders, filters)

common.set_context(data, filters, df)


# --------------------------------------------------
# HEADER
# --------------------------------------------------

changed = sum([
    ss.period != DEFAULTS["period"],
    len(filters.cities) != 4,
    bool(filters.weeks),
    len(filters.bands) != 4,
    len(filters.groups) != 2,
    filters.refund_mode != DEFAULTS["refund_mode"],
])

left, right = st.columns(
    [5, 1.2],
    vertical_alignment="center",
)

with left:

    st.markdown(
        """
        <div class="np-brand">
            Night<span>Plus</span>
        </div>
        <div class="np-sub">
            Understanding the Pulse of Night Commerce ·
            Zippto midnight delivery, settled with data
        </div>
        """,
        unsafe_allow_html=True,
    )

    chips = [
        (
            f"{filters.start:%d %b} – {filters.end:%d %b %Y}",
            True,
        ),
        (
            ", ".join(filters.cities)
            if len(filters.cities) < 4
            else "All cities",
            len(filters.cities) < 4,
        ),
        (
            ", ".join(filters.bands)
            if len(filters.bands) < 4
            else "All hours",
            len(filters.bands) < 4,
        ),
        (
            ", ".join(
                C.GROUP_LABELS[g]
                for g in filters.groups
            )
            if len(filters.groups) < 2
            else "Both groups",
            len(filters.groups) < 2,
        ),
    ]

    if filters.weeks:
        chips.append(
            (
                f"Weeks {', '.join(map(str, filters.weeks))}",
                True,
            )
        )

    if filters.refund_mode != DEFAULTS["refund_mode"]:
        chips.append((filters.refund_mode, True))

    chips.append(
        (
            f"{changed} filter(s) changed"
            if changed
            else "Default view",
            bool(changed),
        )
    )

    chips.append(
        (f"Data through {LAST:%d %b %Y}", False)
    )

    st.markdown(
        "".join(
            f'<span class="np-chip {"on" if on else ""}">'
            f"{t}</span>"
            for t, on in chips
        ),
        unsafe_allow_html=True,
    )


# --------------------------------------------------
# EXPORT REPORT - FIXED
# --------------------------------------------------

with right:

    with st.popover(
        "Export report",
        width="stretch",
        icon=":material/download:",
    ):

        # 1. CSV EXPORT
        # Generate actual CSV bytes before passing to Streamlit.

        csv_data = (
            df.drop(
                columns=["customer_id"],
                errors="ignore",
            )
            .to_csv(index=False)
            .encode("utf-8")
        )

        st.download_button(
            label="Filtered orders (CSV)",
            data=csv_data,
            file_name="nightplus_filtered_orders.csv",
            mime="text/csv",
            width="stretch",
            on_click="ignore",
        )

        # 2. PDF EXPORT
        # Generate the PDF report.

        pdf_data = reporting.performance_pdf(
            df,
            filters,
        )

        st.download_button(
            label="Performance summary (PDF)",
            data=pdf_data,
            file_name="nightplus_summary.pdf",
            mime="application/pdf",
            width="stretch",
            on_click="ignore",
        )

        # 3. CFO SUMMARY EXPORT

        cfo_data = reporting.cfo_summary(
            df,
            filters,
        )

        # Convert text output into bytes if required.

        if isinstance(cfo_data, str):
            cfo_data = cfo_data.encode("utf-8")

        st.download_button(
            label="CFO summary (text)",
            data=cfo_data,
            file_name="nightplus_cfo_summary.txt",
            mime="text/plain",
            width="stretch",
            on_click="ignore",
        )

        st.caption(
            "Exports use the filters above. "
            "Customer IDs are excluded from CSV exports. "
            "Chart images: use the camera icon on a chart."
        )


# --------------------------------------------------
# RUN SELECTED PAGE
# --------------------------------------------------

page.run()
