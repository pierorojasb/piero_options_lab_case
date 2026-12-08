# Changelog

## v1: Initial model (original course notebook, untouched)
Course CRR lattice with American exercise and dividend yield, run on ORCL inputs. Value 28.5610, p* 0.4923, all course validations pass. Saved in `original/`.

## v2: Model improvement
The course notebook already supports American exercise and q, so the improvement is in **validation and diagnostics**, added without editing any original test:
- Convergence measured under the selected (American) style; the template tests a European lattice only.
- Early-exercise comparison (American 28.5610 vs European 28.5254), American bounds, BSM benchmark (diff 0.011).
- Analyst-horizon alignment check and quote-status flag; CRR-implied volatility of the market midpoint.
Effect: the headline value is unchanged (28.5610); what changed is that the conclusions are now tested and flagged.

## v3: Module 5 Greeks extension
Closed-form BSM Greeks, central finite-difference validation (BSM, European lattice, American lattice, three bumps each), one-factor shocks, delta-gamma and multi-factor approximations vs full repricing, exposure scale, risk grid, consolidated checks (21 pass, 1 warning for the placeholder quote), Greek dashboard charts, integrated memo.
