.PHONY: verify audit checks gds pdf experiments pdk-audit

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
