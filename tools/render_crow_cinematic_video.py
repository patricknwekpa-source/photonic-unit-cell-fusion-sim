#!/usr/bin/env python3
"""Render the narrated engineering explainer from a checked nominal contract and CGI stills."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import subprocess
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from render_crow_demo import populations

W,H,FPS,DURATION=1280,720,20,80
BG="#091522"; WHITE="#f2f6f9"; MUTED="#b2c5d4"; CYAN="#59d9f4"; GOLD="#ffc17b"; GREEN="#8de3bb"; LINE="#294158"

@lru_cache(maxsize=None)
def font(s,bold=False):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf",s)

def text(d,x,y,val,size=24,color=WHITE,bold=False,anchor=None):
    d.text((x,y),str(val),font=font(size,bold),fill=color,anchor=anchor)

def line(d,xy,color=LINE,width=2):
    d.line(xy,fill=color,width=width)

def card(d,xy,fill="#132537"):
    d.rounded_rectangle(xy,radius=15,fill=fill,outline="#2b4054",width=1)

def label(d,x,y,v,size=17,color=MUTED):
    text(d,x,y,v,size,color,True)

IMAGE_CACHE={}

def image_panel(im,assets,name,box,u,zoom=.04):
    a=assets[name]; w,h=box[2]-box[0],box[3]-box[1]
    u=round(u*40)/40; key=(name,box,u,zoom)
    if key not in IMAGE_CACHE:
        maxzoom=1+zoom*u
        fitted=ImageOps.fit(a,(round(w*maxzoom),round(h*maxzoom)),Image.Resampling.LANCZOS)
        left=(fitted.width-w)//2;top=(fitted.height-h)//2
        IMAGE_CACHE[key]=fitted.crop((left,top,left+w,top+h))
    im.paste(IMAGE_CACHE[key],box[:2])

def layout(d,chapter,title,subtitle,t):
    text(d,48,27,"PHOTONIC UNIT CELL",17,CYAN,True)
    text(d,1232,27,chapter,15,MUTED,True,"ra")
    text(d,48,68,title,39,WHITE,True)
    text(d,48,122,subtitle,20,MUTED)
    line(d,(48,658,1232,658))
    text(d,48,672,"DESIGN VISUALIZATION  /  NOMINAL DIMENSIONS  /  NOT FABRICATION READY",14,GOLD,True)
    text(d,1232,672,f"{int(t)//60:02}:{int(t)%60:02}  /  01:20",14,MUTED,False,"ra")
    d.rectangle((48,705,48+1184*t/DURATION,708),fill=CYAN)

def metric(d,x,y,big,small,w=250):
    card(d,(x,y,x+w,y+100));text(d,x+16,y+11,big,31,CYAN,True);text(d,x+16,y+57,small,17,MUTED)

def chain(d,g,p=None,y=305):
    xs=np.linspace(111,1169,int(g["ring_count"])); rr=64
    for i,x in enumerate(xs):
        val=0 if p is None else p[i]
        d.ellipse((x-rr,y-rr,x+rr,y+rr),outline="#3b6580",width=3)
        if p is not None:
            d.ellipse((x-rr,y-rr,x+rr,y+rr),outline=(int(58+min(1,val*2)*110),int(100+min(1,val*2)*155),230),width=6)
            d.arc((x-rr+9,y-rr+9,x+rr-9,y+rr-9),-90,-90+360*float(val),fill=CYAN,width=10)
        else:
            d.arc((x-rr+8,y-rr+8,x+rr-8,y+rr-8),-60,240,fill=GOLD,width=3)
        text(d,x,y,str(i+1),24,WHITE,True,"mm")
        if p is not None:
            d.rounded_rectangle((x-29,y+rr+18,x+29,y+rr+112),radius=5,fill="#193044")
            b=94*float(val)
            if b>.5:d.rectangle((x-27,y+rr+112-b,x+27,y+rr+112),fill=CYAN)
            text(d,x,y+rr+135,f"{val:.2f}",17,MUTED,False,"mm")
    return xs

def frame(t,report,assets):
    im=Image.new("RGB",(W,H),BG);d=ImageDraw.Draw(im); chapter=min(7,int(t//10)); u=(t%10)/10
    g=report["geometry"]; h=report["heater"]
    if chapter==0:
        image_panel(im,assets,"hero.png",(0,0,W,H),u,.035)
        # Top and bottom scrim support crisp titles over studio CGI.
        over=Image.new("RGBA",(W,H)); od=ImageDraw.Draw(over)
        for y in range(0,245):od.line((0,y,W,y),fill=(5,13,24,int(215*(1-y/245))))
        for y in range(490,H):od.line((0,y,W,y),fill=(5,13,24,int(220*(y-490)/(H-490))))
        im=Image.alpha_composite(im.convert("RGBA"),over).convert("RGB"); d=ImageDraw.Draw(im)
        text(d,55,45,"OPEN INTEGRATED PHOTONICS",18,CYAN,True)
        text(d,55,86,"Photonic Unit Cell",64,WHITE,True)
        text(d,57,165,"1550 nm SiN300  /  Eight-ring CROW",26,WHITE)
        text(d,56,604,"CONCEPT CGI  •  OPTICAL DEVICE REGION, NOT THE FULL DIE",16,WHITE,True)
        text(d,56,640,"Cladding omitted; vertical dimensions exaggerated for visibility.",17,MUTED)
        text(d,56,672,"NOT FABRICATED OR QUALIFIED",16,GOLD,True)
    elif chapter==1:
        layout(d,"ARCHITECTURE","A compact eight-resonator chain","Ring centerline geometry from the active design; widths exaggerated in this schematic.",t)
        xs=chain(d,g,y=311)
        # input/output buses stop at their end rings
        line(d,(48,237,163,237),CYAN,5);line(d,(1116,384,1232,384),CYAN,5)
        text(d,50,211,"INPUT BUS",15,CYAN,True);text(d,1230,392,"OUTPUT BUS",15,CYAN,True,"ra")
        yy=415;line(d,(xs[0],yy,xs[-1],yy),MUTED,2);line(d,(xs[0],yy-10,xs[0],yy+10),MUTED);line(d,(xs[-1],yy-10,xs[-1],yy+10),MUTED)
        text(d,640,434,f'{g["pitch_um"]:g} µm center pitch   •   {g["span_um"]:g} µm total ring-array span',20,MUTED,True,"ma")
        metric(d,48,520,f'{g["radius_um"]:g} µm',"ring centerline radius",270)
        metric(d,347,520,f'{g["waveguide_width_um"]:g} µm',"waveguide width",270)
        metric(d,646,520,f'{g["gap_um"]:g} µm',"ring-to-ring edge gap",270)
        metric(d,945,520,f'{g["bus_gap_um"]:g} µm',"bus-to-ring edge gap",287)
    elif chapter==2:
        layout(d,"LAYER STACK","The material stack","Exploded concept view; spacing and thickness visually exaggerated. Patterned films shown separately.",t)
        image_panel(im,assets,"stack.png",(470,158,1232,635),u,.025);d=ImageDraw.Draw(im)
        layers=report["physical_layers"]
        rows=[(layers[5],"Al electrical contact", f'{layers[5]["thickness_um"]*1000:g} nm nominal', "#c6d4dc"),(layers[4],"TiN heater film",f'{layers[4]["thickness_um"]*1000:g} nm nominal',GOLD),(layers[3],"Top SiO₂ cladding",f'{layers[3]["thickness_um"]:g} µm nominal',"#9cc8d9"),(layers[2],"SiN optical core",f'{layers[2]["thickness_um"]*1000:g} nm nominal',CYAN),(layers[1],"Buried SiO₂",f'{layers[1]["thickness_um"]:g} µm nominal',"#75a6be"),(layers[0],"Silicon handle","Thickness unspecified","#8b9db0")]
        for j,(_,name,dim,color) in enumerate(rows):
            yy=169+j*75
            d.rounded_rectangle((48,yy,62,yy+48),radius=5,fill=color)
            text(d,77,yy,name,22,WHITE,True);text(d,78,yy+29,dim,18,MUTED)
        text(d,1209,610,"Not to scale",16,GOLD,True,"ra")
    elif chapter==3:
        layout(d,"PATTERNED FILMS","Engineering the metal and mask layers","Heater topology follows the candidate configuration; the vertical contact details are schematic.",t)
        image_panel(im,assets,"heater.png",(48,160,632,636),u,.045);d=ImageDraw.Draw(im)
        card(d,(657,160,1232,636))
        rows=[("39/0  TiN heater",f'{h["width_um"]:g} µm wide  •  {h["radius_um"]:g} µm radius  •  {h["sweep_deg"]:g}° arc'),("41/0  Al contacts",f'{h["pad_size_um"]:g} × {h["pad_size_um"]:g} µm pads  •  {h["pad_count"]} total'),("203/0  SiN waveguides","Core rings, strip buses and standard grating core"),("204/0  Grating features","Standard component mask; not another film"),("22/0  Cladding opening","Intentionally empty in the candidate"),("99/0 + 100/0","Floorplan and labels only, not physical films")]
        for j,(title,desc) in enumerate(rows):
            yy=174+j*75;text(d,676,yy,title,23,GOLD if j<2 else CYAN,True);text(d,677,yy+32,desc,16,MUTED)
    elif chapter==4:
        layout(d,"OPTICAL FUNCTION","Why the optical platform fits","High-index SiN core with oxide cladding guides near-infrared light; evanescent overlap couples rings.",t)
        tau=u*12;p=populations(g["ring_count"],tau)[0]
        chain(d,g,p,y=282)
        card(d,(48,566,1232,638));text(d,70,580,f"Normalized Jt = {tau:.2f}",22,CYAN,True)
        text(d,1208,580,f"Σ relative energy = {sum(p):.3f}",22,GREEN,True,"ra")
        text(d,70,611,"Ideal closed, lossless coupled-mode calculation; coupling J is uncalibrated, not a physical time or field map.",17,MUTED)
    elif chapter==5:
        layout(d,"COUPLING DESIGN","Why the 500 nm gap matters","The lateral spacing is a design input, not a measured coupling coefficient.",t)
        image_panel(im,assets,"detail.png",(48,160,700,636),u,.045);d=ImageDraw.Draw(im)
        card(d,(722,160,1232,636))
        text(d,742,180,"Local gap detail",25,WHITE,True)
        # 1.2 : 0.5 : 1.2 true relative strip/gap widths
        cx=975; scale=112; w=g["waveguide_width_um"]*scale; gap=g["gap_um"]*scale
        for left in (cx-gap/2-w,cx+gap/2):
            d.rounded_rectangle((left,250,left+w,360),radius=3,fill="#2386ac",outline=CYAN,width=2)
        line(d,(cx-gap/2,382,cx+gap/2,382),GOLD,3);line(d,(cx-gap/2,372,cx-gap/2,391),GOLD);line(d,(cx+gap/2,372,cx+gap/2,391),GOLD)
        text(d,cx,399,"0.5 µm edge gap",21,GOLD,True,"ma")
        text(d,742,448,"1.2 µm waveguides",21,WHITE,True)
        text(d,742,485,"Intentional close coupling, not",19,MUTED);text(d,742,512,"the 10 µm general isolation guidance.",19,MUTED)
        text(d,742,562,"Requires 3D convergence and foundry review.",16,GOLD,True)
    elif chapter==6:
        layout(d,"THERMAL CONTROL","Tune the rings independently","TiN thermal trim adjusts resonance slowly; this is not a fast electro-optic modulator.",t)
        image_panel(im,assets,"heater.png",(48,160,685,636),u,.045);d=ImageDraw.Draw(im)
        card(d,(707,160,1232,636))
        text(d,727,176,"Design intention",24,WHITE,True)
        text(d,727,215,"Eight heaters, sixteen Al contacts",21,GOLD,True)
        text(d,727,248,f'{h["min_planar_clearance_um"]:g} µm projected optical clearance',19,MUTED)
        line(d,(727,293,1212,293))
        text(d,727,313,"Why retain the oxide?",24,WHITE,True)
        text(d,727,351,"500 nm gaps are below the 600 nm",18,MUTED)
        text(d,727,377,"dense-opening undercut warning.",18,MUTED)
        line(d,(727,420,1212,420))
        text(d,727,438,"What must be measured",23,WHITE,True)
        for j,v in enumerate(("•  Metal-induced optical loss","•  Thermal crosstalk and tuning range","•  Safe drive and contact resistance")):
            text(d,730,474+j*36,v,18,GOLD)
    else:
        layout(d,"QUALIFICATION","The path from model to device","Separate heralded quantum-gate research; the passive SiN300 CROW is not a demonstrated gate.",t)
        card(d,(48,164,1232,352));text(d,72,180,"99%+",72,GREEN,True);text(d,75,279,"conditional fidelity acceptance target",25,WHITE)
        text(d,1208,184,"94.21%",54,GOLD,True,"ra");text(d,1208,267,"legacy modeled scenario, not measured",20,MUTED,False,"ra")
        line(d,(75,325,1208,325),LINE,6);line(d,(75,325,75+1133*.9421,325),GOLD,6);line(d,(75+1133*.99,312,75+1133*.99,337),GREEN,3)
        for j,(a,b) in enumerate([("Converge 3D optics","Port-normalized complex coupling and loss"),("Calibrate thermal response","Measured devices, heater limits and crosstalk"),("Qualify & release","Tomography, independent review, full foundry DRC")]):
            y=375+j*84;card(d,(48,y,1232,y+69));text(d,68,y+10,a,25,CYAN,True);text(d,535,y+17,b,20,MUTED)
    return im

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--assets",type=Path,required=True);p.add_argument("--contract",type=Path,required=True);p.add_argument("--audio",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--preview",type=Path)
    args=p.parse_args();r=json.loads(args.contract.read_text());assets={n:Image.open(args.assets/n).convert("RGB") for n in ("hero.png","detail.png","stack.png","heater.png")}
    if args.preview:
        args.preview.mkdir(parents=True,exist_ok=True)
        for i in range(8):frame(10*i+5,r,assets).save(args.preview/f"scene_{i+1}.png")
        return
    args.output.parent.mkdir(parents=True,exist_ok=True)
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-"]
    if args.audio:cmd+=["-i",str(args.audio),"-map","0:v:0","-map","1:a:0","-af","apad","-t",str(DURATION),"-c:a","aac","-b:a","96k"]
    else:cmd+=["-an"]
    cmd+=["-c:v","libx264","-preset","fast","-crf","25","-pix_fmt","yuv420p","-movflags","+faststart",str(args.output)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for i in range(FPS*DURATION):
            proc.stdin.write(frame(i/FPS,r,assets).tobytes())
        proc.stdin.close()
        if proc.wait():raise RuntimeError("ffmpeg failed")
if __name__=="__main__":main()
