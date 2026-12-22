# FEMwell validation adapter

This optional solver adapter runs FEMwell's full-vector 2-D Maxwell eigenmode solver and 2-D thermal cross-section solver using the pinned CORNERSTONE SiN300 stack.

- Upstream FEMwell: https://github.com/HelgeGehring/femwell
- Pinned upstream commit: \`be2c54763f6215757fd2dac543c9385a82ca5b26\`
- Upstream license: GPL-3.0
- This directory's solver adapter is separately licensed under GPL-3.0; see \`LICENSE\`.
- The main repository remains MIT-licensed outside this directory.

Install on Ubuntu:
\`\`\`sh
sudo apt-get install -y libglu1-mesa
python -m pip install -r requirements-femwell.txt
python tools/femwell/run_sin300_femwell_validation.py
python -m unittest discover -s tests -p "test_sin300_femwell_validation.py" -v
\`\`\`

The optical run calculates the fundamental full-vector strip mode at 1545/1550/1555 nm, a radius-aware single-bend mode using R=80 µm, and the two TE-like supermodes of a straight parallel pair at the nominal 0.5 µm edge gap.

The thermal run solves a 2-D cross-sectional conduction problem with a local TiN heater positioned 3 µm inside the optical guide and normalized Joule heating of 1 W/m heater length. It applies the resulting material-average temperature changes to a full-vector mode perturbation.

These runs are a substantial improvement over scalar optics and hand-built thermal screens, but they are **not** 3-D ring-array/FDTD/FEM, do not include complex TiN/Al optical absorption, do not calculate full 8-ring thermal crosstalk, and do not replace actual process measurements or foundry review. The 2-D heater current/power is normalized per unit length, not an operating point.
