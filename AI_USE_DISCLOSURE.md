# AI-Use Disclosure

**Tool:** Claude (Anthropic), used as a coding and research assistant.

**How it was used:** Searched public web pages for the stock price, analyst targets, Treasury yields, volatility context and FY26 financials; wrote the Python notebook, Greek formulas, finite-difference validation, Plotly dashboard and draft memo; ran the notebook.

**How the output was verified:** Notebook executes top to bottom without errors; analytic Greeks match central finite differences on the same formula to under 0.03%; a European CRR lattice reproduces the analytic Greeks, isolating the American-lattice rho gap as early-exercise optionality; put-call parity and bound checks pass; memo numbers are generated from model variables, not typed.

**Not verified / limitations disclosed:** option bid/ask/IV/volume/OI (not retrievable; placeholder used), the 1-year risk-free rate (2-year proxy), diluted share count (1.5% dilution assumed), DCF assumptions (reconstruction), analyst-target dates inferred from headline pages.

**What the student must do before submitting:** replace the placeholder quote with real IBKR data, confirm the contract is listed, substitute or defend the DCF assumptions, edit the improvement description to match your own prior model, and rewrite the memo in your own words after reviewing the numbers.
