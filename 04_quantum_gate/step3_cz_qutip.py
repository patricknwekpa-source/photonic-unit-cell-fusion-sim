"""Step 3: heralded parity-readout CZ test in QuTiP.
Model: cross-Kerr phase theta between two data photons and a coherent ancilla |alpha>.
Parity readout discriminates ancilla phase theta (odd) from 2*theta (even).
Helstrom minimum error for two pure branches with overlap c: p_err = (1 - sqrt(1-|c|^2))/2.
Run from the repository root: python 04_quantum_gate/step3_cz_qutip.py
"""
import pathlib

import numpy as np
import qutip as qt
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
PARAMS_PATH = ROOT / "config" / "cz_test_params.yaml"
STEP2_RESULTS_PATH = ROOT / "results" / "04_quantum_gate" / "step2.npy"

with PARAMS_PATH.open("r", encoding="utf-8") as params_file:
    p = yaml.safe_load(params_file)

if not STEP2_RESULTS_PATH.is_file():
    raise FileNotFoundError(
        f"Step 2 results were not found: {STEP2_RESULTS_PATH}. "
        "Run python 04_quantum_gate/step2_phase.py first."
    )

dphi = float(
    np.load(STEP2_RESULTS_PATH, allow_pickle=True).item()["dphi_cav"]
)
alpha = 12.0
Ncut = 80

def coherent_overlap(theta, alpha, N=Ncut):
    a = qt.coherent(N, alpha)
    b = qt.displace(N, alpha * (np.exp(-1j * theta) - np.exp(-1j * 2 * theta))) * a
    return abs(a.overlap(b))

def fidelity(theta, alpha):
    # small-angle analytic overlap plus exact at large theta
    c = np.exp(-2 * alpha**2 * np.sin(theta / 2)**2)   # |<a e^-it | a e^-2it>|
    p_err = 0.5 * (1 - np.sqrt(max(0.0, 1 - c**2)))
    return 1 - p_err, c

F, c = fidelity(dphi, alpha)
c_q = coherent_overlap(dphi, alpha)
print(f"theta from Step 2      = {dphi:.3g} rad")
print(f"ancilla |alpha|        = {alpha}")
print(f"branch overlap         = {c:.12f}  (QuTiP: {c_q:.12f})")
print(f"readout error          = {0.5*(1-np.sqrt(max(0,1-c**2))):.3g}")
print(f"heralded CZ fidelity   = {F:.6f}   (0.500000 = no parity information)")

for target_err in [1e-1, 1e-2, 1e-3]:
    lo, hi = 1e-4, 1.0
    for _ in range(80):
        mid = np.sqrt(lo * hi)
        if 0.5 * (1 - np.sqrt(max(0, 1 - np.exp(-4 * alpha**2 * np.sin(mid/2)**2)))) > target_err:
            lo = mid
        else:
            hi = mid
    print(f"theta for {target_err:.0e} readout error: {lo:.4f} rad "
          f"(x{lo/dphi:.2g} above Step 2)")

sigma = p["qubit_phase_noise_rad"]
F_noise = 0.5 + 0.5 * np.exp(-0.5 * sigma ** 2)
print(f"phase noise sigma={sigma} rad -> coherence factor {np.exp(-0.5*sigma**2):.4f}, "
      f"toy fidelity {F_noise:.4f}; dossier 0.90876 corresponds to sigma = "
      f"{np.sqrt(-2*np.log(2*0.90876-1)):.3f} rad in this toy channel")
