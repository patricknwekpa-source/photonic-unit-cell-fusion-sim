"""Blender 4.x headless CGI. Design illustration only, not an optical field or fabricated chip."""
import bpy, math, json, sys
from pathlib import Path
from mathutils import Vector

argv=sys.argv[sys.argv.index("--")+1:]
contract=json.loads(Path(argv[0]).read_text())
out=Path(argv[1]); out.mkdir(parents=True,exist_ok=True)
requested=set(argv[2:])
g=contract["geometry"]; h=contract["heater"]
sc=1/g["radius_um"]

def material(name,col,metal=0,rough=.28,emission=0):
    m=bpy.data.materials.new(name); m.diffuse_color=(*col,1); m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF"); p.inputs["Base Color"].default_value=(*col,1)
    p.inputs["Metallic"].default_value=metal; p.inputs["Roughness"].default_value=rough
    if emission:
        p.inputs["Emission Color"].default_value=(*col,1); p.inputs["Emission Strength"].default_value=emission
    return m

def cube(name,pos,dim,mat,bevel=.025):
    bpy.ops.mesh.primitive_cube_add(size=1,location=pos)
    o=bpy.context.object;o.name=name;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.data.materials.append(mat)
    if bevel:
        b=o.modifiers.new("Machined edges","BEVEL");b.width=bevel;b.segments=3
        o.modifiers.new("Face normals","WEIGHTED_NORMAL")
    return o

def arc(name,cx,cy,z,r,w,th,start,end,mat):
    n=max(20,int((end-start)*.8)); verts=[]; faces=[]
    for i in range(n+1):
        t=math.radians(start+(end-start)*i/n)
        for rr,zz in ((r-w/2,z),(r+w/2,z),(r+w/2,z+th),(r-w/2,z+th)):
            verts.append((cx+rr*math.cos(t),cy+rr*math.sin(t),zz))
    for i in range(n):
        j=i*4
        for k in range(4): faces.append((j+k,j+(k+1)%4,j+4+(k+1)%4,j+4+k))
    faces.extend([(3,2,1,0),(4*n,4*n+1,4*n+2,4*n+3)])
    mesh=bpy.data.meshes.new(name);mesh.from_pydata(verts,[],faces);mesh.update()
    o=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(o);o.data.materials.append(mat)
    return o

def rod(name,a,b,width,th,mat):
    d=Vector(b)-Vector(a);mid=(Vector(a)+Vector(b))/2
    o=cube(name,mid,(d.length,width,th),mat,bevel=min(width*.16,th*.12))
    o.rotation_euler[2]=math.atan2(d.y,d.x); return o

def aim(o,target):
    o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()

def light(name,loc,power,color,size,target=(0,0,0)):
    bpy.ops.object.light_add(type="AREA",location=loc);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.color=color;o.data.shape="DISK";o.data.size=size;aim(o,target)

def setup(campos,target,scale):
    bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
    scene=bpy.context.scene;scene.render.engine="CYCLES";scene.cycles.samples=24;scene.cycles.use_denoising=False
    scene.render.resolution_x=1440;scene.render.resolution_y=810;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.film_transparent=False
    scene.world.color=(.12,.13,.18)
    scene.view_settings.view_transform="AgX"
    bpy.ops.object.camera_add(location=campos);cam=bpy.context.object;aim(cam,target);cam.data.type="ORTHO";cam.data.ortho_scale=scale;scene.camera=cam
    light("Key softbox",(-4,-7,11),1900,(.73,.85,1),8,target)
    light("Warm rim",(4,7,8),2200,(1,.77,.49),6,target)
    light("Soft fill",(0,0,12),800,(.75,.92,1),10,target)
    m={"floor":material("Midnight studio",(.018,.029,.046),.15,.42),
       "silicon":material("Silicon handle",(.09,.14,.20),.65,.25),
       "box":material("Buried oxide",(.20,.38,.51),.22,.33),
       "clad":material("Top oxide (illustrative color)",(.44,.65,.74),.12,.30),
       "core":material("SiN",(.045,.45,.68),.42,.25,.14),
       "tin":material("TiN",(.64,.37,.10),.77,.24),
       "al":material("Al",(.69,.75,.82),.91,.22)}
    cube("Studio plinth",(0,0,-1.3),(100,100,.15),m["floor"],0)
    return m

def ring(cx,cy,index,m,exag=1.0):
    # In-plane centerline dimensions preserved; linewidths and height enhanced for legibility.
    arc("SiN ring",cx,cy,.08,1,g["waveguide_width_um"]*sc*exag,.055,0,360,m["core"])
    start=300 if (index%2==0 and index!=g["ring_count"]-1) else 120
    rr=h["radius_um"]*sc; hw=h["width_um"]*sc*exag
    arc("TiN arc",cx,cy,.16,rr,hw,.04,start,start+h["sweep_deg"],m["tin"])
    for angle in (start,start+h["sweep_deg"]):
        t=math.radians(angle); px=cx+(rr-h["lead_length_um"]*sc)*math.cos(t);py=cy+(rr-h["lead_length_um"]*sc)*math.sin(t)
        rod("Inward radial lead",(cx+rr*math.cos(t),cy+rr*math.sin(t),.18),(px,py,.18),hw,.04,m["tin"])
        cube("Al contact pad",(px,py,.215),(h["pad_size_um"]*sc,h["pad_size_um"]*sc,.07),m["al"],.014)

def save(name):
    if requested and name not in requested: return
    bpy.context.scene.render.filepath=str(out/name)
    bpy.ops.render.render(write_still=True)

# 1: wide chip region, cutaway (top oxide visually omitted).
m=setup((-7,-13,13),(0,0,0),21)
cube("Truncated silicon handle",(0,0,-.55),(19.4,4.0,.85),m["silicon"],.12)
cube("Buried oxide",(0,0,-.08),(19.35,3.95,.19),m["box"],.08)
for i,x in enumerate(g["centers_um"]): ring(x*sc,0,i,m,1.0)
offset=(g["outer_radius_um"]+g["bus_gap_um"]+g["waveguide_width_um"]/2)*sc
start=g["centers_um"][0]*sc;end=g["centers_um"][-1]*sc
rod("Input end bus",(start-1.65,offset,.105),(start+.50,offset,.105),g["waveguide_width_um"]*sc,.055,m["core"])
rod("Output end bus",(end-.5,-offset,.105),(end+1.65,-offset,.105),g["waveguide_width_um"]*sc,.055,m["core"])
save("hero.png")

# 2: enlarged end-ring optical and heater layout, same nominal center/radius ratio.
m=setup((-2.8,-5.4,6.3),(0,0,0),4.5)
cube("Truncated silicon handle",(0,0,-.48),(4.3,3.3,.7),m["silicon"],.08)
cube("Buried oxide",(0,0,-.04),(4.28,3.28,.18),m["box"],.05)
ring(-g["pitch_um"]*sc/2,0,0,m,1.0);ring(g["pitch_um"]*sc/2,0,1,m,1.0)
offset=(g["outer_radius_um"]+g["bus_gap_um"]+g["waveguide_width_um"]/2)*sc
rod("Input bus",(-2.05,offset,.105),(-.51,offset,.105),g["waveguide_width_um"]*sc,.055,m["core"])
save("detail.png")

# 3: exploded stack. Lateral scale adjusted around a local cross-section.
# Separate films and exaggerated layer spacing prevent implying measured z coordinates.
m=setup((8,-11,7),(0,0,1.6),10.2)
cube("Silicon handle (truncated)",(0,0,-.35),(5.8,3.6,.7),m["silicon"],.08)
cube("BOX 3 um (nominal)",(0,0,.55),(5.5,3.35,.28),m["box"],.035)
cube("SiN local waveguide core 300 nm",(0,0,1.35),(4.7,.45,.12),m["core"],.022)
cube("Top oxide 2 um (nominal)",(0,0,2.18),(5.5,3.35,.20),m["clad"],.04)
# Heater and Al are patterned and shown separately; no detailed vertical-contact interface inferred.
arc("Partial TiN trace",0,0,2.95,1.03,.22,.11,20,320,m["tin"])
for angle in (20,320):
    rad=math.radians(angle);x=.55*math.cos(rad);y=.55*math.sin(rad)
    rod("Heater lead",(1.03*math.cos(rad),1.03*math.sin(rad),3.0),(x,y,3.0),.22,.11,m["tin"])
    cube("Al contact sample",(x,y,3.75),(.52,.52,.11),m["al"],.025)
save("stack.png")

# 4: one ring and two leads/pads, detailed local cutaway.
m=setup((2.9,-4.7,5.8),(0,0,0),3.8)
cube("Truncated silicon",(0,0,-.42),(3.2,3.2,.60),m["silicon"],.07)
cube("Buried oxide",(0,0,-.03),(3.15,3.15,.16),m["box"],.04)
ring(0,0,0,m,1.0)
save("heater.png")
