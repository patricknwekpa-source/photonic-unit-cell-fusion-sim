# Eight-ring coupled-mode calculation

The schematic deliberately exaggerates gaps and linewidths. The computed
bars show relative stored energy in an ideal closed, lossless nearest-neighbor
chain: i da/dτ = H a, H has unit nearest-neighbor couplings and τ = Jt. The
first ring is initially excited. A second example uses Δ/J = 3 on ring 5.
Neither J nor detuning is a calibrated physical value; no physical time,
temperature, insertion loss or actual electromagnetic field is implied.

## Reproduce the static figures

Use Python with NumPy, PyYAML, Pillow and system DejaVu Sans fonts. The exchange and detuned plots both use Jt = 6.

```bash
python -m unittest discover -s tests -p test_crow_demo.py -v
python tools/render_crow_demo.py --output /tmp/crow-figures
```

See [layer geometry](R0_LAYERS.md), [R1 static views](R1_VIEWS.md) and the [research roadmap](../ROADMAP_2027.md).
