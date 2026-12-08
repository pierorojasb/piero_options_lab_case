"""
ORIGINAL MODEL (v1) - retained unchanged for audit. Do not edit.
Module 4 baseline: European-style CRR, no dividend yield, 100 steps,
analyst scenarios taken as-is. Superseded by the v2 notebook (see CHANGELOG.md).
"""
import numpy as np

def crr_european_call_v1(S, K, T, r, sigma, N=100):
    dt = T / N
    u = np.exp(sigma * np.sqrt(dt)); d = 1 / u
    p = (np.exp(r * dt) - d) / (u - d)          # NOTE: no dividend yield (v1 limitation)
    j = np.arange(N + 1)
    V = np.maximum(S * u**j * d**(N - j) - K, 0.0)
    for _ in range(N):
        V = np.exp(-r * dt) * (p * V[1:] + (1 - p) * V[:-1])   # NOTE: no early exercise (v1 limitation)
    return V[0], p

if __name__ == "__main__":
    # Same inputs as company_inputs.csv (spot 97.52, K 100, T to 2027-12-17, r 4.863%, sigma 75%)
    T = (np.datetime64("2027-12-17") - np.datetime64("2026-12-04")).astype(int) / 365
    v, p = crr_european_call_v1(97.52, 100.0, T, 0.04863, 0.75)
    print(f"v1 CRR value = {v:.4f}   p* = {p:.4f}   T = {T:.4f}")
