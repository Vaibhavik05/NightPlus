<p align="center"><img src="assets/nightpulse_logo.png" width="260" alt="NightPulse logo"></p>

<!-- # NightPulse
**Understanding the Pulse of Night Commerce.** Are Zippto's midnight-to-4 AM deliveries making or losing money?

**Live dashboard:** _add your Streamlit link here_ · **Report:** [reports/final_report.pdf](reports/final_report.pdf) ·
**CFO memo:** [reports/cfo_memo.pdf](reports/cfo_memo.pdf) · **Answers:** [reports/answer_table.md](reports/answer_table.md) -->

# NightPlus

### Understanding the Pulse of Night Commerce

**NightPlus** is a data-driven business intelligence project built for the Zippto Night Owl challenge. It examines whether midnight-to-4:00 AM grocery delivery creates sustainable business value by analysing demand, delivery performance, customer behaviour, unit economics and a free-delivery experiment.

The goal is not simply to report how many orders happen at night. NightPlus connects customer demand with the cost of serving those orders, then turns the analysis into practical recommendations for business decision-makers.

> **Core business question:** Are late-night orders creating sustainable customer and business value, or do the costs of serving them outweigh the revenue they generate?

---

## Project at a glance

- **Business:** Zippto, a 10-minute grocery delivery platform
- **Analysis window:** 16 weeks, including the eight-week period after the night-service launch
- **Night window:** 00:00–04:00 Indian Standard Time (IST)
- **Cities:** Bengaluru, Gurugram, Hyderabad and Mumbai
- **Dashboard:** Streamlit
- **Analysis:** Python, Pandas, statistical methods and SQL

## What the project does

### 1. Data quality and preparation

The project audits and prepares the source data before analysis. Key checks include:

- Duplicate order records and repeated order IDs
- Inconsistent city names and aliases
- Mixed UTC and IST timestamp formats
- Test orders and non-delivered transactions
- Refund records and their relationship to original orders
- Reconciliation of raw, excluded and retained records

### 2. Demand and delivery analysis

Explore order activity by hour, city and week. Compare night and daytime order patterns, average order value, delivery performance and refund behaviour.

### 3. Unit economics

Estimate contribution margin using the cost assumptions supplied with the challenge. The analysis considers merchandise gross margin, discounts, delivery fees, rider costs, packaging and night-store operating costs. Fixed store costs are included even for store-nights with no orders.

### 4. Customer behaviour

Examine night-customer repeat ordering, order frequency and daytime purchasing by customers who also order at night.

### 5. Free-delivery experiment

Compare the treatment and control groups using assigned users as the unit of analysis. Users with zero night orders remain in the denominator when calculating per-assigned-user outcomes. The analysis also examines weekly changes in the observed lift.

### 6. Business reporting

The project includes SQL/notebook-based analysis, a business report and a CFO-oriented summary of findings, risks and recommended actions.

### 7. NightPlus dashboard

The Streamlit dashboard provides an interactive interface for exploring the results through the following sections:

- Executive Overview
- Demand & Delivery
- City Performance
- Unit Economics
- Experiment Analysis
- Customer Intelligence
- Data Quality
- NightPlus Intelligence

The dashboard includes global filters for relevant business dimensions. The experiment analysis retains the assigned-user population so that users with no orders are not accidentally excluded from experiment denominators.

---

## Key findings

The following figures are from the current project analysis and should be interpreted using the definitions and limitations below.

| Finding | Result |
|---|---:|
| Cleaned delivered orders, full 16-week period | 316,981 |
| Night share of delivered orders, post-launch period | 16.89% |
| Night average order value | ₹475.08 |
| Day average order value | ₹575.30 |
| Night contribution margin per order | **-₹25.62** |
| Day contribution margin per order | **+₹94.88** |
| Night repeat rate | 85.72% |
| City with the most negative night contribution margin | Hyderabad |
| Relative lift in night orders per assigned user for free delivery | +14.85% |

**Headline interpretation:** Night delivery shows customer demand and repeat behaviour, but the current fully loaded night contribution margin is negative. The results therefore support optimising the operating model and evaluating targeted promotions before considering wider expansion.

These are contribution-margin findings based on the costs supplied in the challenge. They should not be described as full company profit.

---

## Technology stack

- **Python** – data processing and analysis
- **Pandas / NumPy** – data cleaning and transformation
- **SQL** – business-question queries
- **SciPy / Statsmodels** – statistical analysis, where applicable
- **Streamlit** – interactive dashboard
- **Plotly / Matplotlib** – data visualisation

The exact dependencies used by the application are listed in `requirements.txt`.

---

## Repository structure

```text
NightPlus/
├── app.py                  # Streamlit application entry point
├── requirements.txt        # Application dependencies
├── README.md               # Project documentation
├── AI_JUDGMENT.md          # AI assistance and validation notes
├── .gitignore              # Files excluded from Git
├── .streamlit/             # Streamlit configuration
├── assets/                 # Logo and visual assets
├── data/                   # Project data and data documentation
├── notebooks/              # Exploratory analysis notebooks
├── reports/                # Final report and CFO memo
├── scripts/                # Data preparation and utility scripts
├── sql/                    # SQL business questions and queries
├── src/                    # Reusable analysis and application modules
├── tests/                  # Validation and test files
└── visuals/                # Supporting charts and visual outputs
```

Folder contents may vary by project version. Refer to the files present in this repository for the current implementation.

---

## Run locally

### Prerequisites

- Python 3.10 or later (use the version supported by the dependencies in `requirements.txt`)
- Git
- VS Code or another Python editor

### 1. Clone the repository

```bash
git clone https://github.com/Vaibhavik05/NightPlus.git
cd NightPlus
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Launch the dashboard

```bash
python -m streamlit run app.py
```

Streamlit will print a local URL in the terminal, usually `http://localhost:8501`.

> **Data requirement:** The application expects the processed data files and supporting assets at the paths configured in the project. Check the data instructions and configuration in the repository if the dashboard reports that a required file is missing. Do not commit restricted source data or private customer information to a public repository.

---

## Methodology notes

- Night orders are defined using the local IST time window from 00:00 up to, but not including, 04:00. All other hours are treated as daytime.
- The night-service launch date is 28 September 2026.
- Legacy POS timestamps marked with `Z` are interpreted as UTC and converted to IST before hour-band classification and duplicate checks. App timestamps are treated according to the source's local-time convention.
- Duplicate order IDs are checked against transaction fields and timestamp equivalence before deduplication.
- Refund transactions are linked to their original orders and are not counted as additional delivered orders.
- City aliases are standardised to Bengaluru, Mumbai, Gurugram and Hyderabad.
- The contribution-margin calculation follows the supplied challenge cost sheet. It includes the supplied merchandise margin, discounts, delivery-fee revenue, rider costs, packaging and night-store costs.
- Night-store fixed costs include zero-order store-nights. Excluding these nights would understate the cost of operating the service.
- Experiment comparisons use assigned users as the randomisation unit. Users who place no night orders remain in the assigned-user denominator.

For detailed definitions and assumptions, consult the methodology notes, data dictionary, SQL queries and analysis notebooks included in the repository.

---

## Limitations and responsible interpretation

- Contribution margin is not the same as net income or total company profit. Costs not supplied in the challenge are not included.
- A higher order frequency does not automatically mean a promotion is profitable. Incremental demand must be evaluated alongside the cost of discounts and fulfilment.
- Repeat-order analysis is descriptive and does not by itself establish that night delivery caused customer loyalty.
- Experiment metrics should be interpreted with their uncertainty, randomisation checks and observation period in mind. A reported relative lift is not the same as a percentage-point change in conversion.
- Any forecast based on a short historical period is directional and should not be treated as a guaranteed prediction.
- Dashboard filters and metric definitions should be checked before comparing values from different time periods or populations.

---

## AI usage and validation

Generative AI tools were used as development assistance for tasks such as exploring analytical approaches, drafting and reviewing code, improving dashboard usability and communicating findings.

AI-generated suggestions were treated as suggestions rather than verified facts. Important outputs were checked against the source data, business definitions and calculation logic. The `AI_JUDGMENT.md` file documents the role of AI and the validation approach used in this project.

---

## Project deliverables

- **Source code and dashboard:** this repository
- **SQL / notebooks:** `sql/` and `notebooks/`
- **Business report and CFO memo:** `reports/`
- **AI usage and validation notes:** `AI_JUDGMENT.md`
- **Interactive dashboard:** [Add your public Streamlit URL here after deployment]

---

## Author

**Vaibhavi Khilare**  
Data Analytics | Artificial Intelligence & Data Science

---

*NightPlus — Don't just measure night-time orders. Understand the economics behind them.*
