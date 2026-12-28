# Narrated optical demonstrator

A 32-second scientific illustration of the nominal SiN300 geometry and a
dimensionless eight-resonator coupled-mode calculation. Watch
[photonic_crow_demo.mp4](photonic_crow_demo.mp4).

The schematic deliberately exaggerates gaps and linewidths. The computed
bars show relative stored energy in an ideal closed, lossless nearest-neighbor
chain: i da/dτ = H a, H has unit nearest-neighbor couplings and τ = Jt. The
first ring is initially excited. A second example uses Δ/J = 3 on ring 5.
Neither J nor detuning is a calibrated physical value; no physical time,
temperature, insertion loss or actual electromagnetic field is implied.
The video quotes the legacy conditional CZ scenario and independent 99%
target from the project's evidence gate, not physical performance.

## Reproduce
Python 3 with numpy, PyYAML, Pillow, system DejaVu Sans fonts and ffmpeg
(with libx264); from the repository root:
```bash
python -m unittest discover -s tests -p test_crow_demo.py -v
python tools/render_crow_demo.py --output /tmp/crow_silent.mp4
```
For a narrated render, supply an authorized narration WAV:
```bash
python tools/render_crow_demo.py --audio /path/to/narration.wav --output /tmp/crow.mp4
```
The original video uses generated English narration; a transcript is
provided in [narration.md](narration.md). The private generator continuation
is not a public project artifact. This demonstrator must not be used to
populate coupling, calibration, mask or fidelity acceptance inputs.

See the [2027 roadmap](../ROADMAP_2027.md).
