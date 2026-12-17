.PHONY: verify audit checks gds pdf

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
