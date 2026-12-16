"""Step 2: single-photon cross-phase in a slow-light TFLN waveguide.
Undepleted-pump estimate + split-step check. Pure numpy/scipy.
Run from the repository root: python 04_quantum_gate/step2_phase.py
"""
import pathlib

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
PARAMS_PATH = ROOT / "config" / "cz_test_params.yaml"
RESULTS_DIR = ROOT / "results" / "04_quantum_gate"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

with PARAMS_PATH.open("r", encoding="utf-8") as params_file:
    p = yaml.safe_load(params_file)
c = 2.99792458e8
hbar = 1.054571817e-34
w = 2 * np.pi * c / p["wavelength_m"]
hw = hbar * w

gamma_eff = p["gamma0_per_W_m"] * p["S"] ** 2
alpha_eff = p["alpha0_per_m"] * p["S"]

# single photon, flat-top temporal mode of duration tau_el
P_peak = hw / p["tau_el_s"]
dphi_pass = gamma_eff * P_peak * (1 - np.exp(-alpha_eff * p["n_rings"] * 2 * np.pi * p["ring_radius_m"])) / alpha_eff

# cavity route: single-photon Kerr shift x photon lifetime
V = p["A_eff_m2"] * 2 * np.pi * p["ring_radius_m"]
domega_kerr = w * p["n2_m2_per_W"] * c * hw / (p["n0"] * V)
tau_ph = p["Q_cavity"] / w
dphi_cav = domega_kerr * tau_ph

shortfall = p["chi_required_rad"] / dphi_cav
print(f"w = {w:.4g} rad/s, hw = {hw:.3g} J")
print(f"S = {p['S']:.1f}, S^2 = {p['S']**2:.0f}, gamma_eff = {gamma_eff:.0f} /W/m")
print(f"single-photon peak power = {P_peak:.3g} W")
print(f"single pass (L = {p['n_rings']*2*np.pi*p['ring_radius_m']*1e3:.2f} mm): dphi = {dphi_pass:.3g} rad")
print(f"cavity Q={p['Q_cavity']:.0e}: dphi = {dphi_cav:.3g} rad")
print(f"required = {p['chi_required_rad']} rad; shortfall = {shortfall:.2g}x")
print(f"Q needed for {p['chi_required_rad']} rad = {p['Q_cavity']*shortfall:.2g}")

# split-step check with a 2 ns gaussian photon, weak probe sees pump
N = 2**12
Twin = 40e-9
t = np.linspace(-Twin/2, Twin/2, N, endpoint=False)
dt = t[1] - t[0]
tau = p["tau_el_s"] / (2 * np.sqrt(2 * np.log(2)))
env = np.exp(-t**2 / (2 * tau**2))
amp = np.sqrt(hw * env / (np.sum(env) * dt))   # sqrt(W)
L = p["n_rings"] * 2 * np.pi * p["ring_radius_m"]
dz = L / 200
phase = 0.0
A = amp.copy()
for _ in range(200):
    A *= np.exp(-alpha_eff / 2 * dz)
    phase += 2 * gamma_eff * np.max(np.abs(A) ** 2) * dz
print(f"split-step gaussian XPM phase = {phase:.3g} rad")
np.save(
    RESULTS_DIR / "step2.npy",
    {
        "dphi_pass": dphi_pass,
        "dphi_cav": dphi_cav,
        "shortfall": shortfall,
        "P_peak": P_peak,
    },
    allow_pickle=True,
)
