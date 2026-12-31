"""Headless Blender. Audited in-plane polygons; vertical scale deliberately expanded.
Illustration of mask placement, not a foundry process cross-section or field solution.
"""

import bpy, json, math, sys
from mathutils import Vector
from pathlib import Path

a = sys.argv[sys.argv.index("--") + 1 :]
data = json.loads(Path(a[0]).read_text())
out = Path(a[1])
out.mkdir(parents=True, exist_ok=True)
S = 1 / 80


def mat(name, c, metal=0, rough=0.3):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*c, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    return m


def cube(name, pos, size, m, bevel=0.025):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    o.name = name
    o.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(m)
    if bevel:
        b = o.modifiers.new("edge finish", "BEVEL")
        b.width = bevel
        b.segments = 3
    return o


def mask(layer, z, th, m):
    verts = []
    faces = []

    def v(p, h):
        verts.append((p[0] * S, p[1] * S, h))
        return len(verts) - 1

    for shape in data["masks"][str(layer)]:
        for t in shape["triangles"]:
            faces.append(tuple(v(p, z + th) for p in t))
            faces.append(tuple(v(p, z) for p in t[::-1]))
        for boundary in shape["boundaries"]:
            for p, q in zip(boundary, boundary[1:] + boundary[:1]):
                faces.append((v(p, z), v(q, z), v(q, z + th), v(p, z + th)))
    mesh = bpy.data.meshes.new(f"GDS {layer}/0")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    o = bpy.data.objects.new(f"GDS {layer}/0", mesh)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(m)


def aim(o, t):
    o.rotation_euler = (Vector(t) - o.location).to_track_quat("-Z", "Y").to_euler()


def light(pos, power, color, size):
    bpy.ops.object.light_add(type="AREA", location=pos)
    o = bpy.context.object
    o.data.energy = power
    o.data.color = color
    o.data.shape = "DISK"
    o.data.size = size
    aim(o, (0, 0, 0))


def render(name, target, camloc, scale, exploded=False):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 21
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.world.color = (0.13, 0.16, 0.21)
    scene.view_settings.view_transform = "AgX"
    m = [
        mat("silicon", (0.07, 0.11, 0.16), 0.68),
        mat("buried oxide", (0.14, 0.25, 0.36), 0.24),
        mat("SiN protected mask", (0.10, 0.51, 0.74), 0.32),
        mat("etch mask overlay", (0.025, 0.09, 0.16), 0.15),
        mat("TiN pattern", (0.48, 0.26, 0.10), 0.8),
        mat("Al pattern", (0.70, 0.76, 0.81), 0.88, 0.22),
        mat("top oxide", (0.27, 0.44, 0.52), 0.15),
    ]
    w, h = data["extent_um"][0] * S + 1.0, data["extent_um"][1] * S + 0.8
    cube(
        "Silicon handle cutaway (thickness unspecified)",
        (0, 0, -0.50),
        (w, h, 0.50),
        m[0],
    )
    cube("BOX schematic slab", (0, 0, -0.13), (w, h, 0.24), m[1])
    mask(203, 0, 0.04, m[2])
    mask(204, 0.045, 0.006, m[3])
    # Top-cladding plate deliberately displaced (exploded only) so optical mask remains visible.
    if exploded:
        cube("Top oxide displaced cutaway", (0, 0, 0.46), (w, h, 0.16), m[6])
        mask(39, 0.80, 0.04, m[4])
        mask(41, 0.95, 0.04, m[5])
    else:
        # Transparent cladding omitted in assembled mask-view: metal height exaggerated.
        mask(39, 0.19, 0.05, m[4])
        mask(41, 0.24, 0.06, m[5])
    bpy.ops.object.camera_add(location=camloc)
    cam = bpy.context.object
    aim(cam, target)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = scale
    scene.camera = cam
    light((-7, -10, 15), 3500, (0.72, 0.85, 1), 11)
    light((9, 8, 12), 4200, (1, 0.84, 0.63), 9)
    light((0, 0, 16), 1800, (0.80, 0.93, 1), 14)
    scene.render.filepath = str(out / (name + ".png"))
    bpy.ops.render.render(write_still=True)


render("hero", (0, 0, 0), (2, -18, 25), 29)
render("stack", (0, 0, 0.2), (2, -20, 16), 30, True)
render("detail", (-7, -0.6, 0), (-4, -10, 13), 8.7)
