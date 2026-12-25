# Finite 3-D SiN300 curved-coupler FDTD prototype

**Status:** executable 3-D Maxwell prototype; single-mesh numerical qualification pending; not fabrication-ready.

This stage adds a three-dimensional finite-difference time-domain (FDTD) calculation using Meep. It is deliberately separate from the existing FEMWELL calculations: those are 2-D full-vector cross-sectional eigenmode screens and are not relabelled as 3-D.

## Model geometry and ports

The model contains a straight 1.2 µm bus and a finite 1.2 µm SiN curved guide. The curved-guide centreline follows the exact circular sagitta at its centre, with the specified 80 µm local radius. A quintic C2 transition then flattens the guide into a straight output lead. The arc half-length is extended so the bus-only and curved-guide-only port monitor windows are spatially disjoint at the input/output planes. This avoids projecting the two neighbouring waveguides onto the same truncated cross-section mode basis.

The 300 nm SiN core is extruded in the vertical direction. The full 3-D FDTD stack includes the 3 µm oxide BOX and a finite silicon substrate region that continues into the absorbing boundary. The MPB source and port-mode cross-section is intentionally restricted to the BOX/SiN/top-oxide region and does not cut through the high-index silicon substrate. Meep computes eigenmodes as though the transverse source region were periodically repeated; truncating this port supercell inside silicon can therefore introduce an artificial repeated substrate slab into the launch and modal basis. The full Yee-grid simulation still contains the silicon substrate, so substrate coupling/leakage remains part of the device calculation. The modal-window truncation and port-basis convergence remain qualification items. The remaining simulation background above the explicit 2 µm oxide overcladding is air. SiN and SiO2 indices are taken from the pinned material table in `config/sin300_material_properties.yaml`.

The substrate index of 3.47772 at 1550 nm is a separate literature input based on the Tropf Sellmeier parameterization, as tabulated by ndispers; it is **not** supplied by the CORNERSTONE PDK. The current prototype treats all three materials as real, lossless and non-dispersive at 1550 nm. Replace the substrate constant with foundry-supplied data before qualification.

## Solver outputs

The solver launches the fundamental bus mode using Meep's eigenmode source and computes modal coefficients at the input, bus output and curved-guide output ports. A separate straight-bus reference run at the same mesh resolution normalizes the input amplitude. The source has been moved so it is 4.0 µm upstream of the reference input monitor (rather than 2.0 µm in the first run), reducing the chance that the input coefficient is sampled in the source near field. The report records this spacing, the 37.0 µm reference propagation distance, and an independent raw-flux transmission cross-check alongside the modal transmission. Both measures are retained as separate diagnostics; raw total flux is not substituted for the guided-mode S parameter.

This is a partial one-input/two-output S-parameter extraction. It is not a complete multiport scattering matrix. The residual modal power includes radiation, higher-order modes, substrate leakage and numerical imbalance; it is not a measured propagation or insertion loss.

## Reproducible run

The dedicated workflow uses Ubuntu 22.04's `python3-meep` package and runs with the system Python that owns those bindings:

```bash
sudo apt-get install python3-meep python3-yaml
/usr/bin/python3 tools/simulate_sin300_3d_curved_coupler.py
/usr/bin/python3 -m unittest discover -s tests -p "test_sin300_3d_curved_coupler.py" -v
```

The report is written to `results/sin300_3d_curved_coupler_fdtd.json`. It records the exact mesh resolution and run scope.

## Qualification still required

The updated 8 px/µm model is an executable solver prototype, not an accuracy claim. The first run measured only 8.15% fundamental-mode transmission and 10.86% raw-flux transmission in the straight reference, so the discrepancy cannot be attributed solely to the S-parameter denominator. The new source-to-monitor spacing is a controlled diagnostic change, not proof that the remaining transmission deficit is resolved. The core thickness is represented by only a few grid cells at this resolution. The MPB modal cross-section excludes the silicon substrate to avoid periodic-substrate artifacts, while the full 3-D Yee grid retains the finite substrate; the separate bus and curved-guide modal windows remain padded and disjoint. The straight-reference guided transmission remains an explicit regression gate. The qualification plan requires a resolution sweep of 20, 25, 30 and 35 px/µm, convergence of the complex S parameters, PML and domain convergence, modal power normalization, energy accounting including radiation/reflection, review of the material inputs, and comparison with an independent solver or measurements.

The prototype does not yet simulate a complete ring, multiple rings, heaters, surface roughness, metal absorption, fabrication bias or process variation. No coupling rate or interaction length is promoted into the eight-ring circuit model from this first run.

**Release status remains NOT FABRICATION READY.** No physical measurement or foundry approval is implied.

## References

- Meep's Python interface and modal decomposition documentation: https://meep.readthedocs.io/en/stable/Python_User_Interface/
- Meep mode-decomposition theory and power normalization: https://meep.readthedocs.io/en/stable/Mode_Decomposition/
- Silicon refractive-index Sellmeier data at 1550 nm: https://ndispers.readthedocs.io/en/latest/materials/silicon/
- Sellmeier source DOI: https://doi.org/10.1364/AO.23.004477
