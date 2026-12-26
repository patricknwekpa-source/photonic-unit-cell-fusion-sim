.PHONY: verify audit checks gds pdf experiments pdk-audit optical-test-plan optical-test-coupon cutback-analyze optical-bend-coupon bend-analyze measurement-readiness curved-coupler-3d curved-coupler-convergence curved-coupler-runner-audit gate-process-audit

verify:
	python verify.py

audit:
	python tools/gds_audit.py

checks:
	python verify.py && python tools/gds_audit.py

gds:
	python tools/generate_gds_layout.py && python tools/gds_audit.py

pdf:
	python tools/build_technical_note_pdf.py

experiments:
	python experiments/bench_fusion/analyze_fusion_data.py experiments/bench_fusion/synthetic_demo.csv

pdk-audit:
	bash tools/fetch_and_audit_sin300_pdk.sh

optical-test-plan:
	python tools/audit_sin300_optical_characterization_plan.py
	python -m unittest discover -s tests -p "test_sin300_optical_characterization_plan.py" -v

optical-test-coupon:
	python tools/generate_sin300_optical_test_coupon.py
	python tools/audit_sin300_optical_test_coupon.py
	python -m unittest discover -s tests -p "test_sin300_optical_test_coupon.py" -v

# Example: make cutback-analyze MEASUREMENTS=path/to/your/measured_cutback.csv
cutback-analyze:
	@test -n "$(MEASUREMENTS)" || (echo "Set MEASUREMENTS to a CSV containing physical cutback measurements."; exit 2)
	python tools/analyze_sin300_cutback_measurements.py --input "$(MEASUREMENTS)"


optical-bend-coupon:
	python tools/generate_sin300_bend_test_coupon.py
	python tools/audit_sin300_bend_test_coupon.py
	python -m unittest discover -s tests -p "test_sin300_bend_test_coupon.py" -v

# Example: make bend-analyze BEND_MEASUREMENTS=path/to/measured_bends.csv CUTBACK_MEASUREMENTS=path/to/measured_cutback.csv
bend-analyze:
	@test -n "$(BEND_MEASUREMENTS)" -a -n "$(CUTBACK_MEASUREMENTS)" || (echo "Set BEND_MEASUREMENTS and CUTBACK_MEASUREMENTS to user-supplied measurement CSV files."; exit 2)
	python tools/analyze_sin300_bend_measurements.py --input "$(BEND_MEASUREMENTS)" --cutback-reference "$(CUTBACK_MEASUREMENTS)"

# Aggregate existing specification and coupon audits; never marks the chip fabrication-ready.
measurement-readiness:
	python tools/build_sin300_measurement_readiness.py
	python -m unittest discover -s tests -p "test_sin300_measurement_readiness.py" -v

# Independently validate a measured CZ process-tomography JSON using its raw-data hash manifest.
# Example: make gate-process-audit PROCESS_TOMOGRAPHY_INPUT=path/to/process_tomography.json
gate-process-audit:
	@test -n "$(PROCESS_TOMOGRAPHY_INPUT)" || (echo "Set PROCESS_TOMOGRAPHY_INPUT to a measured process-tomography JSON file."; exit 2)
	python tools/audit_cz_process_tomography.py --input "$(PROCESS_TOMOGRAPHY_INPUT)"


# Run the finite 3-D Meep FDTD curved-coupler prototype with the system Meep Python binding.
curved-coupler-3d:
	/usr/bin/python3 tools/simulate_sin300_3d_curved_coupler.py
	/usr/bin/python3 -m unittest discover -s tests -p "test_sin300_3d_curved_coupler.py" -v

# Execute the numerical convergence plan on a machine provisioned for the required 3-D Yee grids.
# Example: make curved-coupler-convergence STUDY=mesh
curved-coupler-convergence:
	/usr/bin/python3 tools/run_sin300_3d_coupler_convergence.py --study "$(or $(STUDY),all)"


# Capture host/Meep compatibility and live resources without starting an FDTD solve.
curved-coupler-runner-audit:
	/usr/bin/python3 tools/audit_sin300_3d_runner_environment.py --workspace "$(CURDIR)" --output results/sin300_3d_runner_environment.json
