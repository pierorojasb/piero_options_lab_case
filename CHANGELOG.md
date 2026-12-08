# Changelog and Revision Note

## Repository Development History

**Initial Model (Module 4 baseline, retained in `original/original_model_v1.py`):**
European-style CRR lattice with no dividend yield, 100 steps, no early-exercise test, and analyst-target scenarios used as-is. On the ORCL inputs it values the Dec 17, 2027 $100 call at **$29.86**.

**Model Improvement (v2):**
CRR now (a) prices **American** exercise by comparing continuation and intrinsic value at every node, (b) includes a **continuous dividend yield** (2.05%) in the risk-neutral probability p* = (e^((r-q)dt) - d)/(u - d), (c) uses **500 steps** with convergence shown at 25/50/100/200/500, and (d) adds a no-arbitrage guard (d < e^((r-q)dt) < u), put-call parity and bound checks. Affected: the p* calculation, the lattice exercise logic, the reported CRR value (**$29.86 -> $28.56**, -$1.30), and the validation tests. The original v1 file is untouched so the change can be audited.
*(Edit this section to describe the improvement you actually made to your own earlier model if it differs. The assistant did not have your prior files.)*

**Module 5 Greeks Extension:**
Closed-form BSM Greeks (with dividend yield) as the primary method; central finite-difference validation on BSM, a European CRR lattice (diagnostic) and the American CRR lattice at three bump sizes each; delta-only, delta-gamma and multi-factor approximations versus full repricing (BSM and CRR) for stock-price moves and four combined shocks; exposure-scale and risk-grid tables; interactive Plotly dashboard (`docs/index.html`) with Greek curves, a days-to-expiry slider, current-Greeks table, approximation charts and convergence; per-share and per-contract reporting; and an integrated memo.

## Version log
| Version | Change | Output effect |
|---|---|---|
| v1 | European CRR, q=0, N=100 | $29.86 |
| v2 | American + dividend yield, N=500, extra checks | $28.56 |
| v2.1 (Module 5) | Greeks, validation, approximations, dashboard, memo | no change to value |

## Known limitations
- Option bid/ask/IV/volume/open interest were **not retrievable** from accessible sources; the notebook uses a synthetic placeholder quote (flagged `quote_status = PLACEHOLDER`). Replace in `data/company_inputs.csv` and re-run.
- The DCF is a reconstruction with disclosed assumptions, not the prior-assignment DCF. Use `dcf_override_per_share` to substitute yours.
- Risk-free rate uses the 2-year Treasury (4.863%) as a proxy for ~1.04 years.
- Analyst targets are pre-December-4 and sampled from public headlines (n=13), not a complete consensus set.
