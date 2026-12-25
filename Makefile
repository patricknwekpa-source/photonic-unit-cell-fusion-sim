.PHONY: verify audit checks gds pdf experiments pdk-audit optical-test-plan optical-test-coupon cutback-analyze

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
