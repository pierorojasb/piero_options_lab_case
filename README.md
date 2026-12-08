# Valuation-to-Option Pricing and Greeks Lab: Oracle (ORCL)

Student: Piero Rojas (Saint Leo University). Contract: ORCL Dec 17, 2027 $100 American call (multiplier 100). Valuation date 2026-12-04, spot $97.52.

## How it is built
- `valuation_option_lab.ipynb` = the **unchanged course notebook** (cells 0-16, original validation assertions intact) + **Part II** (model improvement, Greeks, finite-difference validation, approximations, checks, memo).
- `original/` keeps the pristine template notebook and its ORCL results (`initial_model_results.json`) for the before/after comparison.
- `data/` holds the three required CSVs in the course schema (`company_inputs.csv`, `analyst_targets.csv`, `source_documentation.csv`) plus `dcf_assumptions.csv`.
- The notebook writes `docs/model_results.json`; `docs/index.html` renders it with Plotly (valuation layer + Greek charts).
- `scripts/build_notebook.py` rebuilds the notebook from the template plus `scripts/module5_extension.py`.
- GitHub Actions executes the notebook and deploys `docs/` to Pages (Settings > Pages > Source: GitHub Actions).
- `MEMO.md` is the 650-900 word memo (also inside the notebook); `CHANGELOG.md`, `AI_USE_DISCLOSURE.md`, `SUBMISSION.md` document the work.

## Known data limitations (read before submitting)
- **Option bid/ask is a synthetic placeholder** (`quote_status = PLACEHOLDER`); replace with real quotes and set `quote_status = VERIFIED`.
- DCF is a documented reconstruction (`data/dcf_assumptions.csv`), not an official prior-assignment figure.
- Risk-free rate is the 2-year Treasury as a proxy; volatility 75% is a judgment input; analyst targets are headline-sourced.
- The model does not label the option over- or under-priced.
