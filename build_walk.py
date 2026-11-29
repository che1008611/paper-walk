import math
import os
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(r"D:\数据opencode\projects\paper-walk")
SRC = ROOT / "in" / "character_src.png"
FBX = Path(r"C:\Users\<user>\Downloads\Walking.fbx")
OUT = ROOT / "out"
OUT.mkdir(parents=True, exist_ok=True)

CYCLE = 42          # frames per step cycle, taken from the Walking.fbx action
STEPS = 3
FRAMES = CYCLE * STEPS

bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene


def sel(o):
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


# ---------------- 1. anyimage: image empty -> extruded card ----------------
img = bpy.data.images.load(str(SRC))
img.pack()
ref = bpy.data.objects.new("anyimage_ref", None)
ref.empty_display_type = "IMAGE"
ref.use_empty_image_alpha = True
ref.empty_display_size = 1.0
ref.data = img
ref.rotation_euler = (math.pi / 2, 0, 0)
scene.collection.objects.link(ref)
bpy.context.view_layer.update()
sel(ref)
print("CONVERT", bpy.ops.anyimage.convert_to_plane())
card = bpy.context.object
card.name = "Card"

from bl_ext.user_default.anyimage.common.object import modifier_input_identifier, set_modifier_input
mod = card.modifiers[0]
for nm, val in (("Subdivide", 4), ("Thickness", 0.02)):
    set_modifier_input(mod, modifier_input_identifier(mod.node_group, nm), val)
card.update_tag()
bpy.context.view_layer.update()
print("BAKE", bpy.ops.anyimage.bake_mesh())
print("CARD verts", len(card.data.vertices))

# normalize to 1.72 m tall, feet at z=0, centred on x=0
h = card.dimensions.z
card.scale = (1.72 / h,) * 3
bpy.context.view_layer.update()
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
xs = [v.co.x for v in card.data.vertices]
zs = [v.co.z for v in card.data.vertices]
card.location = (-(min(xs) + max(xs)) / 2, 0, -min(zs))
bpy.context.view_layer.update()
print("CARD dims", tuple(round(v, 3) for v in card.dimensions))

# ---------------- 2. walk source: keep the fbx rig as hidden provenance ----------------
bpy.ops.import_scene.fbx(filepath=str(FBX), automatic_bone_orientation=False)
arm = next(o for o in bpy.context.selected_objects if o.type == "ARMATURE")
arm.name = "Src_Walking_fbx"
for o in list(bpy.context.selected_objects):
    if o is not arm and o.type == "MESH":
        bpy.data.objects.remove(o, do_unlink=True)
print("ACTION", arm.animation_data.action.name, arm.animation_data.action.frame_range[:])
src = bpy.data.collections.new("SRC_Walking_fbx")
scene.collection.children.link(src)
for o in bpy.context.selected_objects:
    if o is arm:
        scene.collection.objects.unlink(o)
        src.objects.link(o)
src.hide_render = True
src.hide_viewport = True

# ---------------- 3. authored in-place walk on the card ----------------
card.rotation_mode = "XYZ"
base_rot = tuple(card.rotation_euler)
base_loc = tuple(card.location)
YAO = math.radians(7.0)
ROL = math.radians(3.2)
BOB = 0.014
SWA = 0.022

for f in range(1, FRAMES + 1):
    p = 2 * math.pi * (f - 1) / CYCLE
    card.rotation_euler = (base_rot[0], base_rot[1] + YAO * math.sin(p),
                           base_rot[2] - ROL * math.cos(p))
    card.keyframe_insert("rotation_euler", frame=f)
    card.location = (base_loc[0] + SWA * math.sin(p), base_loc[1],
                     base_loc[2] + BOB * (0.5 - 0.5 * math.cos(2 * p)))
    card.keyframe_insert("location", frame=f)


def all_fcurves(action):
    if hasattr(action, "fcurves"):
        yield from action.fcurves
        return
    for layer in action.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                yield from bag.fcurves


# ---------------- 4. treadmill floor ----------------
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
floor = bpy.context.object
floor.name = "Floor"
fm = bpy.data.materials.new("FloorTiles")
fm.use_nodes = True
nt = fm.node_tree
bsdf = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
tc = nt.nodes.new("ShaderNodeTexCoord")
chk = nt.nodes.new("ShaderNodeTexChecker")
chk.inputs["Scale"].default_value = 3.0
chk.inputs["Color1"].default_value = (0.130, 0.138, 0.152, 1)
chk.inputs["Color2"].default_value = (0.085, 0.091, 0.102, 1)
mp = nt.nodes.new("ShaderNodeMapping")
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], chk.inputs["Vector"])
nt.links.new(chk.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.62
floor.data.materials.append(fm)

mpx = mp.inputs["Location"]
# checker period is 2/scale metres; travel 6 periods so the last frame loops cleanly
dist = 6 * (2.0 / chk.inputs["Scale"].default_value)
for f, x in ((1, 0.0), (FRAMES, -dist)):
    mpx.default_value = (x, 0, 0)
    mpx.keyframe_insert("default_value", frame=f)
for fc in all_fcurves(nt.animation_data.action):
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

# contact shadow: soft blob that tracks the feet and breathes with the step
bpy.ops.mesh.primitive_circle_add(vertices=48, radius=0.46, fill_type="NGON", location=(0, 0, 0.004))
blob = bpy.context.object
blob.name = "ShadowBlob"
bm = bpy.data.materials.new("ShadowMat")
bm.use_nodes = True
bnt = bm.node_tree
bb = next(n for n in bnt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
bb.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1)
bb.inputs["Roughness"].default_value = 1.0
b2tc = bnt.nodes.new("ShaderNodeTexCoord")
b2mp = bnt.nodes.new("ShaderNodeMapping")
b2mp.inputs["Scale"].default_value = (2.2, 2.2, 2.2)
b2gr = bnt.nodes.new("ShaderNodeTexGradient")
b2gr.gradient_type = "SPHERICAL"
b2ra = bnt.nodes.new("ShaderNodeValToRGB")
b2ra.color_ramp.elements[0].position = 0.05
b2ra.color_ramp.elements[0].color = (0, 0, 0, 0)
b2ra.color_ramp.elements[1].position = 0.80
b2ra.color_ramp.elements[1].color = (0.45, 0.45, 0.45, 1)
bnt.links.new(b2tc.outputs["Object"], b2mp.inputs["Vector"])
bnt.links.new(b2mp.outputs["Vector"], b2gr.inputs["Vector"])
bnt.links.new(b2gr.outputs["Color"], b2ra.inputs["Fac"])
bnt.links.new(b2ra.outputs["Alpha"], bb.inputs["Alpha"])
try:
    bm.surface_render_method = "BLENDED"
except AttributeError:
    bm.blend_method = "BLEND"
bm.use_backface_culling = False
blob.data.materials.append(bm)
for f in range(1, FRAMES + 1):
    p = 2 * math.pi * (f - 1) / CYCLE
    s = 1.0 - 0.07 * (0.5 - 0.5 * math.cos(2 * p))
    blob.scale = (s, s * 0.72, 1.0)
    blob.keyframe_insert("scale", frame=f)
    blob.location = (SWA * 0.5 * math.sin(p), 0, 0.004)
    blob.keyframe_insert("location", frame=f)

# ---------------- 5. lights + camera ----------------
def area(name, loc, energy, size, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, "AREA")
    d.energy = energy
    d.size = size
    d.color = color
    o = bpy.data.objects.new(name, d)
    o.location = loc
    scene.collection.objects.link(o)
    v = Vector((0, 0, 1.0)) - o.location
    o.rotation_euler = v.to_track_quat("-Z", "Y").to_euler()
    return o


area("Key", (-3.0, -4.2, 4.2), 240, 3.0, (1.0, 0.96, 0.90))
area("Fill", (4.2, -3.6, 2.0), 60, 4.0, (0.72, 0.82, 1.0))
area("Rim", (1.6, 3.4, 3.4), 240, 2.2, (1.0, 0.88, 0.76))

# sun keeps the whole floor evenly lit so the treadmill tiles read at distance
sd = bpy.data.lights.new("Sun", "SUN")
sd.energy = 1.6
sd.angle = math.radians(4.0)
sd.color = (0.92, 0.95, 1.0)
so = bpy.data.objects.new("Sun", sd)
so.location = (-2.0, -3.0, 6.0)
so.rotation_euler = Vector((0.5, 0.35, -1.0)).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(so)

world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
bgn = next(n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeBackground")
bgn.inputs[0].default_value = (0.10, 0.112, 0.135, 1)
bgn.inputs[1].default_value = 0.9
wnt = world.node_tree
wtc = wnt.nodes.new("ShaderNodeTexCoord")
wsep = wnt.nodes.new("ShaderNodeSeparateXYZ")
wra = wnt.nodes.new("ShaderNodeValToRGB")
wra.color_ramp.elements[0].position = 0.38
wra.color_ramp.elements[0].color = (0.150, 0.163, 0.190, 1)
wra.color_ramp.elements[1].position = 1.0
wra.color_ramp.elements[1].color = (0.038, 0.044, 0.058, 1)
wnt.links.new(wtc.outputs["Window"], wsep.inputs["Vector"])
wnt.links.new(wsep.outputs["Y"], wra.inputs["Fac"])
wnt.links.new(wra.outputs["Color"], bgn.inputs[0])

camd = bpy.data.cameras.new("Cam")
camd.lens = 60
cam = bpy.data.objects.new("Cam", camd)
scene.collection.objects.link(cam)
scene.camera = cam
cam.location = (0.0, -6.4, 1.12)
tgt = bpy.data.objects.new("CamTarget", None)
tgt.location = (0, 0, 0.90)
scene.collection.objects.link(tgt)
c = cam.constraints.new("TRACK_TO")
c.target = tgt
c.track_axis = "TRACK_NEGATIVE_Z"
c.up_axis = "UP_Y"

# ---------------- 6. render settings ----------------
scene.render.engine = "BLENDER_EEVEE"
for attr in ("taa_render_samples", "taa_samples"):
    if hasattr(scene.eevee, attr):
        setattr(scene.eevee, attr, 48)
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.fps = 30
scene.frame_start = 1
scene.frame_end = FRAMES
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.view_settings.exposure = 0.1
try:
    scene.eevee.use_motion_blur = True
    scene.eevee.motion_blur_shutter = 0.4
except AttributeError:
    pass
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(OUT / "frames" / "f")

bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "paper_walk.blend"))
print("SAVED blend")

if os.environ.get("WALK_ANIM") == "1":
    (OUT / "frames").mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(animation=True)
    print("ANIM DONE")
    raise SystemExit(0)

for f in (1, 11, 21, 31, 42):
    scene.frame_set(f)
    bpy.context.view_layer.update()
    scene.render.filepath = str(OUT / f"still_{f:03d}.png")
    bpy.ops.render.render(write_still=True)
    print("STILL", f)
print("DONE")
