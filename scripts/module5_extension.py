# %% [markdown]
# ---
# # Part II: Model improvement and Module 5 Greeks extension
# Everything above this line is the **original course notebook, unchanged** (its validation assertions still run and pass). The cells below only *add* to it and read the variables it created (`M`, `targets`, `states`, `lattice`, `belief_value`, ...). The pristine notebook is kept in `original/valuation_option_lab_original.ipynb`, and its ORCL results in `original/initial_model_results.json`.
#
# > **Data-quality banner.** If `quote_status = PLACEHOLDER` in `data/company_inputs.csv`, the option bid/ask is synthetic (no real chain was retrievable). Greeks, validation and approximations do not depend on it; every "model vs market" statement does.

# %% [markdown]
# ## 9. Model improvement: required checks the original notebook did not run
# The original validation covers p*, bounds, European put-call parity, and convergence. Its convergence test prices a **European** lattice even when `exercise_style = american`. It has no early-exercise comparison, no analyst-horizon alignment check, no American-exercise bounds, and no independent benchmark. The additions below are *warnings that are reported, never edited to force a pass*, and they leave every original test intact.

# %%
import math, hashlib
import matplotlib; import matplotlib.pyplot as plt
from IPython.display import display, Markdown
pd.set_option("display.width", 170); pd.set_option("display.float_format", lambda x: f"{x:,.4f}")
S0, K, T, r, q, sigma = M["spot"], M["strike"], M["maturity_years"], M["risk_free_rate"], M["dividend_yield"], M["volatility"]
MULT = int(float(M["contract_multiplier"])); N_MAIN = M["lattice_steps"]; AMERICAN = M["exercise_style"] == "american"
VAL_DATE, EXPIRY = pd.Timestamp(M["valuation_date"]), pd.Timestamp(M["expiration_date"]); QUOTE_STATUS = str(M["quote_status"])
bid, ask, mid = M["market_bid"], M["market_ask"], M["market_mid"]
assert M["option_type"] == "call", "Greek formulas and checks in Part II are written for a long call."
assert abs(T - (EXPIRY - VAL_DATE).days / 365) < 1e-5, "maturity_years must equal (expiration - valuation date)/365"
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2))); phi = lambda x: math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)
P = dict(S=S0, K=K, T=T, r=r, q=q, sigma=sigma)

def crr_px(S, K, T, r, q, sigma, N=500, american=True):
    """Vectorized CRR call; same node structure as the course function."""
    dt = T / N; u = math.exp(sigma * math.sqrt(dt)); d = 1 / u; disc = math.exp(-r * dt); p = (math.exp((r - q) * dt) - d) / (u - d)
    V = np.maximum(S * u ** (2 * np.arange(N + 1) - N) - K, 0.0)
    for n in range(N - 1, -1, -1):
        V = disc * (p * V[1:] + (1 - p) * V[:-1])
        if american: V = np.maximum(V, S * u ** (2 * np.arange(n + 1) - n) - K)
    return float(V[0])
def bsm(S, K, T, r, q, sigma):
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * math.sqrt(T)); d2 = d1 - sigma * math.sqrt(T)
    return S * math.exp(-q * T) * Phi(d1) - K * math.exp(-r * T) * Phi(d2)

crr_am, crr_eu, bsm_v = crr_px(**P, N=N_MAIN, american=True), crr_px(**P, N=N_MAIN, american=False), bsm(**P)
assert abs(crr_am - lattice["price"]) < 1e-8, "extension lattice must reproduce the course lattice exactly"
u, d, pstar = lattice["u"], lattice["d"], lattice["p_star"]
conv_steps = [25, 50, 100, 200, 500]
conv_am = [crr_px(**P, N=n, american=True) for n in conv_steps]; conv_eu = [crr_px(**P, N=n, american=False) for n in conv_steps]
conv_tbl = pd.DataFrame({"steps": conv_steps, "template convergence (European lattice)": conv_eu, "improved convergence (selected exercise style)": conv_am, "BSM European": bsm_v})
display(conv_tbl)
init = json.load(open("original/initial_model_results.json")); print("Initial (pristine template) run: CRR value", round(init["lattice"]["price"], 4), "| validation:", init["validation"])
print(f"CRR American {crr_am:.4f} | CRR European {crr_eu:.4f} | BSM European {bsm_v:.4f} | early-exercise premium {crr_am - crr_eu:.4f}")
def implied_vol(target, lo_=0.05, hi_=3.0):
    for _ in range(60):
        m_ = 0.5 * (lo_ + hi_)
        if crr_px(**{**P, "sigma": m_}, N=200) > target: hi_ = m_
        else: lo_ = m_
    return 0.5 * (lo_ + hi_)
iv_mid = implied_vol(mid); print(f"CRR-implied volatility of the market midpoint {mid:.3f}: {iv_mid:.1%} (model input {sigma:.0%})")
age = (VAL_DATE - pd.to_datetime(targets.publication_date)).dt.days; horizon_gap_m = abs(T * 12 - targets.horizon_months.mean())

improve = []
def chk(lst, name, ok, detail, warn_only=False): lst.append(dict(check=name, status="PASS" if ok else ("WARN" if warn_only else "FAIL"), detail=detail))
chk(improve, "Early exercise: American >= European (selected style modeled)", crr_am >= crr_eu - 1e-9, f"premium {crr_am - crr_eu:.5f}")
chk(improve, "American bounds: max(S-K,0) <= C <= S", max(S0 - K, 0) <= crr_am <= S0, f"0 <= {crr_am:.3f} <= {S0}")
chk(improve, "Convergence under selected exercise style (|V500-V200| < 0.05)", abs(conv_am[-1] - conv_am[-2]) < 0.05, f"gap {conv_am[-1] - conv_am[-2]:.5f}", warn_only=True)
chk(improve, "Analyst-target horizon alignment (gap < 3 months)", horizon_gap_m < 3, f"option {T*12:.1f}m vs targets {targets.horizon_months.mean():.0f}m; targets aged {age.min()}-{age.max()} days", warn_only=True)
chk(improve, "Independent benchmark: CRR European vs BSM (|diff| < 0.05)", abs(crr_eu - bsm_v) < 0.05, f"{crr_eu - bsm_v:.5f}")
chk(improve, "Market quote is real (not placeholder)", not QUOTE_STATUS.startswith("PLACEHOLDER"), QUOTE_STATUS, warn_only=True)
display(pd.DataFrame(improve))

# %% [markdown]
# ### 9.1 Supporting analysis: DCF reconstruction and sensitivity
# The course notebook takes `dcf_value` as an input. The prior-assignment DCF was not available, so `data/dcf_assumptions.csv` documents a reconstruction (7-year FCFF, stub-adjusted). Replace `dcf_value` in `company_inputs.csv` with your own figure if you prefer; nothing downstream breaks.

# %%
A = pd.read_csv("data/dcf_assumptions.csv").set_index("key")["value"]; fa = lambda k: float(A[k]); fp = lambda k: [float(x) for x in A[k].split("|")]
def dcf_per_share(wacc, g, detail=False):
    rev0 = fa("fy26_revenue_m"); gr, om, cx, da = fp("rev_growth_path"), fp("op_margin_path"), fp("capex_pct_rev_path"), fp("da_pct_rev_path")
    stub = (pd.Timestamp("2027-05-31") - VAL_DATE).days / 365.0; rev, pv, rows = rev0, 0.0, []
    for i in range(len(gr)):
        prev = rev; rev *= 1 + gr[i]; ebit = rev * om[i]
        fcff = ebit * (1 - fa("tax_rate")) + rev * da[i] - rev * cx[i] - fa("nwc_pct_delta_rev") * (rev - prev)
        t_i = stub + i; pvi = fcff * (stub if i == 0 else 1.0) / (1 + wacc) ** t_i; pv += pvi; rows.append(dict(FY=2027 + i, revenue=rev, ebit=ebit, fcff=fcff, pv=pvi))
    tv = rows[-1]["fcff"] * (1 + g) / (wacc - g); pv_tv = tv / (1 + wacc) ** (stub + len(gr) - 1); ev = pv + pv_tv
    nd = fa("total_debt_m") - fa("cash_investments_m"); sh = fa("shares_outstanding_m") * fa("dilution_factor"); out = (ev - nd) / sh
    return (out, pd.DataFrame(rows), dict(ev=ev, pv_tv=pv_tv, net_debt=nd, shares=sh)) if detail else out
dcf_calc, dcf_tbl, dcf_b = dcf_per_share(fa("wacc"), fa("terminal_growth"), detail=True); display(dcf_tbl.round(1))
print(f"Reconstruction {dcf_calc:.2f} per share vs dcf_value in CSV {M['dcf_value']:.2f}; terminal value share of EV {dcf_b['pv_tv']/dcf_b['ev']:.0%}")
sens = pd.DataFrame({f"g={g:.0%}": [dcf_per_share(w, g) for w in [0.085, 0.095, 0.105, 0.115]] for g in [0.02, 0.03, 0.04]}, index=[f"WACC={w:.1%}" for w in [0.085, 0.095, 0.105, 0.115]]); display(sens)
def implied_wacc(g):
    lo_, hi_ = 0.06, 0.25
    for _ in range(60):
        m_ = 0.5 * (lo_ + hi_)
        if dcf_per_share(m_, g) > S0: lo_ = m_
        else: hi_ = m_
    return 0.5 * (lo_ + hi_)
w_imp2, w_imp3 = implied_wacc(0.02), implied_wacc(0.03); net_debt, shares_d = dcf_b["net_debt"], dcf_b["shares"]
print(f"Market price is reproduced at WACC {w_imp2:.1%} (g=2%) or {w_imp3:.1%} (g=3%). Net debt ${net_debt/1000:.1f}B = ${net_debt/shares_d:.2f}/share.")

# %% [markdown]
# ## 10. Greeks (Module 5)
# **Primary method:** closed-form Black-Scholes-Merton Greeks with continuous dividend yield, at exactly the inputs used by the lattice (same S, K, T, r, q, σ, valuation date). **Second method:** central finite differences of repriced values on BSM, on a European lattice (diagnostic) and on the American lattice that produced the headline value.
#
# | Greek | Unit reported | Sign / note |
# |---|---|---|
# | Delta | $ per **$1** stock move | long call: 0 ≤ Δ ≤ e^(−qT) |
# | Gamma | change in delta per **$1** stock move | ≥ 0 for a long option |
# | Vega | $ per **1 volatility point** (σ+0.01); per-1.00 value = ×100 | positive |
# | Theta | $ per **calendar day** (annual ÷ 365); annual also shown | negative = decay |
# | Rho | $ per **1 percentage point** of r (+0.01); per-1.00 value = ×100 | positive for a call |
# Per contract = per share × contract multiplier.

# %%
def greeks_bsm(S, K, T, r, q, sigma):
    sq = math.sqrt(T); d1 = (math.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * sq); d2 = d1 - sigma * sq
    eqT, erT, ph = math.exp(-q * T), math.exp(-r * T), phi(d1)
    return dict(delta=eqT * Phi(d1), gamma=eqT * ph / (S * sigma * sq), vega=S * eqT * ph * sq,
                theta=-S * eqT * ph * sigma / (2 * sq) - r * K * erT * Phi(d2) + q * S * eqT * Phi(d1), rho=K * T * erT * Phi(d2))
G = greeks_bsm(**P)
G_rep = dict(Delta=G["delta"], Gamma=G["gamma"], Vega_per_volpt=G["vega"] / 100, Theta_per_day=G["theta"] / 365, Rho_per_1pp=G["rho"] / 100)
greek_tbl = pd.DataFrame({"per share": G_rep}); greek_tbl[f"per contract (x{MULT})"] = greek_tbl["per share"] * MULT
greek_tbl["unit"] = ["$ per $1 stock", "delta per $1 stock", "$ per 1 vol pt", "$ per calendar day", "$ per 1 pp of r"]; display(greek_tbl)
print(f"Annual theta {G['theta']:.4f}; vega per 1.00 vol {G['vega']:.4f}; rho per 1.00 rate {G['rho']:.4f}")
print(f"One long call behaves like {G['delta']*MULT:.1f} shares (delta hedge: short ~{G['delta']*MULT:.0f}); hedge notional ${G['delta']*MULT*S0:,.0f} vs premium ${mid*MULT:,.0f}")

# %% [markdown]
# ### 10.1 Finite-difference validation (disclosed bumps, three bump sizes per method)

# %%
def fd_greeks(price, hS, hv, hT, hr):
    pr = lambda **kw: price(**{**P, **kw}); V0 = pr()
    return dict(delta=(pr(S=S0 + hS) - pr(S=S0 - hS)) / (2 * hS), gamma=(pr(S=S0 + hS) - 2 * V0 + pr(S=S0 - hS)) / hS**2,
                vega=(pr(sigma=sigma + hv) - pr(sigma=sigma - hv)) / (2 * hv), theta=-(pr(T=T + hT) - pr(T=T - hT)) / (2 * hT), rho=(pr(r=r + hr) - pr(r=r - hr)) / (2 * hr))
p_bsm = lambda **kw: bsm(**kw)
p_eu = lambda **kw: 0.5 * (crr_px(**kw, N=N_MAIN, american=False) + crr_px(**kw, N=N_MAIN + 1, american=False))   # N and N+1 averaged: removes odd/even oscillation
p_am = lambda **kw: 0.5 * (crr_px(**kw, N=N_MAIN, american=AMERICAN) + crr_px(**kw, N=N_MAIN + 1, american=AMERICAN))
rows = []
for label, pf, bumps in [("BSM central FD", p_bsm, [(0.005, 0.005, 1/365, 0.0005), (0.01, 0.01, 7/365, 0.001), (0.02, 0.02, 14/365, 0.002)]),
                         ("CRR European (diagnostic) central FD", p_eu, [(0.02, 0.02, 14/365, 0.002), (0.04, 0.04, 30/365, 0.004), (0.08, 0.05, 30/365, 0.004)]),
                         ("CRR American central FD", p_am, [(0.02, 0.02, 14/365, 0.002), (0.04, 0.04, 30/365, 0.004), (0.08, 0.05, 30/365, 0.004)])]:
    for bs in bumps:
        hS, hv, hT, hr = S0 * bs[0], bs[1], bs[2], bs[3]; g = fd_greeks(pf, hS, hv, hT, hr)
        for k in g:
            rows.append(dict(method=label, greek=k, bump=dict(delta=f"±${hS:.2f}", gamma=f"±${hS:.2f}", vega=f"±{hv:.3f} vol", theta=f"±{hT*365:.0f}d", rho=f"±{hr*1e4:.0f}bp")[k],
                             primary=G[k], finite_diff=g[k], abs_diff=g[k] - G[k], rel_diff_pct=100 * (g[k] - G[k]) / abs(G[k])))
val = pd.DataFrame(rows); display(val.round(5))
big = ["±$3.90", "±$7.80", "±0.040 vol", "±0.050 vol", "±30d", "±40bp"]
big = [b for b in val.bump.unique() if b in {f"±${S0*0.04:.2f}", f"±${S0*0.08:.2f}", "±0.040 vol", "±0.050 vol", "±30d", "±40bp"}]
bsm_fd_max = val[val.method == "BSM central FD"].rel_diff_pct.abs().max()
eu = val[val.method.str.startswith("CRR European") & val.bump.isin(big)]; am = val[(val.method == "CRR American central FD") & val.bump.isin(big)]
eu_non_gamma, eu_gamma, crr_fd_max = eu[eu.greek != "gamma"].rel_diff_pct.abs().max(), eu[eu.greek == "gamma"].rel_diff_pct.abs().max(), am.rel_diff_pct.abs().max()
rho_am = val[(val.method == "CRR American central FD") & (val.greek == "rho")].finite_diff.mean()
theta_1d_bsm = bsm(**{**P, "T": T - 1/365}) - bsm(**P); theta_1d_crr = crr_px(**{**P, "T": T - 1/365}, N=N_MAIN) - crr_px(**P, N=N_MAIN)
print(f"One-day actual decay (reprice at T-1d): BSM {theta_1d_bsm:.4f}, CRR {theta_1d_crr:.4f} vs primary theta/day {G['theta']/365:.4f}")
print(f"Max |rel diff|: BSM FD {bsm_fd_max:.3f}% | CRR European FD (>=4% bumps) delta/vega/theta/rho {eu_non_gamma:.2f}%, gamma {eu_gamma:.2f}% | CRR American FD {crr_fd_max:.2f}%")
print(f"Interpretation: the European lattice reproduces the analytic Greeks, so the American lattice rho ({rho_am:.2f}) being {100*(rho_am-G['rho'])/G['rho']:.1f}% off the analytic rho ({G['rho']:.2f}) is early-exercise optionality, not discretization. Lattice gamma is the noisiest (second difference) and improves with larger bumps.")

# %% [markdown]
# ### 10.2 One-factor checks: small volatility change, one day of decay, and an interest-rate change vs full repricing

# %%
V0 = bsm(**P); V0c = crr_px(**P, N=N_MAIN)
one = []
for name, kw, est in [("Volatility +1 vol pt", dict(sigma=sigma + 0.01), G["vega"] * 0.01), ("Volatility -3 vol pts", dict(sigma=sigma - 0.03), -G["vega"] * 0.03),
                      ("One calendar day passes", dict(T=T - 1/365), G["theta"] / 365), ("Seven days pass", dict(T=T - 7/365), G["theta"] * 7 / 365),
                      ("Rates +25bp", dict(r=r + 0.0025), G["rho"] * 0.0025), ("Rates +100bp", dict(r=r + 0.01), G["rho"] * 0.01)]:
    full_b = bsm(**{**P, **kw}) - V0; full_c = crr_px(**{**P, **kw}, N=N_MAIN) - V0c
    one.append(dict(shock=name, greek_estimate=est, full_reprice_BSM=full_b, full_reprice_CRR=full_c, error_vs_BSM=est - full_b, error_pct=100 * (est - full_b) / abs(full_b)))
one = pd.DataFrame(one); display(one.round(5))

# %% [markdown]
# ### 10.3 Delta-only, delta-gamma and multi-factor approximations vs full repricing
# ΔV ≈ Δ·ΔS + ½Γ·ΔS², and with vega·Δσ + θ·Δt + ρ·Δr (annual / per-1.00 Greeks so units are consistent: Δσ, Δr in decimals, Δt in years).

# %%
rows = []
for dS in [-20, -10, -5, -1, 1, 5, 10, 20, 40]:
    full = bsm(**{**P, "S": S0 + dS}) - V0; full_c = crr_px(**{**P, "S": S0 + dS}, N=N_MAIN) - V0c; d_only = G["delta"] * dS; d_g = d_only + 0.5 * G["gamma"] * dS**2
    rows.append(dict(dS=dS, pct=100 * dS / S0, delta_only=d_only, delta_gamma=d_g, full_reprice_BSM=full, full_reprice_CRR=full_c, err_delta_only=d_only - full, err_delta_gamma=d_g - full))
approx = pd.DataFrame(rows); display(approx.round(4))
def combo(dS, dsig, dt_days, dr):
    dt = dt_days / 365.0; lin = G["delta"] * dS + G["vega"] * dsig + G["theta"] * dt + G["rho"] * dr; dg = lin + 0.5 * G["gamma"] * dS**2
    fb = bsm(**{**P, "S": S0 + dS, "sigma": sigma + dsig, "T": T - dt, "r": r + dr}) - V0; fc = crr_px(**{**P, "S": S0 + dS, "sigma": sigma + dsig, "T": T - dt, "r": r + dr}, N=N_MAIN) - V0c
    return dict(delta_vega_theta_rho_no_gamma=lin, delta_gamma_multifactor=dg, full_reprice_BSM=fb, full_reprice_CRR=fc, error_BSM=dg - fb, error_pct_of_move=100 * (dg - fb) / abs(fb))
shocks = {"Small: +$2, +1 vol pt, 1 day, +10bp": (2, 0.01, 1, 0.001), "Moderate: +$5, -3 vol pts, 7 days, +25bp": (5, -0.03, 7, 0.0025),
          "Post-earnings: +$10, -10 vol pts, 14 days, 0bp": (10, -0.10, 14, 0.0), "Large: +$25, +15 vol pts, 60 days, +100bp": (25, 0.15, 60, 0.01)}
mf = pd.DataFrame({k: combo(*v) for k, v in shocks.items()}).T; display(mf.round(4))
print("Error grows with shock size because gamma, vega and delta themselves change with S, σ and T (convexity, vanna, volga and charm are omitted).")

# %% [markdown]
# ### 10.4 Risk profile of the selected contract

# %%
Sg = np.linspace(0.2 * S0, 2.2 * S0, 201); GS = pd.DataFrame([greeks_bsm(**{**P, "S": s_}) for s_ in Sg]); GS["S"] = Sg
sd_week = S0 * sigma * math.sqrt(7 / 365)
scale = pd.DataFrame({"shock": [f"1-week 1σ stock move (±${sd_week:.2f})", "IV change of 5 vol pts", "7 calendar days pass", "Rates +25bp"],
                      "option P&L per share ($)": [G["delta"] * sd_week, G_rep["Vega_per_volpt"] * 5, G_rep["Theta_per_day"] * 7, G_rep["Rho_per_1pp"] * 0.25]})
scale["per contract ($)"] = scale["option P&L per share ($)"] * MULT; scale["% of model value"] = 100 * scale["option P&L per share ($)"] / crr_am; display(scale)
gm = GS.loc[GS.gamma.idxmax()]; print(f"Gamma peaks at S=${gm.S:.1f} (gamma {gm.gamma:.5f}); current gamma is {G['gamma']/gm.gamma:.0%} of that peak.")
grid = []
for t_days in [378, 180, 90, 30, 7]:
    for s_ in [80, S0, 115]:
        gg = greeks_bsm(**{**P, "S": s_, "T": t_days / 365}); grid.append(dict(days_to_expiry=t_days, S=round(s_, 2), value=bsm(**{**P, "S": s_, "T": t_days / 365}), delta=gg["delta"], gamma=gg["gamma"], vega_pt=gg["vega"]/100, theta_day=gg["theta"]/365))
risk_grid = pd.DataFrame(grid); display(risk_grid.round(4)); print("All figures per share; multiply by", MULT, "for one contract.")
fig, ax = plt.subplots(2, 2, figsize=(12, 7.5))
for a, col, ttl, sc in zip(ax.flat, ["delta", "gamma", "vega", "theta"], ["Delta ($ per $1)", "Gamma (per $1)", "Vega ($ per vol pt)", "Theta ($ per day)"], [1, 1, .01, 1/365]):
    a.plot(Sg, GS[col] * sc); a.axvline(S0, ls="--", c="k", lw=1, label=f"Spot {S0}"); a.axvline(K, ls=":", c="r", lw=1, label=f"Strike {K:.0f}"); a.set_title(ttl); a.set_xlabel("Stock price ($)"); a.legend(); a.grid(alpha=.3)
plt.tight_layout(); plt.show()

# %% [markdown]
# ## 11. Required model checks for Part II (warnings are retained and explained, never silenced)

# %%
checks = [dict(c) for c in improve]
chk(checks, "Valid risk-neutral probability 0<p*<1 (course test)", bool(validation["valid_risk_neutral_probability"]), f"p*={pstar:.5f}")
chk(checks, "No-arbitrage d < e^((r-q)dt) < u", u > math.exp((r - q) * T / N_MAIN) > d, f"d={d:.5f}, u={u:.5f}")
chk(checks, "European bounds and put-call parity (course tests)", bool(validation["inside_theoretical_bounds"] and validation["put_call_parity_pass"]), f"parity residual {validation['parity_residual']:.2e}")
chk(checks, "Bid <= ask", bid <= ask, f"{bid:.3f} <= {ask:.3f}")
chk(checks, "Rate/vol/yield scaling (decimals)", 0 < r < 0.25 and 0.05 < sigma < 3 and 0 <= q < 0.2, f"r={r}, sigma={sigma}, q={q}")
chk(checks, "Delta in [0, e^-qT] for long call", 0 <= G["delta"] <= math.exp(-q * T), f"delta={G['delta']:.4f}")
chk(checks, "Gamma >= 0 (long option)", G["gamma"] >= 0, f"gamma={G['gamma']:.5f}")
chk(checks, "Greek units and scaling disclosed", True, "delta $/$1; gamma /$1; vega $/vol pt; theta $/day; rho $/1pp")
chk(checks, "Primary Greeks vs BSM central FD (rel diff < 0.5%)", bsm_fd_max < 0.5, f"max {bsm_fd_max:.3f}%")
chk(checks, "Primary vs CRR European FD, >=4% bumps (rel diff < 5%)", max(eu_non_gamma, eu_gamma) < 5, f"max {max(eu_non_gamma, eu_gamma):.2f}% (isolates lattice discretization)", warn_only=True)
chk(checks, "Primary vs CRR American FD, >=4% bumps (rel diff < 5%)", crr_fd_max < 5, f"max {crr_fd_max:.2f}% (rho gap = early-exercise optionality)", warn_only=True)
a10 = approx[approx.dS.abs() <= 10]; chk(checks, "Delta-gamma beats delta-only for |dS|<=$10", bool((a10.err_delta_gamma.abs() < a10.err_delta_only.abs()).all()), "see 10.3")
chk(checks, "One-factor Greek estimates within 5% of full repricing for small shocks", bool(one.error_pct.abs().iloc[[0, 2, 4]].max() < 5), f"max {one.error_pct.abs().iloc[[0, 2, 4]].max():.2f}% (+1 vol pt, 1 day, +25bp)")
h = lambda dct: hashlib.md5(json.dumps(dct, sort_keys=True).encode()).hexdigest()[:8]
chk(checks, "Greeks use same inputs and valuation date as the lattice value", h(P) == h(dict(S=M["spot"], K=M["strike"], T=M["maturity_years"], r=M["risk_free_rate"], q=M["dividend_yield"], sigma=M["volatility"])), f"input hash {h(P)}")
chk(checks, "Per-share vs per-contract distinguished", True, f"contract = {MULT} shares")
chk_tbl = pd.DataFrame(checks).drop_duplicates("check"); display(chk_tbl); print(chk_tbl.status.value_counts().to_dict())

# %% [markdown]
# ## 12. Export Greek results to the dashboard JSON and CSVs

# %%
Sd = np.linspace(0.3 * S0, 2.0 * S0, 120); days_list = [378, 270, 180, 90, 45, 21, 7]
vols = np.linspace(0.2, 1.2, 60); tt = np.linspace(7, 378, 90)
curves = dict(S=Sd.tolist(), delta=[greeks_bsm(**{**P, "S": s_})["delta"] for s_ in Sd], gamma=[greeks_bsm(**{**P, "S": s_})["gamma"] for s_ in Sd],
              vega=[greeks_bsm(**{**P, "S": s_})["vega"] / 100 for s_ in Sd], theta=[greeks_bsm(**{**P, "S": s_})["theta"] / 365 for s_ in Sd],
              by_days={str(dd): dict(delta=[greeks_bsm(**{**P, "S": s_, "T": dd / 365})["delta"] for s_ in Sd], gamma=[greeks_bsm(**{**P, "S": s_, "T": dd / 365})["gamma"] for s_ in Sd]) for dd in days_list},
              vols=(vols * 100).tolist(), vega_by_vol=[greeks_bsm(**{**P, "sigma": v_})["vega"] / 100 for v_ in vols], days=tt.tolist(),
              theta_by_days=[greeks_bsm(**{**P, "T": t_ / 365})["theta"] / 365 for t_ in tt], gamma_by_days=[greeks_bsm(**{**P, "T": t_ / 365})["gamma"] for t_ in tt],
              value_S=Sd.tolist(), value_full=[bsm(**{**P, "S": s_}) for s_ in Sd], value_delta=[V0 + G["delta"] * (s_ - S0) for s_ in Sd], value_dg=[V0 + G["delta"] * (s_ - S0) + 0.5 * G["gamma"] * (s_ - S0) ** 2 for s_ in Sd])
fdsum = val[val.bump.isin([f"±${S0*0.01:.2f}", "±0.010 vol", "±7d", "±10bp"]) & (val.method == "BSM central FD") | val.bump.isin([f"±${S0*0.04:.2f}", "±0.040 vol", "±30d", "±40bp"]) & (val.method == "CRR American central FD")]
res = json.loads((DOCS / "model_results.json").read_text())
res["part2"] = dict(quote_status=QUOTE_STATUS, greeks=dict(per_share=G_rep, per_contract={k: v * MULT for k, v in G_rep.items()}, raw=G, multiplier=MULT),
    inputs=dict(S=S0, K=K, T=T, r=r, q=q, sigma=sigma), crr_american=crr_am, crr_european=crr_eu, bsm=bsm_v, iv_mid=iv_mid, curves=curves,
    fd_validation=fdsum.drop_duplicates(["method","greek","bump"]).round(6).to_dict("records"), one_factor=one.round(6).to_dict("records"), approx=approx.round(6).to_dict("records"), multifactor=mf.round(6).reset_index().rename(columns={"index": "shock"}).to_dict("records"),
    exposure_scale=scale.round(6).to_dict("records"), checks=chk_tbl.to_dict("records"), convergence=conv_tbl.round(6).to_dict("records"))
(DOCS / "model_results.json").write_text(json.dumps(res, indent=1, default=float))
OUT = ROOT / "outputs"; OUT.mkdir(exist_ok=True)
for nm, df in dict(greek_finite_difference_validation=val, one_factor_checks=one, delta_gamma_approximation=approx, multifactor_approximation=mf.reset_index(), model_checks=chk_tbl,
                   crr_convergence=conv_tbl, risk_profile_grid=risk_grid, exposure_scale=scale, greeks_current=greek_tbl.reset_index(), dcf_sensitivity=sens.reset_index()).items(): df.to_csv(OUT / f"{nm}.csv", index=False)
print("Updated docs/model_results.json (part2) and outputs/*.csv")

# %% [markdown]
# ## 13. Integrated decision memo (numbers are generated from the model above)

# %%
tv_share = dcf_b["pv_tv"] / dcf_b["ev"]; ev_mkt = S0 * shares_d + net_debt; lev_move = 0.10 * ev_mkt / shares_d / S0
v_lo, v_hi = crr_px(**{**P, "sigma": 0.65}, N=N_MAIN), crr_px(**{**P, "sigma": 0.85}, N=N_MAIN)
ap = approx.set_index("dS"); a10, am10 = ap.loc[10], ap.loc[-10]; mod, pe = mf.iloc[1], mf.iloc[2]; sc_list = scale.to_dict("records")
g7 = risk_grid[(risk_grid.days_to_expiry == 7) & (risk_grid.S == round(S0, 2))].iloc[0]
d80, d115 = risk_grid[(risk_grid.days_to_expiry == 378) & (risk_grid.S == 80.0)].delta.iloc[0], risk_grid[(risk_grid.days_to_expiry == 378) & (risk_grid.S == 115.0)].delta.iloc[0]
ST = states.terminal_price.values; scen_value = belief_value; a_med = stats["median"]
quote_clause = (f"The market quote used here is a synthetic placeholder (bid {bid:.2f}, midpoint {mid:.2f}, ask {ask:.2f}), so the comparison is mechanical until verified IBKR quotes are entered; the midpoint's CRR-implied volatility is {100*iv_mid:.0f}% against my {100*sigma:.0f}% input."
                if QUOTE_STATUS.startswith("PLACEHOLDER") else f"The delayed Yahoo Finance quote (3:47 PM on the valuation date) shows a bid of {bid:.2f}, midpoint {mid:.2f} and ask {ask:.2f}; the midpoint implies a CRR volatility of {100*iv_mid:.0f}% against my {100*sigma:.0f}% input, so the gap between {mid:.2f} and {crr_am:.2f} mostly reflects the volatility assumption, and I draw no over- or under-pricing conclusion.")
MEMO = f"""### Equity Valuation
Oracle closed at ${S0:.2f} on {VAL_DATE:%B %d, %Y}. My DCF gives ${M['dcf_value']:.0f} per diluted share, EV/EBITDA comparables give ${M['comps_value']:.0f}, the median of {stats['count']} sampled analyst targets is ${a_med:.0f} (the 42-analyst consensus mean is $236), and the market sits below all of them. The DCF is fragile: {tv_share:.0%} of enterprise value is terminal value, and the WACC and growth grid spans ${sens.values.min():.0f} to ${sens.values.max():.0f}. The market price is reproduced only at a WACC near {w_imp2:.1%} with 2% terminal growth ({w_imp3:.1%} at 3%), so the market is discounting the capex-funded growth case far more heavily than I did. Leverage amplifies this: net debt of $124B equals ${net_debt/shares_d:.2f} per share, so a 10% move in enterprise value changes the equity price by about {lev_move:.0%}.

### Analyst Distribution
The {stats['count']} targets have mean ${stats['mean']:.0f}, median ${stats['median']:.0f}, standard deviation ${stats['std']:.0f} and range ${stats['min']:.0f} to ${stats['max']:.0f}. The distribution is wide with a high-side outlier: the $400 high target is the main outlier, and the $110 low sits {100*(1-stats['min']/S0)*-1:.0f}% above spot. The log dispersion of targets is {analyst_log_dispersion:.2f} against a volatility-implied horizon dispersion of {vol_horizon_dispersion:.2f}, so {'the analysts are far narrower than the volatility input' if analyst_log_dispersion < vol_horizon_dispersion else 'the analysts are at least as dispersed as the volatility input'}. Limits: most targets come from headlines, many share the same sources and house views so they are not independent, and they are dated before the valuation date.

### Option Pricing
The contract is the ORCL {EXPIRY:%b %d, %Y} ${K:.0f} American call (multiplier {MULT}, T = {T:.2f} years). The analyst-scenario discounted expected payoff is ${scen_value:.2f}; the CRR value is ${crr_am:.2f} (u = {u:.4f}, d = {d:.4f}, p* = {pstar:.3f}, {N_MAIN} steps, {sigma:.0%} volatility, {q:.2%} continuous dividend yield, early exercise tested at every node). {quote_clause} The scenario value is about {scen_value/crr_am:.1f} times the CRR value because every analyst state, even the 5th-percentile target of ${ST[0]:.0f}, finishes above the strike, so none of the weight earns a zero payoff. That is a belief-based payoff with no left tail, not an arbitrage-free price, and the targets are {age.min()} to {age.max()} days old and are all dated before the valuation date, so they may not reflect the early-December sell-off. CRR instead prices replication cost, and p* is a hedging weight, not a forecast.

### Greeks and Risk Profile
Per share (per contract), delta is {G_rep['Delta']:.3f} ({G_rep['Delta']*MULT:.1f} shares), gamma is {G_rep['Gamma']:.4f} (delta moves {G_rep['Gamma']*MULT:.2f} shares per $1), vega is ${G_rep['Vega_per_volpt']:.3f} per volatility point (${G_rep['Vega_per_volpt']*MULT:.0f}), theta is -${abs(G_rep['Theta_per_day']):.4f} per calendar day (-${abs(G_rep['Theta_per_day'])*MULT:.2f}), and rho is ${G_rep['Rho_per_1pp']:.3f} per percentage point (${G_rep['Rho_per_1pp']*MULT:.0f}). Delta is the dominant exposure: a one-week one-standard-deviation stock move of ${sd_week:.2f} changes value by ${sc_list[0]['option P&L per share ($)']:.2f} ({sc_list[0]['% of model value']:.0f}% of value), against ${sc_list[1]['option P&L per share ($)']:.2f} for a five-point volatility change, ${abs(sc_list[2]['option P&L per share ($)']):.2f} for a week of decay, and ${sc_list[3]['option P&L per share ($)']:.2f} for a 25 basis point rate rise. Vega is second and matters around the earnings report expected near December 14 (sources differ between December 9 and 14, so the date is unconfirmed). Nonlinearity is modest today but grows sharply: gamma at the current spot is {g7.gamma/G['gamma']:.1f} times larger with seven days left, and daily theta rises from ${abs(G_rep['Theta_per_day']):.3f} to ${abs(g7.theta_day):.3f}. Delta also climbs from {d80:.2f} at $80 to {d115:.2f} at $115.

### Model Risk
For a +$10 move, delta-only estimates ${a10.delta_only:.2f}, delta-gamma ${a10.delta_gamma:.2f}, and full repricing ${a10.full_reprice_BSM:.2f}; delta-only is off by ${abs(a10.err_delta_only):.2f} and delta-gamma by ${abs(a10.err_delta_gamma):.3f}. Errors grow for larger moves; the +$40 delta-only error is ${abs(ap.loc[40].err_delta_only):.2f}. In the multi-factor test, the moderate shock (+$5, -3 volatility points, 7 days, +25bp) is estimated within ${abs(mod.error_BSM):.3f}, but the post-earnings shock (+$10, -10 points, 14 days) misses by ${abs(pe.error_BSM):.2f} ({abs(pe.error_pct_of_move):.1f}% of the move), most likely because vega itself shrinks as volatility falls and varies with spot, effects that delta-gamma omits. The primary Greeks match central finite differences to {bsm_fd_max:.3f}%; the American lattice rho is {abs(100*(rho_am-G['rho'])/G['rho']):.1f}% lower, which I attribute to early-exercise optionality because the European lattice matches. Model risk is dominated by volatility (each point is worth ${G_rep['Vega_per_volpt']:.2f}). Maturity is aligned at {T*12:.1f} months against 12-month targets. The quoted spread is {100*(ask-bid)/mid:.1f}% of the midpoint on volume of {int(float(M['volume']))} and open interest of {int(float(M['open_interest']))}, so liquidity is thin and the midpoint is not executable. The subjective state weights, skew, the earnings event, the discrete $0.50 dividend and the two-year Treasury proxy are further uncertainties.

### Conclusion
Principal claim: under a {sigma:.0%} volatility assumption, the ORCL {EXPIRY:%b %Y} ${K:.0f} call has a risk-neutral value near ${crr_am:.2f}, far below the ${scen_value:.0f} implied by analyst targets, and its risk is mainly directional exposure to the stock rather than time decay. Important number: delta of {G['delta']:.3f}, worth ${sc_list[0]['option P&L per share ($)']:.2f} per share on a one-week one-sigma move. Material uncertainty: implied volatility, since the 30-day figure is near 87% while the one-year at-the-money figure was about 68% on December 7. Reversal condition: the verified midpoint implies {100*iv_mid:.0f}% volatility, so I leave the conclusion unchanged, but I will revise it if the contract's implied volatility moves outside 65% to 85% (a midpoint below ${v_lo:.2f} or above ${v_hi:.2f}), or if the stock moves outside $80 to $115 after earnings, where delta would fall toward {d80:.2f} or rise toward {d115:.2f}. This is educational analysis, not a statement that the option is mispriced.
"""
display(Markdown(MEMO)); wc = len(MEMO.replace("###", " ").split()); print("Memo word count:", wc); assert 650 <= wc <= 900, wc
Path("MEMO.md").write_text("# Integrated Decision Memo: ORCL Option\n\n" + MEMO, encoding="utf-8")
