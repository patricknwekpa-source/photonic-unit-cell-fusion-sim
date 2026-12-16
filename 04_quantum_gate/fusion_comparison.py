"""Compare entangling options for a 1550 nm Si3N4 + bonded TFLN unit cell.
Writes results/04_quantum_gate/comparison_table.csv,
results/04_quantum_gate/comparison_table.md, and
results/04_quantum_gate/fusion_vs_loss.png plus assets/fusion_vs_loss.png.
Run from the repository root: python 04_quantum_gate/fusion_comparison.py
"""
import csv
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml

root = pathlib.Path(__file__).resolve().parents[1]
params_path = root / "config" / "cz_test_params.yaml"
with params_path.open("r", encoding="utf-8") as params_file:
    p = yaml.safe_load(params_file)
c = 2.99792458e8; hbar = 1.054571817e-34
w = 2 * np.pi * c / p["wavelength_m"]

# ---------- platform assumptions (measured values, edit to taste) ----------
eta_chip = 10 ** (-1.5 / 10)      # 1.5 dB routing + TFLN modulator insertion + fiber coupling
eta_det = p["detector_efficiency"] # 0.85
eta_tot = eta_chip * eta_det       # ~0.60 baseline
V = 0.98                           # two-photon interference visibility (0.95-0.99)
V_lo, V_hi = 0.95, 0.99

# ---------- 1. reference: single-photon chi(3) CROW ----------
S = p["S"]; gamma_eff = p["gamma0_per_W_m"] * S**2
P_peak = hbar * w / p["tau_el_s"]
Vcav = p["A_eff_m2"] * 2 * np.pi * p["ring_radius_m"]
domega = w * p["n2_m2_per_W"] * c * hbar * w / (p["n0"] * Vcav)
theta_crow = domega * p["Q_cavity"] / w
theta_need = 0.15                  # rad for 1% parity readout error, |alpha|=12

# high-n2 hybrid: same cavity, n2 scaled
n2_bto = 1.4e-18                   # thin-film BaTiO3, literature order (about 7x TFLN)
theta_bto = theta_crow * (n2_bto / p["n2_m2_per_W"])
n2_opt = 1.0e-17                   # optimistic hybrid (about 50x TFLN)
theta_opt = theta_crow * (n2_opt / p["n2_m2_per_W"])

# ---------- 2. linear-optical fusion ----------
def fusion_metrics(p0, n_photons_attempt, eta):
    p_att = p0 * eta ** (2 if n_photons_attempt <= 4 else 2)  # per fusion: 2 photons enter
    # per fusion gate: standard 2 photons total, boosted 4 photons total -> handled below
    return p_att

# standard type-I fusion: 2 photons, p0 = 0.5
# boosted type-II fusion: 4 photons (2 data + 2 ancilla), p0 = 0.75
def gate_table(eta):
    rows = []
    # standard 50%
    p_f = 0.5 * eta**2
    p_cz = p_f**2
    att_cz = 1 / p_cz
    rows.append(dict(name="Fusion 50% (type-I, no ancilla)", p0=0.5, photons_per_fusion=2,
                     p_fusion=p_f, p_cz=p_cz, attempts_cz=att_cz,
                     ancilla_per_cz=0, photons_per_cz_attempt=6,
                     photons_per_cz=6 / p_cz,
                     fidelity_lo=V_lo**2, fidelity_hi=V_hi**2))
    # boosted 75%: 4 photons per fusion, 2 fusions per CZ, 10 photons per CZ attempt
    p_f2 = 0.75 * eta**4
    p_cz2 = p_f2**2
    att_cz2 = 1 / p_cz2
    rows.append(dict(name="Fusion 75% (boosted, 2 ancilla/fusion)", p0=0.75, photons_per_fusion=4,
                     p_fusion=p_f2, p_cz=p_cz2, attempts_cz=att_cz2,
                     ancilla_per_cz=4, photons_per_cz_attempt=10,
                     photons_per_cz=10 / p_cz2,
                     fidelity_lo=V_lo**2, fidelity_hi=V_hi**2))
    return rows

gates = gate_table(eta_tot)
# crossover efficiency where 0.75 eta^4 = 0.5 eta^2
eta_cross = np.sqrt(0.5 / 0.75)

# ---------- table rows ----------
rows = []
rows.append(dict(Candidate="Reference: TFLN CROW chi(3) XPM", Type="resonant nonlinear",
                 Assumption_or_mechanism="single-photon Kerr in Q=1e6 cavity, n2=1.9e-19",
                 Key_metric=f"theta={theta_crow:.2e} rad; shortfall x{theta_need/theta_crow:.1e}",
                 Success_or_throughput="heralded CZ fidelity 0.50 (no parity info)",
                 Fidelity_range="0.50",
                 Main_failure="chi(3) too weak by ~6 orders; pulse breakup/shapiro limit"))
rows.append(dict(Candidate="Hybrid high-n2 cavity (BaTiO3-class)", Type="resonant nonlinear",
                 Assumption_or_mechanism=f"same cavity, n2={n2_bto:.1e} m2/W",
                 Key_metric=f"theta={theta_bto:.2e} rad; shortfall x{theta_need/theta_bto:.1e}",
                 Success_or_throughput="still no parity information",
                 Fidelity_range="0.50",
                 Main_failure="needs n2 ~1e-13 to close; TPA and bonding stress add loss"))
rows.append(dict(Candidate="Hybrid high-n2 cavity (optimistic 50x)", Type="resonant nonlinear",
                 Assumption_or_mechanism=f"same cavity, n2={n2_opt:.1e} m2/W",
                 Key_metric=f"theta={theta_opt:.2e} rad; shortfall x{theta_need/theta_opt:.1e}",
                 Success_or_throughput="still no parity information",
                 Fidelity_range="0.50",
                 Main_failure="material with n2~1e-13 does not exist at 1550 nm"))
for g in gates:
    rows.append(dict(Candidate=g["name"], Type="linear-optical measurement-based",
                     Assumption_or_mechanism=f"eta_tot={eta_tot:.2f}, V={V:.2f}, 2 fusions per CZ",
                     Key_metric=f"p_fusion/attempt={g['p_fusion']:.3f}; attempts/CZ={g['attempts_cz']:.0f}; photons/CZ={g['photons_per_cz']:.0f}",
                     Success_or_throughput=f"heralded; p_CZ/attempt={g['p_cz']:.3f}",
                     Fidelity_range=f"{g['fidelity_lo']:.2f}-{g['fidelity_hi']:.2f}",
                     Main_failure="photon loss sets rate; multipair noise sets fidelity; feedforward latency"))
rows.append(dict(Candidate="Rydberg atom-mediated XPM", Type="hybrid atom-photon",
                 Assumption_or_mechanism="cold Rb ensemble, EIT, pi phase shown (Tiarks 2016)",
                 Key_metric="requires UHV cell + 1550->780 nm conversion; kHz-class duty cycle",
                 Success_or_throughput="conditional pi phase; not a chip unit cell",
                 Fidelity_range="lab demo; not 1550 nm CMOS-compatible",
                 Main_failure="integration: vacuum, lasers, frequency conversion, atom reset time"))

# ---------- write CSV + markdown ----------
res = root / "results" / "04_quantum_gate"
res.mkdir(parents=True, exist_ok=True)
asset_plot = root / "assets" / "fusion_vs_loss.png"
asset_plot.parent.mkdir(parents=True, exist_ok=True)
with open(res / "comparison_table.csv", "w", newline="") as f:
    wtr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    wtr.writeheader(); wtr.writerows(rows)

cols = ["Candidate", "Type", "Assumption_or_mechanism", "Key_metric", "Success_or_throughput", "Fidelity_range", "Main_failure"]
with open(res / "comparison_table.md", "w") as f:
    f.write("| " + " | ".join(["Candidate", "Type", "Assumption", "Key metric", "Throughput", "Fidelity", "Main failure"]) + " |\n")
    f.write("|" + "---|" * 7 + "\n")
    for r in rows:
        f.write("| " + " | ".join(str(r[k]) for k in cols) + " |\n")

# ---------- plot: fusion success vs total efficiency ----------
eta = np.linspace(0.3, 1.0, 200)
p50 = 0.5 * eta**2
p75 = 0.75 * eta**4
fig, ax = plt.subplots(figsize=(6.4, 4.2))
ax.plot(eta, p50**2, color="#1E3A5F", lw=2, label="CZ via two 50% fusions")
ax.plot(eta, p75**2, color="#C85A32", lw=2, label="CZ via two 75% boosted fusions")
ax.axvline(eta_tot, color="#64748B", ls="--", lw=1)
ax.text(eta_tot - 0.01, 0.055, f"baseline\neta={eta_tot:.2f}", ha="right", fontsize=8, color="#64748B")
ax.axvline(eta_cross, color="#2E6F5E", ls=":", lw=1)
ax.text(eta_cross + 0.01, 0.065, f"crossover\neta={eta_cross:.2f}", fontsize=8, color="#2E6F5E")
ax.set_xlabel("total per-photon efficiency (chip x detector)")
ax.set_ylabel("heralded CZ probability per attempt")
ax.set_title("Linear-optical fusion: CZ rate vs platform efficiency")
ax.legend(frameon=False, fontsize=8); ax.grid(alpha=0.25)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(res / "fusion_vs_loss.png", dpi=220, facecolor="#FFFFFF")
fig.savefig(asset_plot, dpi=220, facecolor="#FFFFFF")
plt.close(fig)

print(open(res / "comparison_table.md").read())
print(f"eta_tot={eta_tot:.3f}, eta_crossover={eta_cross:.3f}")
for g in gates:
    print(g["name"], "p_fusion=%.3f  attempts_CZ=%.0f  photons_CZ=%.0f  F_CZ=%.2f-%.2f" %
          (g["p_fusion"], g["attempts_cz"], g["photons_per_cz"], g["fidelity_lo"], g["fidelity_hi"]))
print(f"theta_crow={theta_crow:.2e}  theta_bto={theta_bto:.2e}  theta_opt={theta_opt:.2e}")
