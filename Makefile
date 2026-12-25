.PHONY: verify audit checks gds pdf experiments pdk-audit optical-test-plan optical-test-coupon cutback-analyze optical-bend-coupon bend-analyze gate-budget gate-process-audit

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

# Reproduce the 99% CZ design budget and measured-process acceptance workflow.
gate-budget:
	python tools/quantum_gate_fidelity_budget.py
	python -m unittest discover -s tests -p "test_quantum_gate_fidelity_budget.py" -v
	python -m unittest discover -s tests -p "test_cz_process_tomography_gate.py" -v

# Example: make gate-process-audit PROCESS_TOMOGRAPHY_JSON=experiments/quantum_gate/measured_process.json
gate-process-audit:
	@test -n "$(PROCESS_TOMOGRAPHY_JSON)" || (echo "Set PROCESS_TOMOGRAPHY_JSON to a real, provenance-linked process-tomography JSON dataset."; exit 2)
	python tools/audit_cz_process_tomography.py --input "$(PROCESS_TOMOGRAPHY_JSON)"
