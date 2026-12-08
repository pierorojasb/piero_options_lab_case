# Changelog

## v1: Initial model (original course notebook, untouched)
Course CRR lattice with American exercise and dividend yield, run on ORCL inputs. Value 28.1917 (valuation date 2026-12-08), p* 0.4920, all course validations pass. Saved in `original/`.

## v2: Model improvement
The course notebook already supports American exercise and q, so the improvement is in **validation and diagnostics**, added without editing any original test:
- Convergence measured under the selected (American) style; the template tests a European lattice only.
- Early-exercise comparison (American 28.19 vs European 28.16), American bounds, BSM benchmark (diff 0.012).
- Analyst-horizon alignment check and quote-status flag; CRR-implied volatility of the market midpoint.
Effect: the headline value is unchanged (28.19); what changed is that the conclusions are now tested and flagged.

## v3: Module 5 Greeks extension
Closed-form BSM Greeks, central finite-difference validation (BSM, European lattice, American lattice, three bumps each), one-factor shocks, delta-gamma and multi-factor approximations vs full repricing, exposure scale, risk grid, consolidated checks (all pass), Greek dashboard charts, integrated memo.

## v3.1: Real market quote
Replaced the synthetic bid/ask with the Yahoo Finance delayed quote for ORCL271217C00100000 (bid 25.60, ask 26.65, volume 108, OI 551, 2026-12-08 3:47 PM) and rolled the valuation date, spot ($97.18), maturity (374/365) and dividend yield to the same day.
