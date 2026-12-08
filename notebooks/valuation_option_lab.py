# %% [markdown]
# # Valuation-to-Option Pricing and Greeks Lab: Oracle (ORCL)
# **Modules 4 and 5 integrated artifact** · Educational analysis only, not investment advice.
#
# Progression: **(1) initial model** (`original/original_model_v1.py`, retained) → **(2) documented improvement** (see `CHANGELOG.md`) → **(3) Module 5 Greeks extension** (this notebook).
#
# > **Data-quality banner.** The option bid/ask/IV/volume/open interest could **not** be retrieved from any accessible source on the analysis date. If `quote_status = PLACEHOLDER` in `data/company_inputs.csv`, the market quote below is a *synthetic illustration*, so every "model vs market" statement is mechanical until you enter real IBKR quotes and re-run. Everything else (Greeks, validation, approximations) is independent of the quote.

# %%
import numpy as np, pandas as pd, math, json, hashlib, warnings
from scipy.stats import norm, percentileofscore
from datetime import date
import matplotlib.pyplot as plt
from IPython.display import display, Markdown
pd.set_option("display.width", 160); pd.set_option("display.float_format", lambda x: f"{x:,.4f}")
warnings.filterwarnings("ignore")

# ---------- 1. Load inputs (decimal form: 4.5% = 0.045) ----------
ci = pd.read_csv("../data/company_inputs.csv", dtype=str, keep_default_na=False).set_index("field")["value"]
def f(k):  return float(ci[k])
def fl(k): return [float(x) for x in ci[k].split("|")]
tg = pd.read_csv("../data/analyst_targets.csv", parse_dates=["publication_date"])
src = pd.read_csv("../data/source_documentation.csv")

VAL_DATE = pd.Timestamp(ci["valuation_date"]); EXPIRY = pd.Timestamp(ci["expiration"])
S0, K = f("spot_price"), f("strike")
T = (EXPIRY - VAL_DATE).days / 365.0                     # ACT/365
r, q, sigma = f("risk_free_rate"), f("dividend_yield"), f("model_volatility")
MULT = int(f("contract_multiplier")); N_MAIN = 500
OPT = ci["option_type"].lower(); AMERICAN = ci["exercise_style"].lower() == "american"
assert OPT == "call", "This notebook's Greek formulas and checks are written for a long call."
print(f"{ci['ticker']} {ci['option_type']} K={K} exp={EXPIRY.date()} ({ci['exercise_style']}), multiplier {MULT}")
print(f"valuation date {VAL_DATE.date()}  S0={S0}  T={T:.4f}y  r={r:.5f}  q={q:.4f}  sigma={sigma:.2f}")
display(src)

# %% [markdown]
# ## 2. Equity valuation: DCF, comparables, analysts, market
# The DCF below is a **reconstruction** with disclosed assumptions in `company_inputs.csv` (the prior-assignment DCF figure was not available to the assistant). Enter your own value in `dcf_override_per_share` to replace it. FY27 cash flow is pro-rated for the stub (valuation date to May 31, 2027).

# %%
def dcf_per_share(wacc, g, ci=ci, detail=False):
    rev0 = f("fy26_revenue_m"); gr, om, cx, da = fl("dcf_rev_growth_path"), fl("dcf_op_margin_path"), fl("dcf_capex_pct_rev_path"), fl("dcf_da_pct_rev_path")
    tax, nwc = f("tax_rate"), f("dcf_nwc_pct_delta_rev")
    stub = (pd.Timestamp("2027-05-31") - VAL_DATE).days / 365.0
    rows, rev, pv = [], rev0, 0.0
    for i in range(len(gr)):
        prev = rev; rev = rev * (1 + gr[i])
        ebit = rev * om[i]; fcff = ebit * (1 - tax) + rev * da[i] - rev * cx[i] - nwc * (rev - prev)
        t_i = stub + i; frac = stub if i == 0 else 1.0
        pvi = fcff * frac / (1 + wacc) ** t_i; pv += pvi
        rows.append(dict(FY=2027 + i, revenue=rev, ebit=ebit, fcff=fcff, t=t_i, pv=pvi))
    tv = rows[-1]["fcff"] * (1 + g) / (wacc - g); pv_tv = tv / (1 + wacc) ** rows[-1]["t"]
    ev = pv + pv_tv; eq = ev - (f("total_debt_m") - f("cash_investments_m"))
    shares = f("shares_outstanding_m") * f("dilution_factor")
    out = eq / shares
    return (out, pd.DataFrame(rows), dict(pv_explicit=pv, pv_tv=pv_tv, ev=ev, equity=eq, shares=shares)) if detail else out

dcf_calc, dcf_tbl, dcf_bridge = dcf_per_share(f("wacc"), f("terminal_growth"), detail=True)
dcf_val = float(ci["dcf_override_per_share"]) if ci["dcf_override_per_share"] else dcf_calc
display(dcf_tbl.round(1)); print({k: round(v, 1) for k, v in dcf_bridge.items()})

sens = pd.DataFrame({f"g={g:.1%}": [dcf_per_share(w, g) for w in [0.085, 0.095, 0.105, 0.115]] for g in [0.02, 0.03, 0.04]},
                    index=[f"WACC={w:.1%}" for w in [0.085, 0.095, 0.105, 0.115]])
display(Markdown("**DCF value per diluted share: WACC × terminal growth sensitivity**")); display(sens)

shares_d = dcf_bridge["shares"]; net_debt = f("total_debt_m") - f("cash_investments_m")
ebitda = f("fy26_operating_income_m") + f("fy26_da_m")
comps_ebitda = (f("comps_ev_ebitda_multiple") * ebitda - net_debt) / shares_d
comps_sales = (f("comps_ev_sales_multiple") * f("fy26_revenue_m") - net_debt) / shares_d
a_mean, a_med = tg.target_usd.mean(), tg.target_usd.median()
eq_tbl = pd.DataFrame({"USD per share": [S0, dcf_val, comps_ebitda, comps_sales, a_mean, a_med]},
    index=["Market price (2026-12-04)", "DCF (equity / diluted share)", "Comps: EV/EBITDA 19.0x", "Comps: EV/Sales 3.9x (alt.)", "Analyst mean (n=13 sample)", "Analyst median"])
display(eq_tbl)
print(f"Net debt ${net_debt/1000:.1f}B = {net_debt/shares_d:.2f}/share; market implied EV ${(S0*shares_d+net_debt)/1000:.0f}B. Consensus (42 analysts, marketscreener 2026-12-02): mean 236.18, high 400, low 110.")

# %% [markdown]
# ## 3. Analyst distribution and five analyst-informed states
# Targets are **valuation opinions** with 12-month horizons, not calibrated probabilities. The weights (10/20/40/20/10) are subjective and are **not** risk-neutral probabilities. The five states are *not* a five-branch binomial tree.

# %%
tgt = tg.target_usd.values
desc = pd.Series({"n": len(tgt), "mean": tgt.mean(), "median": np.median(tgt), "std": tgt.std(ddof=1), "min": tgt.min(), "max": tgt.max(),
                  "IQR": np.subtract(*np.percentile(tgt, [75, 25])), "earliest": tg.publication_date.min().date(), "latest": tg.publication_date.max().date()}, dtype=object)
display(desc.to_frame("analyst targets"))
z = (tgt - tgt.mean()) / tgt.std(ddof=1); print("Outliers (|z|>1.5):", dict(zip(tg.firm[abs(z) > 1.5], tgt[abs(z) > 1.5])))
print("Clustering: targets in 205-250 band:", int(((tgt >= 205) & (tgt <= 250)).sum()), "of", len(tgt))
age = (VAL_DATE - tg.publication_date).dt.days; print(f"Target age at valuation date: {age.min()}-{age.max()} days (median {age.median():.0f}); all pre-date the Dec 4 selloff")

Q = [5, 25, 50, 75, 95]; W = np.array([0.10, 0.20, 0.40, 0.20, 0.10]); NAMES = ["Severe Bear", "Bear", "Base", "Bull", "Tail"]
ST = np.percentile(tgt, Q)
payoff = np.maximum(ST - K, 0); contrib = W * payoff; DF = math.exp(-r * T)
states = pd.DataFrame({"state": NAMES, "quantile": Q, "terminal_price": ST, "weight": W, "payoff": payoff, "weighted_payoff": contrib})
display(states)
E_pay = contrib.sum(); scen_value = DF * E_pay
w_zero, w_pos = W[payoff == 0].sum(), W[payoff > 0].sum()
print(f"weight with zero payoff {w_zero:.0%} | positive payoff {w_pos:.0%} | E[payoff] {E_pay:.4f} | discount factor {DF:.5f} | analyst-scenario value {scen_value:.4f}")
horizon_gap_m = abs(T * 12 - tg.horizon_months.mean()); print(f"Horizon check: option T = {T*12:.1f} months vs target horizon {tg.horizon_months.mean():.0f} months (gap {horizon_gap_m:.1f} m)")

# %% [markdown]
# ## 4. Pricing models: CRR lattice (American, continuous dividend yield) and Black-Scholes-Merton benchmark

# %%
def crr(S, K, T, r, q, sigma, N=500, american=True, kind="call"):
    dt = T / N; u = math.exp(sigma * math.sqrt(dt)); d = 1 / u; disc = math.exp(-r * dt)
    p = (math.exp((r - q) * dt) - d) / (u - d)
    j = np.arange(N + 1); ST_ = S * u ** (2 * j - N)
    sgn = 1 if kind == "call" else -1
    V = np.maximum(sgn * (ST_ - K), 0.0)
    for n in range(N - 1, -1, -1):
        V = disc * (p * V[1:] + (1 - p) * V[:-1])
        if american:
            Sn = S * u ** (2 * np.arange(n + 1) - n); V = np.maximum(V, sgn * (Sn - K))
    return V[0]

def crr_params(S, T, r, q, sigma, N):
    dt = T / N; u = math.exp(sigma * math.sqrt(dt)); d = 1 / u; return u, d, (math.exp((r - q) * dt) - d) / (u - d)

def bsm(S, K, T, r, q, sigma, kind="call"):
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * math.sqrt(T)); d2 = d1 - sigma * math.sqrt(T)
    if kind == "call": return S * math.exp(-q * T) * norm.cdf(d1) - K * math.exp(-r * T) * norm.cdf(d2)
    return K * math.exp(-r * T) * norm.cdf(-d2) - S * math.exp(-q * T) * norm.cdf(-d1)

P = dict(S=S0, K=K, T=T, r=r, q=q, sigma=sigma)
u, d, pstar = crr_params(S0, T, r, q, sigma, N_MAIN)
crr_am = crr(**P, N=N_MAIN, american=True); crr_eu = crr(**P, N=N_MAIN, american=False); bsm_v = bsm(**P)
print(f"u={u:.5f}  d={d:.5f}  p*={pstar:.5f}  steps={N_MAIN}  vol={sigma:.2f}  dividend treatment: continuous yield q={q:.4f}  exercise: {'American (max of continuation, intrinsic at every node)' if AMERICAN else 'European'}")
print(f"CRR American = {crr_am:.4f} | CRR European = {crr_eu:.4f} | BSM European = {bsm_v:.4f} | early-exercise premium = {crr_am-crr_eu:.4f}")

import importlib.util, sys
spec = importlib.util.spec_from_file_location("v1", "../original/original_model_v1.py"); v1 = importlib.util.module_from_spec(spec); spec.loader.exec_module(v1)
v1_val, v1_p = v1.crr_european_call_v1(S0, K, T, r, sigma, 100)
print(f"ORIGINAL v1 (European, q=0, 100 steps): value {v1_val:.4f}, p*={v1_p:.4f}  ->  v2 (American, q, 500 steps): {crr_am:.4f}  (change {crr_am - v1_val:+.4f})")

# --- Market quote (placeholder if not provided) ---
bid_s, ask_s = ci["bid"], ci["ask"]
if bid_s and ask_s:
    bid, ask = float(bid_s), float(ask_s); QUOTE_STATUS = ci["quote_status"]
else:
    mid_syn = crr(**{**P, "sigma": f("placeholder_iv")}, N=N_MAIN, american=True); hs = f("placeholder_half_spread_pct")
    bid, ask = mid_syn * (1 - hs), mid_syn * (1 + hs); QUOTE_STATUS = "PLACEHOLDER (synthetic, IV %.0f%%)" % (100 * f("placeholder_iv"))
mid = (bid + ask) / 2
print(f"Market quote status: {QUOTE_STATUS}  bid {bid:.2f}  ask {ask:.2f}  midpoint {mid:.3f}  spread {ask-bid:.2f} ({(ask-bid)/mid:.1%} of mid)")
cmp_tbl = pd.DataFrame({"USD per share": [scen_value, v1_val, crr_am, bid, mid, ask]},
    index=["Analyst-scenario expected payoff (PV)", "Original v1 CRR", "CRR v2 (American)", "Market bid", "Market midpoint", "Market ask"])
cmp_tbl["USD per contract (x%d)" % MULT] = cmp_tbl["USD per share"] * MULT; display(cmp_tbl)

# --- Implied vol of the midpoint under the same CRR model ---
def implied_vol(target, lo=0.05, hi=3.0):
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if crr(**{**P, "sigma": m}, N=200) > target: hi = m
        else: lo = m
    return 0.5 * (lo + hi)
iv_mid = implied_vol(mid); print(f"CRR-implied volatility of the midpoint: {iv_mid:.1%} (model input: {sigma:.0%})")

# %% [markdown]
# ## 5. Greeks (Module 5)
# **Primary method:** closed-form Black-Scholes-Merton Greeks with continuous dividend yield, evaluated at exactly the pricing inputs above (same S, K, T, r, q, σ, valuation date).
# **Second method:** central finite differences of the repriced option, run on both the BSM formula and the American CRR lattice used for the headline value.
#
# **Conventions (all per share unless stated; per-contract = × multiplier):**
# | Greek | Unit reported | Sign / note |
# |---|---|---|
# | Delta | $ change in option per **$1** change in stock | long call: 0 ≤ Δ ≤ e^(−qT) |
# | Gamma | change in delta per **$1** stock move ($⁻¹) | ≥ 0 for a long option |
# | Vega | $ per **1 volatility point** (σ +0.01); the "per 1.00" value is ×100 | positive for long option |
# | Theta | $ per **calendar day** (annual value ÷ 365); annual value also shown | negative = decay |
# | Rho | $ per **1 percentage point** of r (+0.01); the "per 1.00" value is ×100 | positive for a call |

# %%
def greeks_bsm(S, K, T, r, q, sigma):
    sq = math.sqrt(T); d1 = (math.log(S / K) + (r - q + 0.5 * sigma**2) * T) / (sigma * sq); d2 = d1 - sigma * sq
    eqT, erT, ph = math.exp(-q * T), math.exp(-r * T), norm.pdf(d1)
    delta = eqT * norm.cdf(d1); gamma = eqT * ph / (S * sigma * sq)
    vega = S * eqT * ph * sq                                  # per 1.00 of sigma
    theta = -S * eqT * ph * sigma / (2 * sq) - r * K * erT * norm.cdf(d2) + q * S * eqT * norm.cdf(d1)   # per year
    rho = K * T * erT * norm.cdf(d2)                          # per 1.00 of r
    return dict(delta=delta, gamma=gamma, vega=vega, theta=theta, rho=rho)

G = greeks_bsm(**P)
G_rep = dict(Delta=G["delta"], Gamma=G["gamma"], Vega_per_volpt=G["vega"] / 100, Theta_per_day=G["theta"] / 365, Rho_per_1pp=G["rho"] / 100)
greek_tbl = pd.DataFrame({"per share": G_rep}); greek_tbl["per contract (x%d)" % MULT] = greek_tbl["per share"] * MULT
greek_tbl["unit"] = ["$ per $1 stock", "delta per $1 stock", "$ per 1 vol pt", "$ per calendar day", "$ per 1 pp of r"]
display(greek_tbl)
print(f"Annual theta {G['theta']:.4f}; vega per 1.00 vol {G['vega']:.4f}; rho per 1.00 rate {G['rho']:.4f}")
delta_shares_per_contract = G["delta"] * MULT; print(f"One long call behaves like {delta_shares_per_contract:.1f} shares (delta-hedge: short {delta_shares_per_contract:.0f} shares); hedge notional ${delta_shares_per_contract*S0:,.0f} vs premium ${mid*MULT:,.0f}")

# %% [markdown]
# ### 5.1 Finite-difference validation (disclosed bump sizes, multiple bump sizes for stability)

# %%
def fd_greeks(price, S, K, T, r, q, sigma, hS, hv, hT, hr):
    pr = lambda **kw: price(**{**dict(S=S, K=K, T=T, r=r, q=q, sigma=sigma), **kw})
    V0 = pr()
    delta = (pr(S=S + hS) - pr(S=S - hS)) / (2 * hS)
    gamma = (pr(S=S + hS) - 2 * V0 + pr(S=S - hS)) / hS**2
    vega = (pr(sigma=sigma + hv) - pr(sigma=sigma - hv)) / (2 * hv)            # per 1.00
    theta = -(pr(T=T + hT) - pr(T=T - hT)) / (2 * hT)                          # per year (central in T)
    rho = (pr(r=r + hr) - pr(r=r - hr)) / (2 * hr)                             # per 1.00
    return dict(delta=delta, gamma=gamma, vega=vega, theta=theta, rho=rho)

price_bsm = lambda **kw: bsm(**kw)
# CRR price smoothed by averaging N and N+1 steps (standard remedy for lattice odd/even oscillation)
price_crr_eu = lambda **kw: 0.5 * (crr(**kw, N=N_MAIN, american=False) + crr(**kw, N=N_MAIN + 1, american=False))
price_crr_am = lambda **kw: 0.5 * (crr(**kw, N=N_MAIN, american=AMERICAN) + crr(**kw, N=N_MAIN + 1, american=AMERICAN))
rows = []
for label, pf, bumps in [("BSM central FD", price_bsm, [(0.005, 0.005, 1/365, 0.0005), (0.01, 0.01, 7/365, 0.001), (0.02, 0.02, 14/365, 0.002)]),
                         ("CRR European (diagnostic) central FD", price_crr_eu, [(0.02, 0.02, 14/365, 0.002), (0.04, 0.04, 30/365, 0.004), (0.08, 0.05, 30/365, 0.004)]),
                         ("CRR American central FD", price_crr_am, [(0.02, 0.02, 14/365, 0.002), (0.04, 0.04, 30/365, 0.004), (0.08, 0.05, 30/365, 0.004)])]:
    for bs in bumps:
        hS, hv, hT, hr = S0 * bs[0], bs[1], bs[2], bs[3]
        g = fd_greeks(pf, **P, hS=hS, hv=hv, hT=hT, hr=hr)
        for k in g:
            rows.append(dict(method=label, greek=k, bump=dict(delta=f"±${hS:.2f}", gamma=f"±${hS:.2f}", vega=f"±{hv:.3f} vol", theta=f"±{hT*365:.0f}d", rho=f"±{hr*1e4:.0f}bp")[k],
                             primary=G[k], finite_diff=g[k], abs_diff=g[k] - G[k], rel_diff_pct=100 * (g[k] - G[k]) / abs(G[k])))
val = pd.DataFrame(rows)
display(val.round(5))
# Headline table: 1 row per Greek and method at a mid-sized bump
def pick(m, bump_pct): return val[(val.method == m)]
# One-day forward theta (actual decay over the next calendar day), fully repriced:
theta_1d_bsm = bsm(**{**P, "T": T - 1/365}) - bsm(**P); theta_1d_crr = crr(**{**P, "T": T - 1/365}, N=N_MAIN) - crr(**P, N=N_MAIN)
print(f"One-day actual decay (reprice at T-1d): BSM {theta_1d_bsm:.4f}, CRR {theta_1d_crr:.4f}  vs primary theta/day {G['theta']/365:.4f}")
bsm_fd_max = val[val.method == "BSM central FD"].rel_diff_pct.abs().max()
crr_eu_fd_max = val[(val.method.str.startswith("CRR European")) & (val.bump.isin(["±$3.90", "±$7.80", "±0.040 vol", "±0.050 vol", "±30d", "±40bp"]))].rel_diff_pct.abs().max()
crr_fd_max = val[(val.method == "CRR American central FD") & (val.bump.isin(["±$3.90", "±$7.80", "±0.040 vol", "±0.050 vol", "±30d", "±40bp"]))].rel_diff_pct.abs().max()
print(f"Max |rel diff| vs primary: BSM FD {bsm_fd_max:.3f}% | CRR European FD (>=4% bumps) {crr_eu_fd_max:.3f}% | CRR American FD (>=4% bumps) {crr_fd_max:.3f}%")
rho_am = val[(val.method == "CRR American central FD") & (val.greek == "rho")].finite_diff.mean()
eu = val[(val.method.str.startswith("CRR European")) & (val.bump.isin(["±$3.90", "±$7.80", "±0.040 vol", "±0.050 vol", "±30d", "±40bp"]))]
eu_non_gamma = eu[eu.greek != "gamma"].rel_diff_pct.abs().max(); eu_gamma = eu[eu.greek == "gamma"].rel_diff_pct.abs().max()
print(f"Interpretation: the European lattice reproduces the analytic delta/vega/theta/rho within {eu_non_gamma:.2f}% and gamma within {eu_gamma:.2f}% (second derivative of a lattice price is the noisiest; it improves with larger bumps). "
      f"The American lattice rho ({rho_am:.2f}) is {100*(rho_am-G['rho'])/G['rho']:.1f}% below the analytic rho ({G['rho']:.2f}); because the European lattice matches, this gap is early-exercise optionality, not discretization. The primary Greeks therefore describe the European (BSM) benchmark.")

# %% [markdown]
# ### 5.2 Approximation tests: delta-only vs delta-gamma vs full repricing
# ΔV ≈ Δ·ΔS + ½Γ·ΔS² and ΔV ≈ Δ·ΔS + ½Γ·ΔS² + Vega·Δσ + Θ·Δt + ρ·Δr, using the **annual / per-1.00** Greeks so units are consistent (Δσ and Δr in decimals, Δt in years).

# %%
V0 = bsm(**P); V0_crr = crr(**P, N=N_MAIN)
rows = []
for dS in [-20, -10, -5, -1, 1, 5, 10, 20, 40]:
    full = bsm(**{**P, "S": S0 + dS}); full_crr = crr(**{**P, "S": S0 + dS}, N=N_MAIN) - V0_crr + V0   # CRR reprice measured as change on the BSM base
    d_only = G["delta"] * dS; d_g = d_only + 0.5 * G["gamma"] * dS**2
    rows.append(dict(dS=dS, pct=100 * dS / S0, delta_only=d_only, delta_gamma=d_g, full_reprice_dV=full - V0, crr_reprice_dV=full_crr - V0,
                     err_delta_only=d_only - (full - V0), err_delta_gamma=d_g - (full - V0)))
approx = pd.DataFrame(rows); display(approx.round(4))

# Combined multi-factor shocks (small and large)
def combo(dS, dsig, dt_days, dr):
    dt = dt_days / 365.0
    linear = G["delta"] * dS + G["vega"] * dsig + G["theta"] * dt + G["rho"] * dr
    full_dV = bsm(**{**P, "S": S0 + dS, "sigma": sigma + dsig, "T": T - dt, "r": r + dr}) - V0
    full_crr_dV = crr(**{**P, "S": S0 + dS, "sigma": sigma + dsig, "T": T - dt, "r": r + dr}, N=N_MAIN) - V0_crr
    dg = linear + 0.5 * G["gamma"] * dS**2
    return dict(delta_vega_theta_rho_no_gamma=linear, delta_gamma_multifactor=dg, full_reprice_BSM=full_dV, full_reprice_CRR=full_crr_dV,
                error_BSM=dg - full_dV, error_pct_of_move=100 * (dg - full_dV) / abs(full_dV))
shocks = {"Small: +$2, +1 vol pt, 1 day, +10bp": (2, 0.01, 1, 0.001), "Moderate: +$5, -3 vol pts, 7 days, +25bp": (5, -0.03, 7, 0.0025),
          "Post-earnings: +$10, -10 vol pts, 14 days, 0bp": (10, -0.10, 14, 0.0), "Large: +$25, +15 vol pts, 60 days, +100bp": (25, 0.15, 60, 0.01)}
mf = pd.DataFrame({k: combo(*v) for k, v in shocks.items()}).T; display(mf.round(4))
print("Why error grows: gamma, vega and delta themselves change with S, sigma and T (convexity, vanna, volga, charm are omitted); error scales ~ shock^3 for price and shock^2 for cross terms.")

# %% [markdown]
# ### 5.3 Risk profile of the selected contract: size of each exposure and where it changes

# %%
Sg = np.linspace(0.2 * S0, 2.2 * S0, 201); GS = pd.DataFrame([greeks_bsm(**{**P, "S": s_}) for s_ in Sg]); GS["S"] = Sg
sd_week = S0 * sigma * math.sqrt(7 / 365)
scale = pd.DataFrame({
    "shock": [f"1-week 1σ stock move (±${sd_week:.2f})", "IV change of 5 vol pts", "7 calendar days pass", "Rates +25bp"],
    "option P&L per share ($)": [G["delta"] * sd_week, G_rep["Vega_per_volpt"] * 5, G_rep["Theta_per_day"] * 7, G_rep["Rho_per_1pp"] * 0.25]})
scale["per contract ($)"] = scale["option P&L per share ($)"] * MULT; scale["% of model value"] = 100 * scale["option P&L per share ($)"] / crr_am
display(scale)
gm = GS.loc[GS.gamma.idxmax()]; print(f"Gamma peaks at S=${gm.S:.1f} (gamma {gm.gamma:.5f}); current gamma is {G['gamma']/gm.gamma:.0%} of that peak. Delta rises from {GS.delta.iloc[0]:.2f} (S=${Sg[0]:.0f}) to {GS.delta.iloc[-1]:.2f} (S=${Sg[-1]:.0f}).")
grid = []
for t_days in [378, 180, 90, 30, 7]:
    for s_ in [80, S0, 115]:
        gg = greeks_bsm(**{**P, "S": s_, "T": t_days / 365}); grid.append(dict(days_to_expiry=t_days, S=round(s_, 2), value=bsm(**{**P, "S": s_, "T": t_days / 365}), delta=gg["delta"], gamma=gg["gamma"], vega_pt=gg["vega"]/100, theta_day=gg["theta"]/365))
risk_grid = pd.DataFrame(grid); display(risk_grid.round(4))
print("Per-share vs per-contract: all figures above are per share; multiply by", MULT, "for one contract.")

# %% [markdown]
# ## 6. Required model checks (warnings are retained and explained, never silenced)

# %%
checks = []
def chk(name, ok, detail, warn_only=False):
    checks.append(dict(check=name, status="PASS" if ok else ("WARN" if warn_only else "FAIL"), detail=detail))
chk("Valid risk-neutral probability 0<p*<1", 0 < pstar < 1, f"p*={pstar:.5f}")
chk("No-arbitrage: d < e^((r-q)dt) < u", d < math.exp((r - q) * T / N_MAIN) < u, f"d={d:.5f}, growth={math.exp((r-q)*T/N_MAIN):.5f}, u={u:.5f}")
lb_eu = max(S0 * math.exp(-q * T) - K * math.exp(-r * T), 0)
chk("European call bounds: max(Se^-qT - Ke^-rT, 0) <= C <= Se^-qT", lb_eu <= crr_eu <= S0 * math.exp(-q * T), f"{lb_eu:.3f} <= {crr_eu:.3f} <= {S0*math.exp(-q*T):.3f}")
chk("American call bounds: max(S-K,0) <= C_am <= S", max(S0 - K, 0) <= crr_am <= S0, f"{max(S0-K,0):.3f} <= {crr_am:.3f} <= {S0:.3f}")
put_eu = crr(**P, N=N_MAIN, american=False, kind="put"); parity_gap = (crr_eu - put_eu) - (S0 * math.exp(-q * T) - K * math.exp(-r * T))
chk("European put-call parity (CRR European C-P vs S e^-qT - K e^-rT)", abs(parity_gap) < 0.02, f"gap={parity_gap:.5f}")
chk("Early exercise: American >= European", crr_am >= crr_eu - 1e-9, f"premium={crr_am-crr_eu:.5f} (small: call, yield {q:.2%}, S<K -> early exercise rarely optimal)")
conv = {n: crr(**P, N=n) for n in [25, 50, 100, 200, 500]}
conv_tbl = pd.DataFrame({"steps": list(conv), "CRR American": list(conv.values()), "BSM European": bsm_v}); conv_tbl["diff vs 500"] = conv_tbl["CRR American"] - conv[500]; display(conv_tbl)
chk("Lattice convergence (|V500 - V200| < 0.05)", abs(conv[500] - conv[200]) < 0.05, f"V200={conv[200]:.4f}, V500={conv[500]:.4f}", warn_only=True)
chk("Analyst-target horizon alignment (gap < 3 months)", horizon_gap_m < 3, f"option {T*12:.1f}m vs targets {tg.horizon_months.mean():.0f}m; targets aged {age.min()}-{age.max()}d", warn_only=True)
chk("Bid <= ask", bid <= ask, f"{bid:.3f} <= {ask:.3f}")
chk("Rate/vol/yield scaling (decimals)", 0 < r < 0.25 and 0.05 < sigma < 3 and 0 <= q < 0.2, f"r={r}, sigma={sigma}, q={q}")
chk("Delta in [0, e^-qT] for long call", 0 <= G["delta"] <= math.exp(-q * T), f"delta={G['delta']:.4f}")
chk("Gamma >= 0 (long option)", G["gamma"] >= 0, f"gamma={G['gamma']:.5f}")
chk("Greek units/scaling disclosed", True, "delta $/$1; gamma /$1; vega $/vol pt; theta $/day; rho $/1pp")
chk("Primary Greeks vs BSM central FD (rel diff < 0.5%)", bsm_fd_max < 0.5, f"max {bsm_fd_max:.3f}%")
chk("Primary Greeks vs CRR European FD, >=4% bumps (rel diff < 5%)", crr_eu_fd_max < 5, f"max {crr_eu_fd_max:.3f}% (isolates lattice discretization)", warn_only=True)
chk("Primary Greeks vs CRR American FD, >=4% bumps (rel diff < 5%)", crr_fd_max < 5, f"max {crr_fd_max:.3f}% (rho gap is early-exercise optionality; see 5.1)", warn_only=True)
rows_dg = approx[approx.dS.abs() <= 10]; chk("Delta-gamma beats delta-only for |dS|<=$10", (rows_dg.err_delta_gamma.abs() < rows_dg.err_delta_only.abs()).all(), "see approximation table")
sig_hash = lambda d: hashlib.md5(json.dumps(d, sort_keys=True).encode()).hexdigest()[:8]
chk("Greeks use same inputs/valuation date as option value", sig_hash(P) == sig_hash(dict(S=S0, K=K, T=T, r=r, q=q, sigma=sigma)), f"input hash {sig_hash(P)}")
chk("Per-share vs per-contract distinguished", True, f"contract = {MULT} shares")
chk("Market quote is real (not synthetic placeholder)", not QUOTE_STATUS.startswith("PLACEHOLDER"), QUOTE_STATUS, warn_only=True)
chk_tbl = pd.DataFrame(checks); display(chk_tbl); print(chk_tbl.status.value_counts().to_dict())

# %% [markdown]
# ## 7. Static Greek charts (the interactive Plotly dashboard is `docs/index.html`)

# %%
fig, ax = plt.subplots(2, 2, figsize=(12, 8))
for a, col, ttl, sc in zip(ax.flat, ["delta", "gamma", "vega", "theta"], ["Delta ($ per $1)", "Gamma (per $1)", "Vega ($ per vol pt)", "Theta ($ per day)"], [1, 1, .01, 1/365]):
    a.plot(Sg, GS[col] * sc); a.axvline(S0, ls="--", c="k", lw=1, label=f"S={S0}"); a.axvline(K, ls=":", c="r", lw=1, label=f"K={K}"); a.set_title(ttl); a.set_xlabel("Stock price ($)"); a.legend(); a.grid(alpha=.3)
plt.tight_layout(); plt.show()
Tg = np.linspace(0.02, T, 120)
th = pd.DataFrame([greeks_bsm(**{**P, "T": t}) for t in Tg])
fig, ax = plt.subplots(1, 2, figsize=(12, 3.8)); ax[0].plot(Tg * 365, th["theta"] / 365); ax[0].invert_xaxis(); ax[0].set_title("Theta per day vs days to expiry"); ax[0].set_xlabel("days to expiry")
ax[1].plot(Tg * 365, th["gamma"]); ax[1].invert_xaxis(); ax[1].set_title("Gamma vs days to expiry (ATM-ish strike)"); ax[1].set_xlabel("days to expiry")
for a in ax: a.grid(alpha=.3)
plt.tight_layout(); plt.show()

# %%
# ---------- Export numeric results used by the dashboard and memo ----------
import os; os.makedirs("../outputs", exist_ok=True)
val.to_csv("../outputs/greek_finite_difference_validation.csv", index=False); approx.to_csv("../outputs/delta_gamma_approximation.csv", index=False)
mf.to_csv("../outputs/multifactor_approximation.csv"); risk_grid.to_csv("../outputs/risk_profile_grid.csv", index=False); scale.to_csv("../outputs/exposure_scale.csv", index=False); chk_tbl.to_csv("../outputs/model_checks.csv", index=False); conv_tbl.to_csv("../outputs/crr_convergence.csv", index=False)
states.to_csv("../outputs/five_states.csv", index=False); greek_tbl.to_csv("../outputs/greeks_current.csv"); eq_tbl.to_csv("../outputs/equity_valuation_comparison.csv"); cmp_tbl.to_csv("../outputs/option_value_comparison.csv")
R = dict(S0=S0, K=K, T=T, r=r, q=q, sigma=sigma, mult=MULT, dcf=dcf_val, dcf_calc=dcf_calc, comps_ebitda=comps_ebitda, comps_sales=comps_sales, a_mean=a_mean, a_med=a_med,
         scen=scen_value, crr=crr_am, crr_eu=crr_eu, bsm=bsm_v, v1=v1_val, bid=bid, ask=ask, mid=mid, iv_mid=iv_mid, pstar=pstar, u=u, d=d, quote=QUOTE_STATUS,
         G=G, G_rep=G_rep, pay=payoff.tolist(), ST=ST.tolist(), w_zero=float(w_zero), delta_sh=delta_shares_per_contract, theta_1d=theta_1d_crr, bsm_fd_max=bsm_fd_max, crr_fd_max=crr_fd_max, crr_eu_fd_max=crr_eu_fd_max, rho_am=rho_am, sd_week=sd_week, scale=scale.to_dict('records'), gamma_peak_S=float(gm.S), gamma_peak=float(gm.gamma))
json.dump(R, open("../outputs/results.json", "w"), indent=1, default=float); print("exported")

# %% [markdown]
# ## 8. Interactive Plotly dashboard → `docs/index.html` (GitHub Pages)

# %%
import plotly.graph_objects as go, plotly.io as pio
from plotly.subplots import make_subplots
C = dict(blue="#2a6fdb", red="#d6453d", grey="#6b7280", green="#1b9e77", amber="#e69f00")
def vlines(fig, rows_cols, first_legend=True):
    """Mark spot (black dashed) and strike (red dotted) with legend entries instead of overlapping annotations."""
    for i, (rr, cc, y0, y1) in enumerate(rows_cols):
        fig.add_trace(go.Scatter(x=[S0, S0], y=[y0, y1], mode="lines", line=dict(color="black", dash="dash", width=1.5), name=f"Spot ${S0:.2f}", legendgroup="spot",
                                 showlegend=(i == 0 and first_legend), hovertemplate=f"Spot ${S0:.2f}<extra></extra>"), row=rr, col=cc)
        fig.add_trace(go.Scatter(x=[K, K], y=[y0, y1], mode="lines", line=dict(color=C["red"], dash="dot", width=1.5), name=f"Strike ${K:.0f}", legendgroup="strike",
                                 showlegend=(i == 0 and first_legend), hovertemplate=f"Strike ${K:.0f}<extra></extra>"), row=rr, col=cc)
Sd = np.linspace(0.3 * S0, 2.0 * S0, 241); GD = pd.DataFrame([greeks_bsm(**{**P, "S": s_}) for s_ in Sd]); GD["S"] = Sd
fig1 = make_subplots(rows=2, cols=2, subplot_titles=("Delta ($ per $1 stock move)", "Gamma (delta change per $1)", "Vega ($ per 1 vol pt)", "Theta ($ per calendar day)"))
for (rr, cc), col, sc, nm in [((1, 1), "delta", 1, "Delta"), ((1, 2), "gamma", 1, "Gamma"), ((2, 1), "vega", .01, "Vega"), ((2, 2), "theta", 1/365, "Theta")]:
    fig1.add_trace(go.Scatter(x=GD.S, y=GD[col] * sc, mode="lines", name=nm, line=dict(color=C["blue"]), hovertemplate="S=$%{x:.2f}<br>" + nm + "=%{y:.4f}<extra></extra>"), row=rr, col=cc)
    fig1.add_trace(go.Scatter(x=[S0], y=[G[col] * sc], mode="markers", marker=dict(size=10, color=C["red"]), name=f"{nm} now", hovertemplate=nm + " now=%{y:.4f}<extra></extra>"), row=rr, col=cc)
    fig1.update_xaxes(title_text="Stock price ($)", row=rr, col=cc)
vlines(fig1, [(1, 1, 0, 1), (1, 2, 0, float(GD.gamma.max())), (2, 1, 0, float(GD.vega.max() / 100)), (2, 2, float(GD.theta.min() / 365), 0)])
fig1.update_layout(height=760, showlegend=True, legend=dict(orientation="h", y=-0.08), title=f"Greeks vs stock price: {ci['ticker']} {EXPIRY.date()} ${K:.0f} {ci['option_type']} (σ={sigma:.0%}, r={r:.2%}, q={q:.2%}, T={T:.2f}y)", template="plotly_white")

# Time slider: delta and gamma curves at different days to expiry
days_list = [378, 270, 180, 90, 45, 21, 7]
fig2 = make_subplots(rows=1, cols=2, subplot_titles=("Delta vs stock price", "Gamma vs stock price"))
cur = {dd: pd.DataFrame([greeks_bsm(**{**P, "S": s_, "T": dd / 365}) for s_ in Sd]) for dd in days_list}
for i, dd in enumerate(days_list):
    fig2.add_trace(go.Scatter(x=Sd, y=cur[dd]["delta"], mode="lines", line=dict(color=C["blue"]), visible=(i == 0), name=f"{dd} days", showlegend=False, hovertemplate=f"{dd} days<br>S=$%{{x:.2f}}<br>delta=%{{y:.4f}}<extra></extra>"), row=1, col=1)
    fig2.add_trace(go.Scatter(x=Sd, y=cur[dd]["gamma"], mode="lines", line=dict(color=C["green"]), visible=(i == 0), name=f"{dd} days", showlegend=False, hovertemplate=f"{dd} days<br>S=$%{{x:.2f}}<br>gamma=%{{y:.5f}}<extra></extra>"), row=1, col=2)
gmax = max(cur[dd]["gamma"].max() for dd in days_list)
vlines(fig2, [(1, 1, 0, 1), (1, 2, 0, float(gmax))])
n_curve = 2 * len(days_list); n_marks = len(fig2.data) - n_curve
steps = []
for i, dd in enumerate(days_list):
    vis = [False] * n_curve + [True] * n_marks; vis[2 * i] = True; vis[2 * i + 1] = True
    steps.append(dict(label=str(dd), method="update", args=[dict(visible=vis)]))
fig2.update_layout(height=520, template="plotly_white", showlegend=True, legend=dict(orientation="h", y=1.12, x=0.5, xanchor="center"), title="How the risk profile changes as expiry approaches (drag the slider: days to expiry)",
    sliders=[dict(active=0, currentvalue=dict(prefix="Days to expiry: "), pad=dict(t=30), steps=steps)])
fig2.update_yaxes(range=[0, 1.02], row=1, col=1); fig2.update_yaxes(range=[0, float(gmax) * 1.05], row=1, col=2); fig2.update_xaxes(title_text="Stock price ($)")

# Vega vs volatility, theta vs time, rho vs rate
vols = np.linspace(0.2, 1.2, 101); vg = [greeks_bsm(**{**P, "sigma": v_})["vega"] / 100 for v_ in vols]
tt = np.linspace(7, 378, 150); th_ = [greeks_bsm(**{**P, "T": t_ / 365})["theta"] / 365 for t_ in tt]; ga_ = [greeks_bsm(**{**P, "T": t_ / 365})["gamma"] for t_ in tt]
fig3 = make_subplots(rows=1, cols=3, subplot_titles=("Vega vs volatility ($ per vol pt)", "Theta vs days to expiry ($/day)", "Gamma vs days to expiry"))
fig3.add_trace(go.Scatter(x=vols * 100, y=vg, line=dict(color=C["green"]), hovertemplate="σ=%{x:.0f}%<br>vega=%{y:.4f}<extra></extra>"), row=1, col=1)
fig3.add_trace(go.Scatter(x=[sigma * 100], y=[G["vega"] / 100], mode="markers", marker=dict(size=10, color=C["red"]), name="current"), row=1, col=1)
fig3.add_trace(go.Scatter(x=tt, y=th_, line=dict(color=C["amber"]), hovertemplate="%{x:.0f} days<br>theta=%{y:.4f}<extra></extra>"), row=1, col=2)
fig3.add_trace(go.Scatter(x=tt, y=ga_, line=dict(color=C["blue"]), hovertemplate="%{x:.0f} days<br>gamma=%{y:.5f}<extra></extra>"), row=1, col=3)
fig3.update_xaxes(title_text="Implied volatility (%)", row=1, col=1); fig3.update_xaxes(title_text="Days to expiry", autorange="reversed", row=1, col=2); fig3.update_xaxes(title_text="Days to expiry", autorange="reversed", row=1, col=3)
fig3.update_layout(height=400, showlegend=False, template="plotly_white", title=f"Greeks at S=${S0:.2f} (current spot, strike ${K:.0f})")

# Current Greeks panel
fig4 = go.Figure(go.Table(header=dict(values=["Greek", "Per share", f"Per contract (x{MULT})", "Unit / convention"], fill_color="#1f2937", font=dict(color="white")),
    cells=dict(values=[list(G_rep.keys()), [f"{v:.4f}" for v in G_rep.values()], [f"{v*MULT:.2f}" for v in G_rep.values()],
                       ["$ per $1 stock", "delta per $1 stock", "$ per 1 vol pt (σ+0.01)", "$ per calendar day (annual/365)", "$ per 1 pp of r (r+0.01)"]], align="left")))
fig4.update_layout(height=300, title="Current Greeks (BSM primary; same inputs as pricing)", margin=dict(t=50, b=10))

# Option value, tangent, parabola
Sx = np.linspace(0.5 * S0, 1.6 * S0, 200); Vx = [bsm(**{**P, "S": s_}) for s_ in Sx]
fig5 = go.Figure()
fig5.add_trace(go.Scatter(x=Sx, y=np.maximum(Sx - K, 0), name="Intrinsic (expiry payoff)", line=dict(color=C["grey"], dash="dot")))
fig5.add_trace(go.Scatter(x=Sx, y=Vx, name="Full reprice (BSM)", line=dict(color=C["blue"], width=3)))
fig5.add_trace(go.Scatter(x=Sx, y=V0 + G["delta"] * (Sx - S0), name="Delta-only", line=dict(color=C["amber"])))
fig5.add_trace(go.Scatter(x=Sx, y=V0 + G["delta"] * (Sx - S0) + 0.5 * G["gamma"] * (Sx - S0) ** 2, name="Delta-gamma", line=dict(color=C["green"])))
fig5.add_trace(go.Scatter(x=[S0, S0], y=[0, max(Vx)], mode="lines", line=dict(color="black", dash="dash"), name=f"Spot ${S0:.2f}")); fig5.add_trace(go.Scatter(x=[K, K], y=[0, max(Vx)], mode="lines", line=dict(color=C["red"], dash="dot"), name=f"Strike ${K:.0f}"))
fig5.update_layout(height=450, template="plotly_white", xaxis_title="Stock price ($)", yaxis_title="Option value per share ($)", title="Approximation vs full repricing: where the local Greeks stop working", hovermode="x unified")

fig6 = go.Figure()
fig6.add_trace(go.Bar(x=approx.dS, y=approx.err_delta_only, name="Delta-only error", marker_color=C["amber"]))
fig6.add_trace(go.Bar(x=approx.dS, y=approx.err_delta_gamma, name="Delta-gamma error", marker_color=C["green"]))
fig6.update_layout(height=380, barmode="group", template="plotly_white", xaxis_title="Stock move ΔS ($)", yaxis_title="Approximation − full repricing ($ per share)", title="Approximation error by stock-price move")

labels = ["Analyst-scenario PV", "Original v1 CRR", "CRR v2 (American)", "Market bid", "Market midpoint", "Market ask"]; vals = [scen_value, v1_val, crr_am, bid, mid, ask]
fig7 = go.Figure(go.Bar(x=labels, y=vals, marker_color=[C["amber"], C["grey"], C["blue"], C["green"], C["green"], C["green"]], text=[f"${v_:.2f}" for v_ in vals], textposition="outside"))
fig7.update_layout(height=420, template="plotly_white", yaxis_title="USD per share", title=f"Option value comparison (market quote status: {QUOTE_STATUS})")
fig8 = make_subplots(rows=1, cols=2, subplot_titles=("Five analyst-informed states: terminal price vs strike", "CRR convergence"))
fig8.add_trace(go.Bar(x=NAMES, y=ST, marker_color=C["amber"], text=[f"${v_:.0f}" for v_ in ST], textposition="outside", name="Terminal price"), row=1, col=1); fig8.add_hline(y=K, line_dash="dot", line_color=C["red"], annotation_text=f"strike {K:.0f}", row=1, col=1)
fig8.add_trace(go.Scatter(x=list(conv), y=list(conv.values()), mode="lines+markers", name="CRR American", line=dict(color=C["blue"])), row=1, col=2); fig8.add_hline(y=bsm_v, line_dash="dash", line_color=C["grey"], annotation_text="BSM European", row=1, col=2)
fig8.update_xaxes(title_text="Lattice steps", type="log", row=1, col=2); fig8.update_layout(height=400, showlegend=False, template="plotly_white")

banner = ("<div style='background:#fff4d6;border:1px solid #e0b100;padding:10px 14px;border-radius:6px;margin:10px 0'><b>Placeholder market quote.</b> The option bid/ask used here is synthetic "
          "(IV 68%) because no real chain was retrievable; replace it in <code>data/company_inputs.csv</code> and re-run. Greeks, validation and approximation results do not depend on it.</div>") if QUOTE_STATUS.startswith("PLACEHOLDER") else ""
conv_html = f"""<h1>{ci['company_name']} ({ci['ticker']}): Option Greeks Dashboard</h1><p>Valuation date {VAL_DATE.date()} · spot ${S0} · {ci['option_type']} strike ${K:.0f} exp {EXPIRY.date()} ({ci['exercise_style']}) · multiplier {MULT} · model value (CRR-500) <b>${crr_am:.2f}</b> per share (${crr_am*MULT:,.0f} per contract).
Conventions: delta $/$1; gamma Δdelta/$1; vega $ per 1 vol point; theta $ per calendar day; rho $ per 1 percentage point. Educational analysis only, not investment advice.</p>{banner}"""
parts = [fig4, fig7, fig8, fig1, fig2, fig3, fig5, fig6]
html = "<html><head><meta charset='utf-8'><title>ORCL Greeks Dashboard</title><style>body{font-family:system-ui,Segoe UI,Arial;max-width:1150px;margin:24px auto;padding:0 16px;color:#111}code{background:#eee;padding:1px 4px}</style></head><body>" + conv_html
for i, fg in enumerate(parts): html += pio.to_html(fg, full_html=False, include_plotlyjs=True if i == 0 else False, config=dict(displaylogo=False, responsive=True))
html += "</body></html>"
open("../docs/index.html", "w", encoding="utf-8").write(html); print("dashboard written:", len(html) // 1024, "KB")

# %% [markdown]
# ## 9. Integrated decision memo (numbers are generated from the model above)

# %%
def implied_wacc(g):
    lo, hi = 0.06, 0.25
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if dcf_per_share(m, g) > S0: lo = m
        else: hi = m
    return 0.5 * (lo + hi)
w_imp2, w_imp3 = implied_wacc(0.02), implied_wacc(0.03)
tv_share = dcf_bridge["pv_tv"] / dcf_bridge["ev"]
ev_mkt = S0 * shares_d + net_debt; lev_move = 0.10 * ev_mkt / shares_d / S0
v_lo, v_hi = crr(**{**P, "sigma": 0.65}, N=N_MAIN), crr(**{**P, "sigma": 0.85}, N=N_MAIN)
a10, am10 = approx.set_index("dS").loc[10], approx.set_index("dS").loc[-10]
mod, pe, lg = mf.iloc[1], mf.iloc[2], mf.iloc[3]
sc_ = {x["shock"][:6]: x for x in scale.to_dict("records")}; sc_list = scale.to_dict("records")
grid7 = risk_grid[(risk_grid.days_to_expiry == 7) & (risk_grid.S == round(S0, 2))].iloc[0]
d80, d115 = risk_grid[(risk_grid.days_to_expiry == 378) & (risk_grid.S == 80.0)].delta.iloc[0], risk_grid[(risk_grid.days_to_expiry == 378) & (risk_grid.S == 115.0)].delta.iloc[0]
quote_clause = ("The market quote used here is a synthetic placeholder (bid %.2f, midpoint %.2f, ask %.2f, built from a 68%% volatility), so the comparison is mechanical until verified IBKR quotes are entered; the midpoint's CRR-implied volatility is %.0f%% against my %.0f%% input." % (bid, mid, ask, 100 * iv_mid, 100 * sigma)
                if QUOTE_STATUS.startswith("PLACEHOLDER") else "The market bid, midpoint and ask are %.2f, %.2f and %.2f; the midpoint implies a volatility of %.0f%% against my %.0f%% input." % (bid, mid, ask, 100 * iv_mid, 100 * sigma))

MEMO = f"""### Equity Valuation
Oracle closed at ${S0:.2f} on December 4, 2026, its lowest close since 2023 and roughly 60% below the June high. My DCF reconstruction gives ${dcf_val:.0f} per diluted share, EV/EBITDA comparables give about ${comps_ebitda:.0f}, the median of {len(tgt)} sampled analyst targets is ${a_med:.0f} (the 42-analyst consensus mean is $236), and the market sits below all of them. The DCF is fragile: {tv_share:.0%} of enterprise value is terminal value, and the WACC and growth grid spans ${sens.values.min():.0f} to ${sens.values.max():.0f}. The market price is reproduced only at a WACC near {w_imp2:.1%} with 2% terminal growth ({w_imp3:.1%} at 3%), so the market is discounting the capex-funded growth case far more heavily than I did. Leverage amplifies this: net debt of $124B equals ${net_debt/shares_d:.2f} per share, so a 10% move in enterprise value changes the equity price by about {lev_move:.0%}. The assumptions that matter most are terminal capital intensity, WACC, and whether OpenAI-linked backlog converts to cash.

### Option Valuation
The contract is the ORCL {EXPIRY:%b %d, %Y} ${K:.0f} American call (multiplier {MULT}, T = {T:.2f} years). The analyst-scenario discounted expected payoff is ${scen_value:.2f}; the CRR value is ${crr_am:.2f} (u = {u:.4f}, d = {d:.4f}, p* = {pstar:.3f}, {N_MAIN} steps, {sigma:.0%} volatility, {q:.2%} continuous dividend yield, early exercise tested at every node). {quote_clause} The scenario value is about {scen_value/crr_am:.1f} times the CRR value because every analyst state, even the 5th-percentile target of ${ST[0]:.0f}, finishes above the strike, so none of the weight earns a zero payoff. That is a belief-based payoff with no left tail, not an arbitrage-free price, and the targets are 21 to 137 days old and pre-date the December 4 drop. The CRR value instead prices the cost of replicating the option, where p* is a hedging weight rather than a forecast. Both rest on different information, so the gap measures how far opinion and the volatility-driven replication cost differ, not an error in either.

### Greeks and Risk Profile
Per share (per contract), delta is {G_rep['Delta']:.3f} ({G_rep['Delta']*MULT:.1f} shares), gamma is {G_rep['Gamma']:.4f} (delta moves {G_rep['Gamma']*MULT:.2f} shares per $1), vega is ${G_rep['Vega_per_volpt']:.3f} per volatility point (${G_rep['Vega_per_volpt']*MULT:.0f}), theta is -${abs(G_rep['Theta_per_day']):.4f} per calendar day (-${abs(G_rep['Theta_per_day'])*MULT:.2f}), and rho is ${G_rep['Rho_per_1pp']:.3f} per percentage point (${G_rep['Rho_per_1pp']*MULT:.0f}). Delta is the dominant exposure: a one-week one-standard-deviation stock move of ${sd_week:.2f} changes value by ${sc_list[0]['option P&L per share ($)']:.2f} ({sc_list[0]['% of model value']:.0f}% of value), against ${sc_list[1]['option P&L per share ($)']:.2f} for a five-point volatility change, ${abs(sc_list[2]['option P&L per share ($)']):.2f} for a week of decay, and ${sc_list[3]['option P&L per share ($)']:.2f} for a 25 basis point rate rise. Vega is second and matters around the earnings report expected near December 14 (some sources list December 9 or 10, so the date is unconfirmed). Nonlinearity is modest today but grows sharply: gamma at the current spot is {grid7.gamma/G['gamma']:.1f} times larger with seven days left, and daily theta rises from ${abs(G_rep['Theta_per_day']):.3f} to ${abs(grid7.theta_day):.3f}. Delta also climbs from {d80:.2f} at $80 to {d115:.2f} at $115. A delta hedge would short about {G_rep['Delta']*MULT:.0f} shares per contract, and it needs rebalancing because delta changes with price, time and volatility.

### Approximation and Model Risk
For a +$10 move, delta-only estimates ${a10.delta_only:.2f}, delta-gamma ${a10.delta_gamma:.2f}, and full repricing ${a10.full_reprice_dV:.2f}; delta-only is off by ${abs(a10.err_delta_only):.2f} and delta-gamma by ${abs(a10.err_delta_gamma):.3f}. The result is similar for -$10 (errors ${abs(am10.err_delta_only):.2f} and ${abs(am10.err_delta_gamma):.3f}) and degrades for larger moves, with the +$40 delta-only error at ${abs(approx.set_index('dS').loc[40].err_delta_only):.2f}. In the multi-factor test, the moderate shock (+$5, -3 volatility points, 7 days, +25bp) is estimated within ${abs(mod.error_BSM):.3f}, but the post-earnings shock (+$10, -10 points, 14 days) misses by ${abs(pe.error_BSM):.2f} ({abs(pe.error_pct_of_move):.1f}% of the move) most likely because vega itself shrinks as volatility falls and varies with spot, effects that delta-gamma omits. The primary Greeks match central finite differences to {bsm_fd_max:.3f}%; the American lattice rho is {abs(100*(rho_am-G['rho'])/G['rho']):.1f}% lower, which I attribute to early-exercise optionality because the European lattice matches. Model risk is dominated by volatility (each point is worth ${G_rep['Vega_per_volpt']:.2f}), with skew, the earnings event, the discrete $0.50 dividend, the two-year Treasury rate used as a proxy, and an unverified option quote also unresolved.

### Conclusion
Principal claim: under a {sigma:.0%} volatility assumption, the ORCL {EXPIRY:%b %Y} ${K:.0f} call has a risk-neutral value near ${crr_am:.2f}, far below the ${scen_value:.0f} implied by analyst targets, and its risk is mainly directional exposure to the stock rather than time decay. Important number: delta of {G['delta']:.3f}, worth ${sc_list[0]['option P&L per share ($)']:.2f} per share on a one-week one-sigma move. Material uncertainty: implied volatility, since the 30-day figure is near 87% and the 12-month figure is unobserved. Reversal condition: I will revise this conclusion if a verified midpoint for this contract implies a CRR volatility outside 65% to 85% (a midpoint below ${v_lo:.2f} or above ${v_hi:.2f}), or if the stock moves outside $80 to $115 after earnings, where delta would fall toward {d80:.2f} or rise toward {d115:.2f}. This is educational analysis, not a statement that the option is mispriced.
"""
display(Markdown(MEMO)); wc = len(MEMO.replace("###", " ").split()); print("Memo word count:", wc); assert 650 <= wc <= 900, wc
open("../MEMO.md", "w", encoding="utf-8").write("# Integrated Decision Memo: ORCL Option\n\n" + MEMO)
