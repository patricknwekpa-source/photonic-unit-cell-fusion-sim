# FEMwell simulation adapters

Upstream dependency: [FEMwell](https://github.com/HelgeGehring/femwell), pinned to `be2c54763f6215757fd2dac543c9385a82ca5b26`, licensed GPL-3.0-or-later.

The FEMwell optical adapter is `tools/solve_sin300_full_vector_modes.py`; the thermal adapter is `tools/femwell/run_sin300_thermal_cross_section.py`. These solver files are separately marked GPL-3.0-only and the full upstream GPL license is supplied in this directory. The rest of the repository remains under its root MIT license.

Install the pinned solver with `python -m pip install -r requirements-femwell.txt` (plus `libglu1-mesa` on Ubuntu). Run the optical tool first, then the thermal tool because the latter applies the generated optical mode report to its thermo-optic perturbation.

Both workflows are 2-D cross-section screens; neither is a full 3-D CROW, curved-coupler or eight-ring thermal-crosstalk simulation.