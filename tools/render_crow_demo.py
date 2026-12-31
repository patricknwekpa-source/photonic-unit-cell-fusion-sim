#!/usr/bin/env python3
"""Reproducible, dimensionless coupled-mode illustration; NOT a Maxwell solver."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import subprocess

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
W, H, FPS, DURATION = 960, 540, 20, 32
BG, CARD, INK, MUTED = "#0b1827", "#122439", "#e7f3fc", "#9fb5c9"
CYAN, GOLD, TEAL = "#5dd9fa", "#ffc675", "#6fe7b7"


def configuration(root=ROOT):
    a = yaml.safe_load((root / "config/open_pdk_architecture.yaml").read_text())["architecture"]
    s = yaml.safe_load((root / "config/open_pdk_target.yaml").read_text())["stack"]
    g = a["optical_geometry"]
    if a["platform"] != "SiN300" or not 2 <= g["ring_count"] <= 10:
        raise ValueError("Demo supports the active SiN300 ring chain only")
    if not math.isclose(g["ring_pitch_um"], 2*g["ring_centerline_radius_um"] +
                        g["waveguide_width_um"] + g["ring_to_ring_edge_gap_um"]):
        raise ValueError("Geometry pitch inconsistent with radius, width and gap")
    return a, s


def populations(n, tau, detuned=None, delta=0.0):
    """|a_i|², i da/dτ = H a, τ = Jt, H off-diagonal = 1.

    A closed lossless chain, initially excited at site 1. No physical J, loss,
    injection, bus loading, measured field or temperature is inferred.
    """
    if n < 2 or not np.isfinite(delta) or not np.all(np.isfinite(tau)):
        raise ValueError("Invalid chain or non-finite time/detuning")
    h = np.eye(n, k=1) + np.eye(n, k=-1)
    if detuned is not None:
        if not 0 <= detuned < n:
            raise ValueError("Invalid detuned site")
        h[detuned, detuned] = delta
    lam, u = np.linalg.eigh(h)
    times = np.atleast_1d(tau)
    state = (np.exp(-1j * times[:, None] * lam[None, :]) * u[0, :]) @ u.T
    return abs(state)**2


def font(size, bold=False):
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "") + ".ttf"
    return ImageFont.truetype(path, size)


def mix(color1, color2, v):
    c = lambda s: [int(s[i:i+2], 16) for i in (1, 3, 5)]
    return tuple(round(a+(b-a)*min(1,max(0,v))) for a,b in zip(c(color1), c(color2)))


def frame(t, a, s):
    im = Image.new("RGB", (W,H), BG)
    d = ImageDraw.Draw(im)
    def txt(x,y,content,size=18,fill=INK,bold=False,anchor=None):
        d.text((x,y),content,font=font(size,bold),fill=fill,anchor=anchor)
    def card(box): d.rounded_rectangle(box, radius=16, fill=CARD, outline="#233f57", width=1)
    def base(k, subtitle):
        txt(35,25,"PHOTONIC UNIT CELL",17,CYAN,True)
        txt(925,25,"RESEARCH DEMONSTRATOR",13,MUTED,True,"ra")
        txt(35,56,k,34,INK,True)
        txt(35,101,subtitle,16,MUTED)
        d.line((35,493,925,493),fill="#294053",width=1)
        txt(35,507,"ILLUSTRATIVE MODEL  •  NO MEASURED DEVICE DATA  •  NOT FABRICATION READY",13,GOLD,True)
        d.rectangle((35,532,35+890*t/DURATION,535),fill=CYAN)
    n=a["optical_geometry"]["ring_count"]; g=a["optical_geometry"]
    def chain(y, energy=None, hot=False):
        xs=np.linspace(92,868,n); rad=min(42,int((xs[1]-xs[0])/2)-2)
        for i,x in enumerate(xs):
            val=0 if energy is None else float(energy[i])
            d.ellipse((x-rad,y-rad,x+rad,y+rad),fill=mix("#10273d","#1f85af",min(1,val*2)),outline=mix("#3c6881",CYAN,min(1,val*3+.2)),width=5)
            d.arc((x-rad+8,y-rad+8,x+rad-8,y+rad-8),-60,240,fill=GOLD if hot and i==n//2 else "#ab8352",width=3)
            txt(x,y,str(i+1),18,INK,True,"mm")
            if energy is not None:
                d.rounded_rectangle((x-28,y+rad+16,x+28,y+rad+77),radius=5,fill="#203b50")
                bar=60*val
                d.rectangle((x-27,y+rad+77-bar,x+27,y+rad+77),fill=CYAN)
                txt(x,y+rad+91,f"{val:.2f}",14,MUTED,False,"mm")
        if energy is None:
            txt(35,y-65,"Schematic ring chain  /  gaps exaggerated",14,MUTED)
    if t < 8:
        base("An eight-ring optical circuit", "Nominal SiN300 geometry from the active repository configuration")
        chain(236)
        for i,(big,small) in enumerate([(f'{a["operating_wavelength_nm"]} nm',"design wavelength"),(f'{g["ring_centerline_radius_um"]:g} µm',"ring radius"),(f'{g["ring_to_ring_edge_gap_um"]:g} µm',"intentional gap"),(f'{s["core"]["thickness_um"]*1000:g} nm',"SiN core")]):
            x=35+i*228;card((x,352,x+211,465));txt(x+15,369,big,27,CYAN,True);txt(x+15,418,small,15,MUTED)
    elif t < 16.8:
        base("Energy exchange across the chain","Lossless nearest-neighbor coupled-mode model  |  initial excitation in ring 1")
        tau=(t-8)/8.8*12
        p=populations(n,tau)[0]
        chain(200,p)
        card((35,369,925,468));txt(53,384,f"Normalized time Jt = {tau:.2f}",23,CYAN,True)
        txt(53,420,"Relative stored energy |aᵢ|² per ring. Coupling J is not calibrated; no physical time scale.",16,MUTED)
        txt(907,385,f"Σ energy = {sum(p):.3f}",19,TEAL,True,"ra")
    elif t < 24.3:
        base("Thermal tuning changes resonance","Illustrative detuning of one ring; no heater power or temperature prediction")
        tau=(t-16.8)/7.5*12
        p=populations(n,tau,detuned=n//2,delta=3)[0]
        chain(200,p,True)
        card((35,369,925,468));txt(53,382,f"Ring {n//2+1}: Δ/J = 3 (assumed)",22,GOLD,True)
        txt(53,420,"TiN heaters are quasi-static trim candidates. Full thermal and optical calibration are pending.",16,MUTED)
        txt(907,385,f"Jt = {tau:.2f}",19,CYAN,True,"ra")
    else:
        base("The path to a qualified quantum gate","Separate conditional CZ research model; the passive CROW is not a demonstrated gate")
        card((35,143,925,300))
        txt(57,164,"99%+",58,TEAL,True);txt(60,235,"conditional fidelity target",19,INK)
        txt(910,166,"94.21%",46,GOLD,True,"ra");txt(910,231,"legacy scenario, not measured",17,MUTED,False,"ra")
        d.line((57,274,902,274),fill="#405568",width=5)
        d.line((57,274,57+845*.9421,274),fill=GOLD,width=5)
        d.line((57+845*.99,261,57+845*.99,287),fill=TEAL,width=3)
        card((35,315,925,468))
        for i,line in enumerate(["01  Converge finite 3-D optical coupling and S-parameters","02  Calibrate thermal response, loss and device measurements","03  Independently verify gate tomography and foundry approval"]):
            txt(55,332+i*40,line,20,INK if i==0 else MUTED,i==0)
    return im


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--audio",type=Path,help="Optional original narration WAV")
    args=parser.parse_args()
    a,s=configuration()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-"]
    if args.audio:
        cmd += ["-i",str(args.audio),"-map","0:v:0","-map","1:a:0","-af","volume=7dB,apad","-c:a","aac","-b:a","96k","-t",str(DURATION)]
    else:
        cmd += ["-an"]
    cmd += ["-c:v","libx264","-preset","fast","-crf","24","-pix_fmt","yuv420p","-movflags","+faststart",str(args.output)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        assert proc.stdin is not None
        for i in range(FPS*DURATION):
            proc.stdin.write(frame(i/FPS,a,s).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("ffmpeg render failed")


if __name__=="__main__":
    main()
