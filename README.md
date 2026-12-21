# Zippto Night Owl

**India AI Open · Round 2 · Data Analyst (Gen AI) — Build**

Eight-week post-launch review of night delivery (28 September–22 November 2026). The analysis compares unit economics, customer repeat behavior and the randomized delivery-fee offer.

## Decision

Do not expand the overnight service or continue the blanket free-delivery offer without a revised experiment. Keep Bengaluru and Mumbai under a targeted, time-bound pilot; consolidate or pause the most loss-making store-nights in Gurugram and Hyderabad, after checking hour/store demand and operational feasibility.

## Reproduce

Python 3.10+ is recommended. Download the [challenge ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) from the original brief and extract the nine files into `data/raw/` (do not change the original files).

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python src/prepare.py
python src/analyze.py
python src/verify_answers.py
python src/build_dashboard.py
python -m unittest discover -s tests -v
node tests/test_dashboard.js  # optional: Node.js 20+ for frontend logic checks
streamlit run app.py
```

To rebuild the PDF after analysis, install `requirements-report.txt` and run `python src/make_report.py`.

SQLite is provided by Python, so there is no database server to configure. `prepare.py` builds the analytical database, `analyze.py` runs the answer queries and experiment analysis, and the dashboard reads the generated analysis files. The database and original files are not committed. The dashboard uses post-launch analytical fields only (no raw timestamp, order ID, rider ID or signup date; customer IDs remapped solely for repeat calculations).

## Deliverables

- `report/zippto_night_owl_report.pdf`: decision memo and analytical report.
- `report/cfo_memo.pdf`: one-page decision memo.
- `outputs/answer_table.csv` and `outputs/answer_table.md`: all 12 questions, answers and exact SQL.
- `sql/questions.sql`: runnable queries against `outputs/zippto.sqlite`.
- `outputs/data_quality.json`: cleaning counts and checks.
- `outputs/unit_economics.csv`: city/hour-band financial waterfall.
- `outputs/experiment_*.csv/json`, `outputs/novelty_test.json`: experiment estimates, balance and weekly change.
- `outputs/day_behavior.csv`, `outputs/forecast*.csv`: bonus analyses.
- `app.py`: Streamlit entry point for the dashboard, with city/band/week/group/store filters, drill-down and a bounded rule-based metric assistant.
- `dashboard/zippto_dashboard.html`: standalone interactive dashboard; open in a modern browser. Rebuild with `python src/build_dashboard.py`.
- `src/verify_answers.py`: independent raw-file verification of all 12 SQL answers; results are in `outputs/independent_verification.json`.
- `tests/test_dashboard.js`: dashboard integration checks using a DOM test double (Node.js 20+).
- `tests/test_reconciliation.py`: SQL/dashboard reconciliation, cost calendar and cleaning assertions.

## Key definitions and decisions

- Night is [00:00,04:00) IST, not UTC. Launch: 28 September 2026; last delivered order before 23 November 2026.
- Duplicate IDs are removed only after checking normalized timestamps, city and other business fields agree; refund IDs have a separate `-R` suffix and must not be confused with duplicates.
- Net GMV is positive delivered GMV less linked refund amounts. Primary CM follows the explicit cost-sheet formula: 22% × (GMV − discount) + fee − rider − packaging − fixed store-night cost. The alternative deducting 22% of refunds is shown separately; the source does not specify refund accounting in its revenue formula.
- Fixed night costs use a complete 16-store × 56-night calendar; even nights with no orders would enter band/city totals. The per-order allocation uses actual full store-night volume.
- Experiment metrics use all 42,000 assigned customers, including users with zero orders. Conversion is at least one night order; frequency is night orders per assigned customer. AOV and CM/order are ratios of totals, with user-level delta-method intervals. Mean effects use Welch intervals by user. Allocated fixed costs are descriptive, not an incremental causal cost; also report variable CM per assigned user.
- Time windows are equal eight-week periods. Day behavior by night-user status is observational; the forecast is short-history and policy-dependent.

## Deployment

Create a new public GitHub repository after the brief unlocks. Upload the contents of this project (exclude `data/raw/`, generated SQLite DB, caches and secrets). The portable dashboard data is included; confirm the challenge permits publication of its derived records. If not, keep those data private and configure a permitted data source before deployment.

On Streamlit Community Cloud, connect GitHub, select the repository and branch, and set the main file to `app.py`. Open the generated public URL and verify all dashboard tabs/filters. Use the GitHub PDF link for the report. The standalone file can also be opened locally for a full interactive preview. The independent raw-file verification passed all 12 questions; Python reconciliation and frontend-logic checks passed. A real-browser visual smoke test and the hosted Streamlit deployment must still be checked before submission. No URL is claimed here before deployment.

## AI review

AI assistance was used for implementation and checking. The initial city normalization omitted trimming whitespace; a non-null assertion caught the failure on trailing-space variants. The fix was to strip whitespace before canonical mapping. Initial exact-dedup-only logic also would have missed normalized duplicate IDs; grouping by order ID and asserting all normalized fields agree verified the additional duplicates. Review the code and run the tests before presenting conclusions.
