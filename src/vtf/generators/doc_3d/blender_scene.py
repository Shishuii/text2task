"""Runs INSIDE Blender 4.2:  blender -b --factory-startup -P blender_scene.py -- job.json

Our own script (no Sim2Real code). job.json carries the page mesh already deformed by
geometry.py (vertices in metres, UVs), the camera world matrix, lights, desk, props and render
settings, so Blender sees exactly the geometry the gates and the visibility precheck use.
Writes one Cycles photo (PNG). Post-processing (blur, noise, JPEG) happens in Python.
"""
import json
import os
import sys

import bpy
from mathutils import Matrix, Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
dev = os.getenv("VTF_CYCLES_DEVICE", "CPU").upper()
scene.cycles.device = "CPU"
if dev in ("OPTIX", "CUDA"):
    try:  # fall back to CPU if the GPU backend is unavailable
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = dev
        prefs.get_devices()
        if any(d.type == dev for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == dev
            scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"
scene.cycles.samples = job["samples"]
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.seed = job["seed"]
scene.render.threads_mode = "FIXED"
scene.render.threads = job["threads"]
scene.render.resolution_x, scene.render.resolution_y = job["res"]
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.exposure = job["exposure"]


def principled(name, color, roughness=0.5, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Coat Weight"].default_value = coat
    return m, b


# --- page: mesh from geometry.py, image texture through the exact UVs
me = bpy.data.meshes.new("page")
me.from_pydata([tuple(v) for v in job["verts"]], [], [tuple(f) for f in job["faces"]])
uvl = me.uv_layers.new(name="UV")
for loop in me.loops:
    uvl.data[loop.index].uv = job["uvs"][loop.vertex_index]
page = bpy.data.objects.new("page", me)
bpy.context.collection.objects.link(page)
m_page, b = principled("paper", tuple(job["paper_tint"]), job["roughness"], job["clearcoat"])
tex = m_page.node_tree.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(job["texture"])
tex.interpolation = "Cubic"
mix = m_page.node_tree.nodes.new("ShaderNodeMix")
mix.data_type = "RGBA"
mix.blend_type = "MULTIPLY"
mix.inputs["Factor"].default_value = 1.0
m_page.node_tree.links.new(tex.outputs["Color"], mix.inputs["A"])
mix.inputs["B"].default_value = (*job["paper_tint"], 1.0)
m_page.node_tree.links.new(mix.outputs["Result"], b.inputs["Base Color"])
me.materials.append(m_page)

# --- desk with a procedural grain
bpy.ops.mesh.primitive_plane_add(size=6.0, location=(0, 0, job["desk_z"]))
desk = bpy.context.active_object
md = bpy.data.materials.new("desk")
md.use_nodes = True
nt = md.node_tree
bd = nt.nodes["Principled BSDF"]
wave = nt.nodes.new("ShaderNodeTexWave")
wave.inputs["Scale"].default_value = job["desk_grain_scale"]
wave.inputs["Distortion"].default_value = 4.0
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (*job["desk_a"], 1)
ramp.color_ramp.elements[1].color = (*job["desk_b"], 1)
nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bd.inputs["Base Color"])
bd.inputs["Roughness"].default_value = 0.6
desk.data.materials.append(md)

# --- props: boxes (phone, book, sticky pad)
for i, p in enumerate(job["props"]):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(p["center"][0], p["center"][1],
                                                         p["z0"] + p["height"] / 2))
    o = bpy.context.active_object
    o.scale = (2 * p["half"][0], 2 * p["half"][1], p["height"])
    o.rotation_euler = (0, 0, p["rot"])
    mp, _ = principled(f"prop{i}", tuple(p["color"]), 0.4)
    o.data.materials.append(mp)

# --- lights and world
world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.8, 0.8, 0.8, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = job["world_strength"]
for i, lt in enumerate(job["lights"]):
    ld = bpy.data.lights.new(f"light{i}", type="AREA")
    ld.energy = lt["power"]
    ld.size = lt["size"]
    ld.color = lt["color"]
    lo = bpy.data.objects.new(f"light{i}", ld)
    bpy.context.collection.objects.link(lo)
    lo.location = lt["pos"]
    lo.rotation_euler = (Vector((0, 0, 0)) - Vector(lt["pos"])).to_track_quat("-Z", "Y").to_euler()

# --- camera: world matrix from geometry.cam_axes (columns x, y, z) and the camera position
cd = bpy.data.cameras.new("cam")
cd.lens = job["lens_mm"]
cd.sensor_width = 36.0
cd.sensor_fit = "AUTO"
cam = bpy.data.objects.new("cam", cd)
bpy.context.collection.objects.link(cam)
Rm = job["cam_axes"]  # rows are the camera axes
cam.matrix_world = Matrix((
    (Rm[0][0], Rm[1][0], Rm[2][0], job["cam_pos"][0]),
    (Rm[0][1], Rm[1][1], Rm[2][1], job["cam_pos"][1]),
    (Rm[0][2], Rm[1][2], Rm[2][2], job["cam_pos"][2]),
    (0, 0, 0, 1)))
scene.camera = cam
scene.render.filepath = job["out_path"]
bpy.ops.render.render(write_still=True)
