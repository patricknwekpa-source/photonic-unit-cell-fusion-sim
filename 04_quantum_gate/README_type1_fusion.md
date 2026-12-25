# Type-I fusion gate screening simulation

Run from the repository root:

```powershell
python 04_quantum_gate\step4_type1_fusion_sim.py
```

The script reads `config/baseline_params.yaml` relative to the repository. It
uses the YAML wavelength and time-bin separation, plus optional root-level
`fusion_gate` settings when present. Because the current baseline has no fusion
settings, documented defaults are used for chip insertion loss (`1.5 dB`),
detector efficiency (`0.85`), two-photon visibility (`0.98`), and SPDC
extra-pair mean (`mu = 0.01` per source per attempt). The baseline YAML is not
modified. The sweep includes `V = 0.99` and `V = 1.00` to show behavior above
the `0.98` visibility reference.

The analytic model combines chip transmission and detector efficiency into
per-photon `eta`. An ideal type-I fusion succeeds with probability
`0.5 * eta^2`; the reported clean-herald probability also requires no
extra-pair emission from either of two independent Poisson sources,
`exp(-2 * mu)`. A two-fusion CZ equivalent assumes independent attempts, so
`p_CZ = p_fusion^2`.

The conditional fidelity is a screening proxy: mode/timing visibility and
multipair contamination are modeled as admixture with a random two-qubit
output (fidelity `1/4`), with independent errors for the two fusions. Loss
reduces success probability but does not directly reduce conditional fidelity
in this model. It excludes detector dark counts, detailed SPDC photon-number
statistics, feed-forward, temporal-mode dynamics, and a detector-resolved
linear-optical circuit; results are not device-level predictions.

Outputs:

- `results/type1_fusion_sweep.csv`: sweep over chip transmission, visibility,
  and SPDC extra-pair mean.
- `assets/type1_fusion_fidelity_vs_loss.png`: conditional CZ fidelity and
  clean-herald success probability versus per-photon loss.


## 99% CZ-equivalent fidelity budget

The current reference scenario (`V=0.98`, `mu=0.01` per source) yields
about 94.18% conditional two-fusion CZ fidelity proxy under the model above.
The project target is 99.0%. The proxy can reach >=99% only in a more demanding
parameter region; for `mu=0.001`, it requires visibility >=0.99531. An
illustrative `V=0.999, mu=0.001` setting yields about 99.55%, but it is a
model scenario, not measured performance.

Generate the trade-space with `python tools/quantum_gate_fidelity_budget.py`.
Physical pass/fail must use measured process tomography, not this analytic
proxy. See `docs/calibration/QUANTUM_GATE_99_FIDELITY_GATE.md`.
