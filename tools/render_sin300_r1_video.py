#!/usr/bin/env python3
"""Build six engineering-film scenes from the audited R1 polygons, report and CGI.
This is a geometry explainer, not electromagnetic/thermal simulation or microscopy.
"""

import argparse, json, math, subprocess, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1440, 810
BG = (10, 18, 31)
PANEL = (18, 31, 48)
FG = (237, 245, 252)
MUT = (155, 181, 204)
BLUE = (70, 200, 246)
GOLD = (237, 174, 81)
AL = (196, 210, 221)
DARK = (40, 72, 113)
GREEN = (103, 220, 175)
C = {203: BLUE, 204: DARK, 39: GOLD, 41: AL}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(s, b=False):
    return ImageFont.truetype(BOLD if b else FONT, s)


def txt(d, xy, t, s=24, fill=FG, b=False, anchor=None):
    d.text(xy, t, font=font(s, b), fill=fill, anchor=anchor)


def lines(d, xy, t, width, s=24, fill=MUT, leading=1.38):
    x, y = xy
    for b in t.split("\n"):
        for line in textwrap.wrap(b, width=width):
            txt(d, (x, y), line, s, fill)
            y += int(s * leading)
    return y


def rule(d, x, y, w, color=(52, 74, 94)):
    d.line((x, y, x + w, y), fill=color, width=2)


def panel(d, rect):
    d.rounded_rectangle(rect, 15, fill=PANEL, outline=(36, 60, 82), width=2)


def pic(im, path, rect):
    img = Image.open(path).convert("RGB")
    x, y, w, h = rect
    src = ImageOps.fit(
        img, (w, h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.52)
    )
    im.paste(src, (x, y))


def base(i, title, sub):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    txt(d, (50, 30), "PHOTONIC UNIT CELL  /  R1 EXTERNAL CONTACT", 20, BLUE, True)
    txt(d, (1390, 30), "ENGINEERING DESIGN INTENT", 19, MUT, anchor="ra")
    txt(d, (50, 68), title, 43, FG, True)
    txt(d, (52, 126), sub, 21, MUT)
    rule(d, 50, 166, 1340)
    rule(d, 50, 727, 1340)
    txt(d, (50, 751), "AUDITED GDS GEOMETRY  •  NOT FABRICATION READY", 18, MUT, True)
    txt(d, (1390, 751), f"{i:02d} / 06", 20, BLUE, True, anchor="ra")
    return im, d


def legend(d, x, y, keys=(203, 204, 39, 41)):
    names = {
        203: "203  SiN protected",
        204: "204  grating etch mask",
        39: "39  TiN",
        41: "41  Al",
    }
    for key in keys:
        d.rounded_rectangle((x, y + 6, x + 17, y + 23), 4, fill=C[key])
        txt(d, (x + 25, y), names[key], 19, MUT)
        x += int(d.textlength(names[key], font=font(19))) + 58


def plan(im, data, rect, window, layers=(203, 204, 39, 41)):
    # Paint the exact GDS regions including holes at 2x antialias resolution.
    x, y, w, h = rect
    xmin, ymin, xmax, ymax = window
    sc = min(w / (xmax - xmin), h / (ymax - ymin))
    offx = (w - (xmax - xmin) * sc) / 2
    offy = (h - (ymax - ymin) * sc) / 2
    canvas = Image.new("RGB", (w * 2, h * 2), (12, 25, 40))

    def coord(p):
        return ((offx + (p[0] - xmin) * sc) * 2, (offy + (ymax - p[1]) * sc) * 2)

    for k in layers:
        layer = Image.new("L", canvas.size, 0)
        ld = ImageDraw.Draw(layer)
        for r in data["masks"][str(k)]:
            bd = r["boundaries"]
            ld.polygon([coord(p) for p in bd[0]], fill=255)
            for hole in bd[1:]:
                ld.polygon([coord(p) for p in hole], fill=0)
        canvas.paste(C[k], mask=layer)
    im.paste(canvas.resize((w, h), Image.Resampling.LANCZOS), (x, y))

    def world(p):
        q = coord(p)
        return (x + q[0] / 2, y + q[1] / 2)

    return world, sc


def metric(d, x, y, label, value, detail=""):
    txt(d, (x, y), label, 20, MUT, True)
    txt(d, (x, y + 32), value, 35, FG, True)
    if detail:
        txt(d, (x, y + 77), detail, 18, MUT)


def arrow(d, a, b, color=BLUE):
    d.line((a, b), fill=color, width=2)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for t in (ang - 2.6, ang + 2.6):
        d.line(
            (b, (b[0] + 10 * math.cos(t), b[1] + 10 * math.sin(t))), fill=color, width=2
        )


def make(data, report, assets, out):
    g = report["geometry"]
    out.mkdir(parents=True, exist_ok=True)
    # Scene 1
    im, d = base(
        1,
        "A chip architecture, rebuilt from actual masks",
        "CORNERSTONE SiN300 • 1550 nm TE reference • revision R1",
    )
    pic(im, assets / "hero.png", (50, 190, 1340, 440))
    d.rounded_rectangle((63, 204, 446, 246), 8, fill=BG)
    txt(d, (76, 214), "GDS-derived CGI • vertical scale enlarged", 17, FG)
    metric(d, 52, 642, "DEVICE PATTERN", "2.119 × 0.420 mm")
    metric(d, 570, 642, "OPTICAL NETWORK", "8 coupled rings")
    metric(d, 1010, 642, "ELECTRICAL I/O", "16 landings")
    im.save(out / "scene_1.png")
    # Scene 2: exact plan and localized gap
    im, d = base(
        2,
        "Optical masks preserved, not approximated",
        "203/0 is the protected waveguide mask; 204/0 is the etched grating mask, not a second film.",
    )
    q, sc = plan(
        im, data, (50, 186, 1340, 260), (-1090, -220, 1090, 220), (203, 204, 39, 41)
    )
    legend(d, 55, 451)
    panel(d, (50, 493, 680, 710))
    panel(d, (695, 493, 1390, 710))
    center = (
        report["measured_gds_optical_geometry"]["per_ring"][0]["center_um"][0]
        - data["origin_um"][0]
    )
    x = center + 80.85
    co, _ = plan(im, data, (64, 532, 280, 156), (x - 5, -2.7, x + 5, 2.7), (203,))
    txt(d, (65, 503), "Exact adjacent-ring gap", 19, FG, True)
    p1, p2 = co((x - 0.25, 0)), co((x + 0.25, 0))
    d.line((p1, p2), fill=GOLD, width=4)
    txt(d, (355, 550), "0.500 µm", 32, GOLD, True)
    lines(d, (355, 599), "Seven adjacent ring gaps plus both end-bus gaps.", 24, 19)
    metric(d, 715, 509, "RING CENTERLINE RADIUS", "80 µm")
    metric(d, 1062, 509, "STRIP WIDTH", "1.2 µm")
    txt(d, (715, 640), "161.7 µm pitch  •  1,293.1 µm ring span", 22, MUT)
    im.save(out / "scene_2.png")
    # Scene 3: physically meaningful stack, section schematic.
    im, d = base(
        3,
        "The process-defined physical stack",
        "Pinned nominal thicknesses and tolerances; layer film dimensions are not metrology.",
    )
    panel(d, (50, 190, 800, 710))
    panel(d, (816, 190, 1390, 710))
    x0, x1 = 90, 760
    # The schematic deliberately shows patterned islands, not a blanket conductive film.
    d.rectangle((x0, 576, x1, 659), fill=(52, 65, 85))
    txt(d, (x0 + 20, 603), "Silicon handle  /  thickness unspecified", 21, FG)
    d.rectangle((x0, 405, x1, 576), fill=(68, 104, 132))
    txt(d, (x0 + 20, 478), "Buried SiO₂", 23, FG, True)
    d.rectangle((x0, 280, x1, 405), fill=(95, 138, 157))
    txt(d, (x0 + 20, 311), "Top SiO₂ cladding", 23, FG, True)
    d.rectangle((185, 389, 305, 405), fill=C[203])
    txt(d, (145, 416), "SiN core", 19, FG, True)
    d.rectangle((445, 264, 645, 280), fill=GOLD)
    txt(d, (448, 234), "TiN heater", 18, GOLD, True)
    for x in (305, 445):
        d.line((x, 355, x, 408), fill=FG, width=2)
    d.line((305, 370, 445, 370), fill=FG, width=2)
    txt(d, (375, 344), "1.400 µm", 18, FG, True, anchor="ma")
    txt(
        d,
        (x0 + 12, 208),
        "Radial section at heater apex • vertical scale enlarged",
        18,
        MUT,
    )
    for y, label, value, col in [
        (205, "Al routing & pads", "220 ± 10 nm", AL),
        (300, "TiN resistive heater", "220 ± 10 nm", GOLD),
        (395, "Top SiO₂", "2.0 ± 0.2 µm", MUT),
        (490, "SiN optical core", "300 ± 15 nm", BLUE),
        (585, "Buried SiO₂", "3.0 µm nominal", MUT),
    ]:
        txt(d, (840, y), label, 20, col, True)
        txt(d, (840, y + 30), value, 30, FG, True)
    txt(
        d,
        (91, 675),
        "All 8 apex cuts show the same gap. Al contacts lie outside this section.",
        17,
        MUT,
    )
    im.save(out / "scene_3.png")
    # Scene 4: real individual ring shapes from GDS.
    im, d = base(
        4,
        "Exterior heaters replace inward arcs",
        "2 µm TiN width • 83 µm heater centerline radius • 90° arc • 12 µm terminals",
    )
    center = report["measured_gds_optical_geometry"]["per_ring"][0]["center_um"]
    cx = center[0] - data["origin_um"][0]
    cy = center[1] - data["origin_um"][1]
    world, _ = plan(
        im, data, (50, 190, 760, 468), (cx - 110, cy - 215, cx + 110, cy + 105)
    )
    panel(d, (830, 190, 1390, 710))
    legend(d, 66, 680, (203, 39, 41))
    txt(d, (850, 213), "Why the exterior arc?", 30, FG, True)
    y = lines(
        d,
        (850, 264),
        "Alternating heater orientation avoids the two optical end buses and keeps every metal path outside the ring projection.",
        36,
        23,
    )
    rule(d, 850, y + 10, 520)
    metric(
        d,
        850,
        y + 31,
        "NOMINAL HEATER LENGTH",
        "154.376 µm",
        "Shorter coverage: 25% circumference",
    )
    y += 148
    lines(
        d,
        (850, y),
        "This geometry is not yet a qualified thermal tuner. New metal-loss, temperature and crosstalk solutions are mandatory.",
        37,
        23,
    )
    im.save(out / "scene_4.png")
    # Scene 5: actual landing pad geometry and clearance evidence.
    im, d = base(
        5,
        "Independent contact landings",
        "80 × 80 µm proposed Al landing; 80 µm width matches the pinned DC cross-section.",
    )
    world, _ = plan(
        im, data, (50, 190, 790, 517), (cx - 125, cy - 215, cx + 125, cy + 100)
    )
    panel(d, (860, 190, 1390, 710))
    metric(d, 880, 214, "PAD", "80 × 80 µm", "Height and landing are design choices.")
    metric(
        d,
        880,
        329,
        "AL ROUTE / CONTACT OVERLAP",
        "5 / 5 µm",
        "Measured from serialized GDS polygons.",
    )
    metric(
        d,
        880,
        446,
        "MINIMUM OPTICAL CLEARANCE",
        "1.399 / 5.844 µm",
        "TiN / Al projected, not optical loss.",
    )
    txt(d, (880, 573), "0 projected metal–optical overlaps", 24, GREEN, True)
    lines(
        d,
        (880, 620),
        "Probe pitch, bonding, access and interface rules still require review.",
        36,
        19,
    )
    p = report["ports"][0]["center_um"]
    p = (p[0] - data["origin_um"][0], p[1] - data["origin_um"][1])
    a, b = world((p[0] - 40, p[1] - 47)), world((p[0] + 40, p[1] - 47))
    d.line((a, b), fill=BLUE, width=2)
    for xx, yy in (a, b):
        d.line((xx, yy - 5, xx, yy + 5), fill=BLUE, width=2)
    im.save(out / "scene_5.png")
    # Scene 6
    im, d = base(
        6,
        "Geometry passes. Physical qualification follows.",
        "Local geometry audit and independent KLayout screen are not the foundry's full DRC.",
    )
    panel(d, (50, 190, 680, 700))
    panel(d, (700, 190, 1390, 700))
    txt(d, (75, 213), "VERIFIED IN LAYOUT", 23, GREEN, True)
    for i, (a, b) in enumerate(
        [
            ("8 / 16", "Connected TiN heaters / Al nets"),
            ("0", "Projected metal–optical overlaps"),
            ("0", "Independent KLayout screen markers"),
            ("7", "Layer-specific GDS extracts"),
        ]
    ):
        y = 264 + i * 100
        txt(d, (75, y), a, 36, FG, True)
        txt(d, (230, y + 12), b, 20, MUT)
        rule(d, 75, y + 78, 575)
    txt(d, (730, 213), "REQUIRED BEFORE RELEASE", 23, GOLD, True)
    for i, (a, b) in enumerate(
        [
            ("01  Optical convergence", "3-D coupler and metal-induced loss"),
            (
                "02  Electrothermal verification",
                "Temperature, tuning range, crosstalk, drive",
            ),
            ("03  Manufacturing approval", "Full foundry DRC and packaging interface"),
            ("04  Quantum process evidence", "Independent ≥99% gate-fidelity target"),
        ]
    ):
        y = 264 + i * 100
        txt(d, (730, y), a, 26, FG, True)
        txt(d, (730, y + 38), b, 20, MUT)
        rule(d, 730, y + 78, 630)
    im.save(out / "scene_6.png")


def video(out, narration, path):
    clips = []
    for i in range(1, 7):
        fn = out / f"scene_{i}.png"
        clip = out / f"scene_{i}.mp4"
        # Slight cinematic push-in with safe margins; exact diagrams remain stable.
        filt = (
            "scale=1440:810,setsar=1,fade=t=in:st=0:d=0.22,fade=t=out:st=10.78:d=0.22"
        )
        if i == 1:
            filt = "scale=2880:1620,zoompan=z='1+0.00008*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=264:s=1440x810:fps=24,fade=t=in:st=0:d=0.22,fade=t=out:st=10.78:d=0.22"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-loop",
                "1",
                "-i",
                str(fn),
                "-t",
                "11",
                "-vf",
                filt,
                "-r",
                "24",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "fast",
                "-crf",
                "21",
                str(clip),
            ],
            check=True,
        )
        clips.append(clip)
    concat = out / "concat.txt"
    concat.write_text("".join(f"file '{p.name}'\n" for p in clips))
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat),
            "-i",
            str(narration),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-t",
            "66",
            "-movflags",
            "+faststart",
            str(path),
        ],
        check=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("visual_geometry", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("assets", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--narration", type=Path)
    p.add_argument("--mp4", type=Path)
    a = p.parse_args()
    data = json.loads(a.visual_geometry.read_text())
    report = json.loads(a.report.read_text())
    if data["mask_sha256"] != report["master"]["sha256"]:
        raise ValueError("Visual/report mismatch")
    radial = json.loads(a.report.with_name("r1_radial_sections.json").read_text())
    if (
        radial["gds_sha256"] != data["mask_sha256"]
        or [x["clearance_nm"] for x in radial["sections"]] != [1400] * 8
    ):
        raise ValueError("Recheck apex cross-section before rendering")
    make(data, report, a.assets, a.output)
    if a.narration and a.mp4:
        video(a.output, a.narration, a.mp4)


if __name__ == "__main__":
    main()
