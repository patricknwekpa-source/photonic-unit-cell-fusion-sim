# Tabletop 50% Type-I Fusion Measurement Protocol

## Goal

Measure two-photon interference visibility `V`, total per-photon efficiency
`eta`, fusion herald probability `p_fusion`, and a conditional two-fusion CZ
fidelity proxy, then compare them with [PREDICTION_SHEET.md](../../PREDICTION_SHEET.md).
This is a hardware planning protocol, not a claim of measured device performance.

## Bill of materials

### Fibre-based minimum

- Commercial or laboratory SPDC photon-pair source at 1550 nm.
- Fibre 50:50 coupler and fibre polarisation controllers.
- SNSPD or calibrated up-conversion detector option and time tagger.
- Variable optical attenuator, calibrated power meter or substitution loss
  reference, delay stage or fibre delay, and coincidence counting hardware.

### Integrated upgrade

- TFLN phase modulator and on-chip balanced coupler.
- Edge couplers and suitable fibre launch; calibrated detector chain.

## Calibration sequence

1. Determine detector efficiency `eta_det` by substitution or a known
   attenuation reference.
2. Measure chip/fibre throughput `eta_chip` under the intended routing and
   polarization conditions.
3. Scan HOM delay through the dip and fit visibility `V`.
4. Record fusion trials and coincidence/herald counts.
5. Retain raw time tags and throughput logs; do not replace them with
   synthetic demo data in measurement claims.

## Data format

Use `raw_data_template.csv`, following
`run_id,kind,delay_ps,counts_a,counts_b,counts_coinc,integration_s,eta_chip,eta_det,notes`.
Allowed `kind` values are `hom_scan`, `throughput`, `fusion_trial`, and
`calibration`. Raw files must carry laser and detector labels and identify
whether any data are synthetic.

## Analysis

Run:

```sh
python experiments/bench_fusion/analyze_fusion_data.py <csv>
```

The script fits `coinc(delay) = baseline * (1 - V*exp(-(delay/tau)^2))` with
three parameters: baseline count rate, visibility `V`, and Gaussian width
`tau`. It reports uncertainties from the fit covariance, computes
`eta = eta_chip * eta_det`, and predicts screening values.

## Acceptance mapping

The prediction-sheet baseline is `eta=0.6018`, `V=0.98`, `mu=0.01`,
`p_fusion=0.1775`, `p_CZ=0.0315`, and `F_CZ proxy=0.9418`. Screening tolerances
are V within 0.10, eta within 20%, and p_fusion within 30% of the prediction.
These are not fabrication or device-acceptance criteria.

## Safety and labeling

Use laser-safety controls appropriate to the source class, protect detectors
from over-range exposure, and follow local laboratory rules. Label raw files
with source, wavelength, detector, date, operator, synthetic/real status,
calibration state, and units. `SYNTHETIC DEMO DATA` must never be described
as measured.
