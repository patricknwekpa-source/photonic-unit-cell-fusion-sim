# SiN300 SAX CROW model rebaseline

**Status:** geometry inputs re-aligned to the eight-ring SiN300 candidate. The optical parameters remain scenario assumptions; no coupling or dispersion result is qualified.

## Geometry alignment

The SAX model in `03_crow_circuit/step2_sax_crow_dispersion.py` reads `config/baseline_params.yaml`. Its former 10.0047 µm ring radius was inconsistent with the active layout candidate. It now uses:
- 8 rings;
- 80 µm centerline radius;
- 1.2 µm waveguide width;
- 0.5 µm CROW edge gap;
- 300 nm SiN core height.

The 80 µm radius and ring count match `config/open_pdk_architecture.yaml`.

## Parameter provenance

The following remain assumptions, not foundry-specified or measured data:
- effective index: 1.8;
- unloaded group index: 1.95;
- ring-to-ring field coupling: 0.08;
- bus-to-end-ring power coupling: 0.15.

The loss scenario is set to 60 dB/m (0.6 dB/cm) to align with the MPW #14 standard test-structure quality-assessment reference. This is not a measured loss result for this CROW. It must be replaced by measured or foundry-validated propagation loss.

The model still uses an ideal wavelength-independent MZI splitter and a nearest-neighbour coupled-mode chain. The 0.5 µm gap does not determine the coupling coefficient. The supermode/FDTD ingestion tool in `tools/analyze_sin300_crow_supermodes.py` remains the intended place to enter an extracted even/odd supermode frequency split.

## FDTD template

The illustrative straight-coupler template is now dimensioned at 1.2 µm width, 0.3 µm core height and 0.5 µm gap, and uses an 80 µm ring reference. It still has no validated material dispersion or ring-coupling coefficient. It is not a full 3D ring simulation and has not been run as a mode solver.

## Qualification status

This rebaseline fixes the geometry mismatch only. It does not validate:
- effective/group index or dispersion;
- ring-ring and bus-ring coupling;
- intrinsic optical loss or heater-induced absorption;
- resonance alignment, mode splitting, or system transfer function;
- heater tuning range or thermal crosstalk.

The SAX/JAX model is a reduced-order scenario model until these inputs are extracted. Do not use its peak group index or beta2 outputs as predicted device performance or fabrication acceptance evidence.

The full fabrication release remains blocked by optical calibration, thermal FEM/measurement, foundry electrical data, institution-specific top-cell naming, design review and full CORNERSTONE DRC.
