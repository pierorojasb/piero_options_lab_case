# Valuation-to-Option Pricing and Greeks Lab: Oracle (ORCL)

Modules 4 and 5 integrated project. Educational analysis only, not investment advice.

**Selected option:** ORCL Dec 17, 2027 $100 call, American, multiplier 100. **Valuation date:** 2026-12-04 (spot $97.52).

## Repository map
| Path | Contents |
|---|---|
| `data/company_inputs.csv` | Company, valuation, option, rate, dividend, volatility and market inputs (decimal form: 4.5% = 0.045) |
| `data/analyst_targets.csv` | 13 dated individual analyst targets |
| `data/source_documentation.csv` | Source, date and method note for every input |
| `original/original_model_v1.py` | Original Module 4 CRR model, retained unchanged |
| `notebooks/valuation_option_lab.ipynb` | Executed notebook (source: `valuation_option_lab.py`, jupytext percent format) |
| `docs/index.html` | Interactive Plotly dashboard, rebuilt and deployed by GitHub Actions (Settings, Pages, Source: GitHub Actions) |
| `template_baseline/` | Original course template files, kept unchanged for audit |
| `outputs/` | CSV exports of every table (validation, approximations, checks, convergence, Greeks) |
| `MEMO.md` | 650-900 word integrated decision memo (also inside the notebook) |
| `CHANGELOG.md` | Initial model, improvement and Greeks extension |
| `AI_USE_DISCLOSURE.md` | AI-use disclosure |

## Reproduce
```
pip install -r requirements.txt
cd notebooks
jupyter nbconvert --to notebook --execute --inplace valuation_option_lab.ipynb
```
The notebook reads the CSVs, rebuilds every table, regenerates `docs/index.html`, `outputs/*` and `MEMO.md`. To use a real quote, fill `bid`, `ask`, `implied_vol_quote`, `volume`, `open_interest` in `company_inputs.csv`, set `quote_status` to `VERIFIED`, and re-run.

## Greek conventions
Delta $/$1 stock; gamma change in delta per $1; vega $ per 1 volatility point; theta $ per calendar day (annual/365); rho $ per 1 percentage point; per contract = per share x 100. Primary Greeks are closed-form BSM with continuous dividend yield; validation uses central finite differences on BSM and on the American CRR lattice (N=500/501 averaged).
