# CORNERSTONE SiN300 — Step 9: FEMwell heater thermal cross-section

**Status:** pinned FEMwell steady-state thermal FEM has been added to the optional solver job. This is a local 2-D cross-section simulation, not full-array thermal qualification.

## Geometry and stack

The cross-section contains the 1.2 µm × 300 nm SiN strip, nominal 2 µm top SiO₂, 3 µm BOX, a finite 17 µm silicon substrate region, and a 2 µm-wide × 220 nm-thick TiN heater located 3 µm inward from the waveguide centreline on top of the oxide. This represents a local radial slice through the inner-arc heater candidate. Geometry is supplied in SI units and meshed by Gmsh in micrometre coordinates.

The model fixes the bottom of the finite silicon substrate at zero temperature rise and leaves the top and lateral boundaries insulated. Volumetric Joule heating in the TiN region is normalized to **1 W/m heater length**. This is a numerical normalization, not a drive voltage, current or safe operating condition.

## Electrical and thermal material scenarios

Electrical conductivity is calculated from the middle literature TiN resistivity scenario (220 µΩ·cm); the current density is selected so that integrated Joule heating is exactly 1 W/m. No contact resistance, Al pad, radial-lead resistance or current crowding is included. Oxide, SiN and silicon conductivities use the scenario ranges in `config/sin300_material_properties.yaml`. TiN thermal conductivity uses 28 W/mK nominal and 10–30 W/mK corners from FEMwell's published TiN TOPS example; it is an external example value, not a CORNERSTONE specification.

## Full-vector thermo-optic perturbation

The thermal solution is averaged over the core, top oxide and BOX. Those region-average temperatures are applied to the pinned SiN/SiO₂ material indices using literature thermo-optic coefficients, and the full-vector straight-waveguide mode is solved again. The resulting effective-index/resonance shift is a local piecewise-average scenario only. It does not include the full spatial temperature field sampled at every optical quadrature point, curved-ring geometry, optical heating feedback, metal absorption or coupling to adjacent rings.

## Exclusions

- Full 3-D curved heater arc and the other seven heaters operating simultaneously.
- Radial leads, Al pads, contacts and their Joule heating.
- Thermal boundary resistance at TiN/SiO₂, SiO₂/SiN and BOX/Si interfaces.
- Wafer chuck, die attach, package, convection/radiation and transient response.
- Process-specific TiN resistivity/thermal conductivity and thermo-optic coefficients.
- Measured heater tuning efficiency, temperature limit, current-density limit or lifetime.

The output `results/sin300_femwell_thermal_cross_section.json` is a 2-D FEM result per unit heater length. Use it to scope the full 3-D study, not to set operating drive conditions or claim independent tuning of all eight rings.

**Release remains NOT FABRICATION READY.**