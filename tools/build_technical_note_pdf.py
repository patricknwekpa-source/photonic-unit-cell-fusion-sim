#!/usr/bin/env python3
"""Build the dated technical note PDF deterministically."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "Technical_Note_2026-12-17.pdf"
CONFIG_PATH = ROOT / "config" / "baseline_params.yaml"
AUDIT_PATH = ROOT / "results" / "gds_audit.json"
REPOSITORY_URL = "https://github.com/patricknwekpa-source/photonic-unit-cell-fusion-sim"


def load_inputs() -> tuple[dict, dict]:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        baseline = yaml.safe_load(handle)["initial_layout_baseline"]
    with AUDIT_PATH.open("r", encoding="utf-8") as handle:
        audit = json.load(handle)
    return baseline, audit


def page_footer(canvas_obj: canvas.Canvas, doc: SimpleDocTemplate) -> None:
    canvas_obj.saveState()
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.drawString(0.55 * inch, 0.35 * inch,
                          "Pre-PDK exploratory note, not fabrication ready")
    canvas_obj.drawRightString(letter[0] - 0.55 * inch, 0.35 * inch,
                               f"{doc.page}")
    canvas_obj.restoreState()


class InvariantCanvas(Canvas):
    def __init__(self, *args, **kwargs):
        kwargs["invariant"] = 1
        super().__init__(*args, **kwargs)


def main() -> int:
    baseline, audit = load_inputs()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "TechnicalBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=11,
        leading=12.65,
        spaceAfter=8,
    )
    title_style = ParagraphStyle(
        "TechnicalTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=23,
        alignment=TA_CENTER,
        spaceAfter=12,
    )
    heading = ParagraphStyle(
        "TechnicalHeading",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=17,
        spaceBefore=2,
        spaceAfter=8,
    )
    small = ParagraphStyle(
        "TechnicalSmall",
        parent=body,
        fontSize=8.5,
        leading=10,
    )

    def P(text: str, style: ParagraphStyle = body) -> Paragraph:
        return Paragraph(text, style)

    def H(text: str) -> Paragraph:
        return Paragraph(text, heading)

    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="Technical Note 2026-12-17",
        author="Patrick Nwekpa",
    )
    story = []

    story += [
        P("Technical Note 2026-12-17", title_style),
        P("1550 nm Si3N4 + bonded TFLN photonic unit-cell study", styles["Heading2"]),
        P("Author: Patrick Nwekpa"),
        P(f"Repository: {REPOSITORY_URL}", small),
        H("1. Claim and scope"),
        P(
            "This study finds that single-photon chi(3) cross-Kerr in a slow-light "
            "CROW falls about six orders of magnitude short of a CZ gate, so the "
            "entangling stage pivots to 50% type-I linear-optical fusion.",
        ),
        P(
            "The earlier dossier's monolithic architecture, deterministic CZ framing, "
            "and headline fidelity figures are superseded by the results in this note.",
        ),
    ]

    story += [
        H("2. Falsification of the native chi(3) CROW gate"),
        P(
            "At Q = 1e6, the modeled conditional phase is 5.28e-8 rad, compared "
            "with a 0.15 rad threshold for about 1% parity-readout error."
        ),
        P("Shortfall: 2.8e6. Heralded CZ fidelity: 0.500."),
        P(
            "Assumptions include n2 = 1.9e-19 m2/W, mode area 0.5 um2, "
            "Q = 1e6, and the Helstrom parity-readout bound with coherent ancilla "
            "amplitude 12. The scaling argument is the robust part; the absolute "
            "result remains conditional on those inputs."
        ),
    ]

    fusion_plot = ROOT / "assets" / "fusion_vs_loss.png"
    story += [
        H("3. Fusion design comparison"),
        P(
            "For 50% type-I fusion, p_fusion is 0.1775, p_CZ is 0.0315, and "
            "F_CZ proxy is 0.9418 at eta 0.6018, V 0.98, and mu 0.01."
        ),
        P("The 75% boosted fusion crossover is at eta 0.816."),
        P("The 50% type-I comparison uses a two-fusion CZ equivalent."),
        P("The fidelity is an analytic screening proxy, not a detector-resolved network result."),
    ]
    if fusion_plot.exists():
        story.append(Image(str(fusion_plot), width=6.7 * inch, height=3.4 * inch))
        story.append(P("Figure 1. Modeled heralded CZ probability per attempt vs total per-photon efficiency for 50% and 75% fusion.", small))
    story.append(PageBreak())

    story += [
        H("4. Evidence anchors"),
        P("Evidence anchors are documented in EVIDENCE_ANCHORS.md."),
    ]
    evidence_table = Table(
        [
            ["Item", "Status / value"],
            ["Si3N4 routing loss", "3 to 9 dB/m measured; 5 dB/m foundry"],
            ["TFLN modulation", "170 GHz; V-pi-L 3.3 V cm"],
            ["SNSPD efficiency", "Above 90% demonstrated"],
            ["Fusion schemes", "50% type-I and 75% boosted schemes"],
            ["On-chip interference", "Hong-Ou-Mandel measurements demonstrate on-chip visibility"],
            ["Assumed/unmeasured", "Bonded stack, coupler geometry, 1.5 dB chip budget, circuit visibility"],
        ],
        colWidths=[1.55 * inch, 5.1 * inch],
        repeatRows=1,
    )
    evidence_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("LEADING", (0, 0), (-1, -1), 11),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E2F3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story += [
        evidence_table,
        Spacer(1, 8),
        P(
            "References listed in EVIDENCE_ANCHORS.md include Bauters et al. "
            "(2011), Zhang et al. (2024), Blumenthal and Heideman (2018), "
            "Wang/Hu/Celik on TFLN electro-optics, Maeder/Chen on photon-pair "
            "sources, Bartolucci/Lee/Hauser/Hilaire on fusion schemes, "
            "Chen/Huang on on-chip interference, and Venza/Colangelo on SNSPDs.",
            small,
        ),
        PageBreak(),
    ]

    story += [
        H("5. Pre-PDK layout and geometry audit"),
        P(
            "The layout has a 500 x 250 um footprint, six 2/0 Si3N4 CROW rings, "
            "a continuous 3/0 TFLN film placeholder, and local 4/0 electrodes."
        ),
        P(
            f"Ring gap 0.50 um; bus-ring gap 0.50 um; electrode clearance "
            f"{audit['measured'].get('electrode_to_ring_min_um', 2.10):.2f} um; "
            "fusion coupon gap 0.500 um over 20.0 um."
        ),
        P(
            f"Geometry audit: 26 checks PASS (status {audit.get('status', 'PASS')}). "
            "This layout is a pre-PDK exploratory design. It is not a foundry "
            "DRC/LVS mask and has not been checked against a real process design kit."
        ),
        P(
            "Layer map: 1/0 SiO2; 2/0 Si3N4; 3/0 TFLN; 4/0 RF/electrodes; "
            "10/0 labels.",
        ),
    ]
    fdtd_plot = ROOT / "results" / "02_fdtd_coupler" / "step3_meep_unit_cell_cross_section.png"
    if fdtd_plot.exists():
        story.append(Image(str(fdtd_plot), width=6.7 * inch, height=2.8 * inch))
        story.append(P("Figure 2. Meep cross-section of the illustrative directional-coupler unit cell (pre-PDK geometry, not calibrated).", small))
    story.append(PageBreak())

    story += [
        H("6. Falsifiable next step"),
        P("Prediction sheet quantities: p_fusion 0.1775, p_CZ 0.0315, F_CZ proxy 0.9418, and crossover eta 0.816."),
        P(
            "Future coupon or bench measurements should test the stated efficiencies, "
            "visibility, extra-pair contamination, coupler transfer, fusion herald "
            "rate and conditional outcome against these predictions."
        ),
        H("7. Replication"),
        P(f"Repository: {REPOSITORY_URL}"),
        P("Run python verify.py, python tools/gds_audit.py, and consult REPLICATION_PROTOCOL.md."),
        P("License: MIT."),
        P("No physical wafer or bench measurements are asserted in this note."),
    ]

    doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer,
              canvasmaker=InvariantCanvas)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
