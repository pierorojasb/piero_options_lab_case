# Canvas Submission Template (draft; fill the URLs after publishing)

**GitHub Repository:** [paste URL]
**Published Dashboard:** [paste GitHub Pages URL]
**Company and Ticker:** Oracle Corporation (ORCL)
**Selected Option:** Call, strike $100, expiration 2027-12-17, American, multiplier 100
**Model Improvement:** Replaced the European, no-dividend, 100-step CRR with an American, dividend-yield, 500-step CRR plus parity, bound and convergence checks; value moved from $29.86 to $28.56.
**Primary Analytical Claim:** Under a 75% volatility assumption the call's risk-neutral value is about $28.56 per share, far below the roughly $137 implied by analyst targets, and its risk is mainly directional.
**Most Important Greek:** Delta 0.637 ($ per $1 of stock; 63.7 shares per contract): a one-week one-sigma stock move of about $10.13 changes the option by about $6.45 per share.
**Measurable Reversal Condition:** Revise if a verified midpoint implies a CRR volatility outside 65%-85% (midpoint below about $24.92 or above about $32.14).
**AI-Use Disclosure:** see AI_USE_DISCLOSURE.md (Claude; research, code and draft memo; verified by execution and finite-difference checks; placeholder quote must be replaced).
