# Zippto Night Owl

An analysis of Zippto's overnight delivery service to understand whether late-night orders are financially sustainable and how free delivery influences customer behavior.

## Key Findings

- 316,981 delivered orders after data cleaning.
- Night orders accounted for 16.89% of post-launch orders.
- Contribution margin per order: -₹21.52 at night vs ₹97.17 during the day.
- Hyderabad recorded the lowest night contribution margin at -₹52.14 per order.
- Free delivery increased night orders per assigned user by 14.85%, but the effect weakened over time.

## Business Recommendation

Continue a limited night delivery pilot in Bengaluru and Mumbai. Review store-level operating costs in Gurugram and Hyderabad before expanding the service. Reconsider the blanket free-delivery offer due to its negative impact on contribution margin.

## Analysis

- Data cleaning, duplicate detection and timezone standardization
- SQL-based analysis of 12 business questions
- City-wise unit economics and profitability
- A/B experiment analysis with confidence intervals
- Customer repeat behavior and four-week demand forecasting
- Interactive dashboard and data assistant

## Tech Stack

Python, Pandas, NumPy, SciPy, SQLite, Streamlit, JavaScript and GitHub.

## Project Deliverables

- [Business Analysis Report](report/zippto_night_owl_report.pdf)
- [CFO Decision Memo](report/cfo_memo.pdf)
- [Business Questions and Answers](outputs/answer_table.md)
- [SQL Queries](sql/questions.sql)
- [Data Quality Checks](outputs/data_quality.json)
- [Experiment Results](outputs/experiment_results.csv)

## Run Locally

Clone the repository and install the dependencies:

```bash
pip install -r requirements.txt
streamlit run app.py
```

To reproduce the complete analysis, extract the original challenge dataset into `data/raw/` and run:

```bash
python src/prepare.py
python src/analyze.py
python src/verify_answers.py
python src/build_dashboard.py
```

The original dataset and generated SQLite database are excluded from the repository. Processed analytical files are included for the dashboard.

## Validation and AI Usage

AI assistance was used during development and debugging. An initial city normalization step missed trailing spaces, which was identified through validation checks and corrected.

All 12 SQL answers were independently reconciled against the original dataset. Additional checks covered duplicate removal, cost allocation and dashboard calculations.

## Author

Vivek Verma | IIT Dhanbadlized fields agree verified the additional duplicates. Review the code and run the tests before presenting conclusions.
