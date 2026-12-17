# Evidence Anchors: Physically Demonstrated vs Simulated

This file separates three things that are easy to blur together:

- **A. Physically demonstrated** components and effects, with measured numbers from
  published work, that the simulation takes as inputs.
- **B. Simulated but not yet demonstrated** in this specific unit cell: the
  integration, geometry, and device-level performance this repository predicts
  but no wafer or bench has measured.
- **C. Model-only conclusions** computed in this repository from A and B.

No claim in this repository is a measurement of the `gds/` layout.

## A. Physically proven anchors used as model inputs

| Layer or effect | Measured fact | Measured value | Source | Where it enters the repo |
|---|---|---|---|---|
| Si3N4 routing loss at 1550 nm | Record low loss in high-aspect-ratio Si3N4; foundry 300 nm Si3N4; long spiral record | 3 to 9 dB/m measured (0.1 dB/m projected); 5 dB/m in 8-inch foundry films; 0.045 dB/m record at 1580 nm | Bauters 2011; Zhang 2024; Blumenthal & Heideman 2018 | Chip-loss budget (1.5 dB) in `04_quantum_gate/step4_type1_fusion_sim.py`; `config/baseline_params.yaml` |
| TFLN electro-optic modulation | Pockels phase shifting in thin-film LiNbO3 | 3 dB bandwidth 170 GHz at V-pi-L = 3.3 V cm; V-pi-L about 1.3 V cm at 780 nm | Wang 2025; Hu 2025; Celik 2022 | 2 ns time-bin Rz and fusion feedforward assumption; `config/cz_test_params.yaml` |
| TFLN photon-pair generation | Periodically poled and modal phase-matched TFLN photon-pair sources | Pair generation demonstrated in ppTFLN waveguides and microrings at 1550 nm | Maeder 2026; Chen 2025 | Heralded source stage in `docs/` pipeline and fusion model |
| Linear-optical 50% type-I fusion | Balanced-coupler two-photon interference with 50% success; experimentally realized as a fusion gate in a four-photon graph state | 50% theoretical and demonstrated gate success; scheme verified in experiment | Bartolucci 2021; Lee 2012 | Gate model in `04_quantum_gate/step4_type1_fusion_sim.py` |
| Boosted 75% fusion | Ancilla-assisted Bell measurement and boosted fusion with a dual-rail Bell ancilla | 75% success with two ancilla photons | Hauser 2025; Hilaire 2023 | Compared in `04_quantum_gate/fusion_comparison.py` |
| On-chip two-photon interference | Hong-Ou-Mandel interference in Si3N4 integrated circuits | High-visibility on-chip HOM demonstrated | Chen 2026; Huang 2025 | Visibility `V = 0.98` assumption (0.95 to 0.99 range) |
| SNSPD detection | Superconducting nanowire single-photon detectors | Greater than 90% system detection efficiency demonstrated; jitter below 20 ps in standard devices, below 100 ps in record efficiency devices | Venza 2025 | Detector efficiency `0.85` assumption, below demonstrated devices |

Notes on conservative choices:

- The chip-loss input of `1.5 dB` is larger than measured Si3N4 routing loss over a
  millimetre-scale unit cell (5 dB/m equals 0.005 dB/mm). The budget is dominated
  by fibre coupling and TFLN modulator insertion loss, which are packaging
  assumptions, not propagation physics.
- The detector efficiency input of `0.85` sits below demonstrated SNSPD system
  efficiency above 0.90.
- The visibility input of `0.98` is an assumption inside the demonstrated range
  for on-chip interference; it has not been measured on this circuit.

## B. Simulated or assumed, not yet physically demonstrated here

| Item | Status | Where |
|---|---|---|
| Bonded Si3N4 + TFLN unit-cell stack and vertical layer alignment | Illustrative geometry; no measured stack | `02_fdtd_coupler/`, `config/baseline_params.yaml`, `gds/` |
| Directional-coupler coupling coefficient at the chosen gap | 3D FDTD of one straight coupler pair with illustrative indices; not calibrated to the ring or a measured device | `02_fdtd_coupler/step3_meep_unit_cell.py` |
| CROW dispersion, group index, and loss | SAX coupled-mode model with assumed 10 dB/m SiN loss; TFLN loss not set | `03_crow_circuit/step2_sax_crow_dispersion.py` |
| 1.5 dB total chip loss budget | Assumption for the fusion model | `04_quantum_gate/step4_type1_fusion_sim.py` |
| Fusion gate visibility and per-photon efficiency on this circuit | Not measured; taken from literature ranges | `PREDICTION_SHEET.md` |
| Feedforward latency of SNSPD plus TFLN driver within the 2 ns bin | Not simulated end to end | `04_quantum_gate/README_fusion_comparison.md` |
| Fabrication yield, DRC compliance, and process variability | Not checked; GDS is a planar placeholder | `gds/`, `tools/` |

## C. Model-only conclusions computed in this repository

| Conclusion | Value | Depends on | Script |
|---|---|---|---|
| Single-photon chi(3) cross-Kerr phase in a Q = 1e6 TFLN CROW | 5.28e-8 rad (shortfall 2.8e6 against 0.15 rad) | Literature n2 = 1.9e-19 m2/W, assumed Q = 1e6, mode area 0.5 um2 | `04_quantum_gate/step2_phase.py` |
| Heralded parity-readout fidelity at that phase | 0.500 (no information) | Helstrom bound, ancilla amplitude 12 | `04_quantum_gate/step3_cz_qutip.py` |
| Fusion baseline per attempt | p_fusion 0.1775, p_CZ 0.0315, F_CZ proxy 0.9418 | eta 0.6018, V 0.98, mu 0.01 | `04_quantum_gate/step4_type1_fusion_sim.py` |
| Efficiency crossover to 75% boosted fusion | eta = 0.816 | Two fusions per CZ, ideal ancilla supply | `04_quantum_gate/fusion_comparison.py` |

The chi(3) result is a negative conclusion whose strong part is the scaling
argument (needs roughly 1e6 times more phase at fixed loss). It remains
conditional on the assumed Q, mode area, and n2.

## References

- Bauters et al., "Ultra-low-loss high-aspect-ratio Si3N4 waveguides," Optics Express 19, 3163 (2011). https://opg.optica.org/abstract.cfm?uri=oe-19-4-3163
- Zhang et al., "300-nm-thick, ultralow-loss silicon nitride photonic integrated circuits by 8-in. foundry production," Applied Physics Letters 125, 121111 (2024). https://pubs.aip.org/aip/apl/article/125/12/121111/3313014
- Blumenthal & Heideman, "Silicon nitride in silicon photonics," Proceedings of the IEEE (2018). https://ieeexplore.ieee.org/abstract/document/8472140/
- Hu et al., "Integrated electro-optics on thin-film lithium niobate," Nature Reviews Physics (2025). https://www.nature.com/articles/s42254-025-00825-5
- Wang et al., "Advances in Electro-Optical Devices Enabled by Waveguide-Based Thin-Film Lithium Niobate," Crystals 15, 846 (2025). https://www.mdpi.com/2073-4352/15/10/846
- Celik et al., "High-bandwidth CMOS-voltage-level electro-optic modulation of 780 nm light in thin-film lithium niobate," Optics Express 30, 23177 (2022). https://opg.optica.org/abstract.cfm?uri=oe-30-13-23177
- Maeder, Chapman, Grange, "Thin-film lithium niobate photonics for quantum technologies," Nature Reviews Physics (2026). https://www.nature.com/articles/s42254-026-01003-x
- Chen et al., "Efficient high-quality photon pair generation in modal phase-matched thin-film lithium niobate micro-ring resonators," Nanophotonics (2025). https://www.degruyterbrill.com/document/doi/10.1515/nanoph-2025-0211/html
- Bartolucci et al., "Creation of entangled photonic states using linear optics," arXiv:2106.13825 (2021). https://arxiv.org/abs/2106.13825
- Lee et al., "Experimental realization of a four-photon seven-qubit graph state for one-way quantum computation," Optics Express 20, 6915 (2012). https://opg.optica.org/abstract.cfm?uri=oe-20-7-6915
- Hauser et al., "Boosted Bell-state measurements for photonic quantum computation," npj Quantum Information (2025). https://www.nature.com/articles/s41534-025-00986-2
- Hilaire et al., "Near-deterministic hybrid generation of arbitrary photonic graph states using a single quantum emitter and linear optics," Quantum 7, 992 (2023). https://quantum-journal.org/papers/q-2023-04-27-992/
- Chen et al., "An ultralow-loss integrated photonic platform for discrete-variable quantum information processing," arXiv:2606.26910 (2026). https://arxiv.org/abs/2606.26910
- Huang et al., "On-chip quantum interference of indistinguishable single photons from integrated independent molecules," Nature Nanotechnology (2025). https://www.nature.com/articles/s41565-025-02043-7
- Venza & Colangelo, "Research trends in single-photon detectors based on superconducting wires," APL Photonics 10, 040901 (2025). https://pubs.aip.org/aip/app/article/10/4/040901/3343112

### Calibration anchors (not used as model inputs)

- Monat et al., "Four-wave mixing in slow light engineered silicon photonic crystal
  waveguides," Optics Express 18, 22915 (2010).
  https://opg.optica.org/abstract.cfm?uri=oe-18-22-22915
- Li, O'Faolain, Rey, Krauss, "Four-wave mixing in photonic crystal waveguides:
  slow light enhancement and limitations," Optics Express 19, 4458 (2011).
  https://opg.optica.org/abstract.cfm?uri=oe-19-5-4458
