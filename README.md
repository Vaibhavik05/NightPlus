<p align="center"><img src="assets/nightpulse_logo.png" width="260" alt="NightPulse logo"></p>

# NightPulse
**Understanding the Pulse of Night Commerce.** Are Zippto's midnight-to-4 AM deliveries making or losing money?

**Live dashboard:** _add your Streamlit link here_ · **Report:** [reports/final_report.pdf](reports/final_report.pdf) ·
**CFO memo:** [reports/cfo_memo.pdf](reports/cfo_memo.pdf) · **Answers:** [reports/answer_table.md](reports/answer_table.md)

## The answer
| | Night | Day |
|---|---|---|
| Contribution margin per order | **−₹21.52** | ₹97.17 |
| Average order value | ₹475.08 | ₹575.30 |
| On-time (15 min promise at night, 10 by day) | 80.31% | 66.58% |
| Refunds as % of GMV | 2.72% | 1.81% |

- Night loses ₹6.32 lakh in eight weeks. The order itself covers rider and packaging; the ₹2,300-a-night store cost does not get covered.
- Hyderabad (−₹52) and Gurugram (−₹51) are far worse than Mumbai (−₹9) and Bengaluru (−₹2).
- Free delivery raised night orders 14.9%, but the weekly lift faded from +37% to zero and margin per user fell.
- No measurable daytime habit: day orders moved +1.0% (not significant).

**Recommendation:** end blanket free night delivery, pilot fewer night stores, and pause cities that still lose money after four weeks.

## Dataset
Zippto Night Owl v1.1: 340,249 raw order rows, 42,000 customers, 28 stores, 4 cities, 3 Aug to 22 Nov 2026
([download](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip)).
Raw files are not committed. `data/processed/` holds the cleaned tables the app needs.

## Cleaning, in order
1. `...Z` timestamps (legacy POS) are UTC: add 5h30m. 2. Map 13 city spellings to 4. 3. Drop 917 test rows.
4. De-duplicate on `order_id` (3,702 rows). 5. Move refunds to their own table, linked to the original order and its time.
6. Set cancellations aside. Result: **316,981 delivered orders**. Details in `data/processed/data_quality_report.csv`.

## Margin definition
`net revenue = 22% × (GMV − discount) + delivery fee`
`contribution = net revenue − rider cost for that hour − ₹7 packaging − night store share`
Store share = ₹2,300 × night-enabled stores × nights since launch, pooled per city and night. Refunds are not deducted
(cost-sheet definition); the dashboard offers two stricter options.

## Run it
```bash
pip install -r requirements.txt
python scripts/get_data.py       # download raw data
python scripts/build_data.py     # clean it
python scripts/run_sql.py        # the 12 answers
python scripts/build_reports.py  # memo, report, visuals
streamlit run app.py
```
Tests: `pip install -r requirements-dev.txt && pytest -q`

## Put it online (free)
1. Create a **public** GitHub repository and push this folder.
2. On share.streamlit.io choose **Create app**, pick the repository, set the main file to `app.py`, and deploy.
3. Paste the link at the top of this file.

## Layout
`app.py` dashboard · `src/nightpulse/` cleaning, metrics, experiment, forecast, insights, assistant, UI ·
`sql/` the 12 queries · `notebooks/` walkthrough · `reports/` memo and report · `tests/` checks

**Stack:** Python, pandas, DuckDB, SciPy, statsmodels, Streamlit, Plotly, ReportLab.
AI use and verification: [AI_JUDGMENT.md](AI_JUDGMENT.md).
