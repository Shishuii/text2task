"""Runs INSIDE Blender:  blender -b --factory-startup -P blender_scene.py -- job.json

job.json holds the 3D scene spec plus paths. Builds a gauge on a wall, renders it with Cycles, and
writes the projection of the dial and needle planes so the needle can be re-measured in the photo.
Units are metres. The dial lies in the XY plane, +Y is 12 o'clock, +Z faces the viewer.
"""
import json
import math
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector

job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
sc = job["scene"]
S = job["texture_px"]          # dial texture size in pixels
L = job["texture_m"]           # the texture spans L x L metres on the dial plane
R = 0.45 * L                   # dial radius (matches GaugeGenerator.draw: R = 0.45 * size)
Z_NEEDLE = sc["needle_z"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = sc["samples"]
scene.cycles.use_denoising = True
scene.cycles.seed = job["seed"]
scene.render.threads_mode = "FIXED"
scene.render.threads = job.get("threads", 8)
scene.render.resolution_x = scene.render.resolution_y = sc["res"]
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Punchy"  # more contrast than plain AgX; photo-like
except TypeError:
    pass
scene.view_settings.exposure = sc["exposure"]


def principled(name, color, metallic=0.0, roughness=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    return m, b


def disk(name, radius, z, verts=256):
    bpy.ops.mesh.primitive_circle_add(vertices=verts, radius=radius, fill_type="NGON",
                                      location=(0, 0, z))
    o = bpy.context.active_object
    o.name = name
    return o


# --- dial face: the 2D drawing as a texture, UV mapped so texture pixel p sits at its true spot
dial = disk("dial", R + 12.0 / S * L, 0.0)  # just past the drawn dark ring (R + 10 px); bezel hides the edge
uv = dial.data.uv_layers.new(name="UV")
for loop in dial.data.loops:
    x, y, _ = dial.data.vertices[loop.vertex_index].co
    uv.data[loop.index].uv = (x / L + 0.5, y / L + 0.5)
m_dial, b = principled("dial", (1, 1, 1), roughness=0.45)
tex = m_dial.node_tree.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(job["dial_texture"])
tex.interpolation = "Cubic"
m_dial.node_tree.links.new(tex.outputs["Color"], b.inputs["Base Color"])
dial.data.materials.append(m_dial)

# --- needle on a pivot. Texture pixel index p has continuous coordinate p + 0.5, so the drawing's
# centre (index S/2) sits half a texel off the plane origin; put the pivot exactly there.
px = 0.5 * L / S
pivot = bpy.data.objects.new("pivot", None)
bpy.context.collection.objects.link(pivot)
pivot.location = (px, -px, 0.0)
pivot.rotation_euler = Euler((0, 0, -math.radians(sc["needle_deg"])))  # clockwise from 12 o'clock
y0, y1 = -0.10 * R, 0.85 * R
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, (y0 + y1) / 2, Z_NEEDLE))
needle = bpy.context.active_object
needle.scale = (sc["needle_w"], y1 - y0, 0.0006)
needle.parent = pivot
needle.pass_index = 1                  # object-index pass: geometry mask for the needle gate
m_needle, _ = principled("needle", tuple(sc["needle_color"]), roughness=0.7)
needle.data.materials.append(m_needle)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.06 * R, depth=0.004,
                                    location=(px, -px, Z_NEEDLE + 0.0005))
hub = bpy.context.active_object
m_hub, _ = principled("hub", (0.02, 0.02, 0.02), metallic=0.6, roughness=0.3)
hub.data.materials.append(m_hub)

# --- housing: case behind the dial, bezel ring on top
case_r = R * 1.16
bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=case_r, depth=0.03,
                                    location=(0, 0, -0.0152))
case = bpy.context.active_object
m_case, _ = principled("case", tuple(sc["case_color"]), metallic=sc["case_metallic"],
                       roughness=sc["case_roughness"])
case.data.materials.append(m_case)
bpy.ops.mesh.primitive_torus_add(major_radius=R * 1.10, minor_radius=R * 0.07,
                                 major_segments=128, minor_segments=24, location=(0, 0, 0.004))
bezel = bpy.context.active_object
bezel.data.materials.append(m_case)

# --- glass: reflection without refraction (Fresnel-mixed transparent + glossy), so the cover
# adds realistic highlights but cannot shift where the needle appears
if sc["glass"]:
    glass = disk("glass", R * 1.10, 0.0075)
    mg = bpy.data.materials.new("glass")
    mg.use_nodes = True
    nt = mg.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    fres = nt.nodes.new("ShaderNodeFresnel")
    fres.inputs["IOR"].default_value = 1.5
    scale = nt.nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY"
    scale.inputs[1].default_value = sc["glass_reflect"]
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = sc["glass_roughness"]
    nt.links.new(fres.outputs["Fac"], scale.inputs[0])
    nt.links.new(scale.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
    nt.links.new(gl.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    mg.blend_method = "BLEND"
    glass.data.materials.append(mg)

# --- wall with procedural paint texture, and a pipe stem
bpy.ops.mesh.primitive_plane_add(size=4.0, location=(0, 0, -0.031))
wall = bpy.context.active_object
mw = bpy.data.materials.new("wall")
mw.use_nodes = True
nt = mw.node_tree
bw = nt.nodes["Principled BSDF"]
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = sc["wall_noise_scale"]
noise.inputs["Detail"].default_value = 8.0
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (*sc["wall_color_a"], 1)
ramp.color_ramp.elements[1].color = (*sc["wall_color_b"], 1)
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bw.inputs["Base Color"])
bw.inputs["Roughness"].default_value = 0.8
wall.data.materials.append(mw)
m_pipe, _ = principled("pipe", tuple(sc["pipe_color"]), metallic=0.8, roughness=0.35)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.18 * R, depth=1.0,
                                    location=(0, -case_r - 0.5, -0.012))
stem = bpy.context.active_object
stem.rotation_euler = (math.pi / 2, 0, 0)
stem.data.materials.append(m_pipe)

# --- lights and world
world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (*sc["world_color"], 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = sc["world_strength"]
for i, lt in enumerate(sc["lights"]):
    ld = bpy.data.lights.new(f"light{i}", type="AREA")
    ld.energy = lt["power"]
    ld.size = lt["size"]
    ld.color = lt["color"]
    lo = bpy.data.objects.new(f"light{i}", ld)
    bpy.context.collection.objects.link(lo)
    lo.location = lt["pos"]
    lo.rotation_euler = (Vector((0, 0, 0)) - Vector(lt["pos"])).to_track_quat("-Z", "Y").to_euler()

# --- camera
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = sc["lens_mm"]
cam = bpy.data.objects.new("cam", cam_d)
bpy.context.collection.objects.link(cam)
az, el = math.radians(sc["cam_az"]), math.radians(sc["cam_el"])
d = sc["cam_dist"]
cam.location = (d * math.sin(az) * math.cos(el), d * math.sin(el), d * math.cos(az) * math.cos(el))
target = Vector(sc["cam_target"])
# Look at the target with +Y (12 o'clock) as up. to_track_quat assumes world up = +Z, which is
# degenerate for a camera looking down -Z, so build the rotation from explicit axes instead.
fwd = (target - cam.location).normalized()
z_axis = -fwd
x_axis = Vector((0, 1, 0)).cross(z_axis).normalized()
y_axis = z_axis.cross(x_axis)
rot = Matrix((x_axis, y_axis, z_axis)).transposed()  # columns are the camera axes
rot = rot @ Matrix.Rotation(math.radians(sc["cam_roll"]), 3, "Z")
cam.rotation_euler = rot.to_euler()
if sc["dof_fstop"]:
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = (target - cam.location).length
    cam_d.dof.aperture_fstop = sc["dof_fstop"]
scene.camera = cam
bpy.context.view_layer.update()

# --- projection export: texture index px (dial frame) -> image index px, at two plane heights
res = sc["res"]


def project(points_px, z):
    out = []
    for p, q in points_px:
        x = ((p + 0.5) / S - 0.5) * L
        y = (0.5 - (q + 0.5) / S) * L
        v = world_to_camera_view(scene, cam, Vector((x, y, z)))
        out.append([v.x * res - 0.5, (1 - v.y) * res - 0.5, v.z])
    return out


grid = [[S * a, S * b] for a in (0.1, 0.3, 0.5, 0.7, 0.9) for b in (0.1, 0.3, 0.5, 0.7, 0.9)]
rim = [[S / 2 + 1.16 * 0.45 * S * math.sin(t), S / 2 - 1.16 * 0.45 * S * math.cos(t)]
       for t in [k * math.pi / 18 for k in range(36)]]
json.dump({"grid_px": grid, "needle_plane": project(grid, Z_NEEDLE),
           "dial_plane": project(grid, 0.0), "rim_image": project(rim, 0.0)},
          open(job["aux_path"], "w"))

# --- needle mask from the object-index pass, written next to the beauty render by the compositor.
# The glass is mostly transparent, so it falls under the film's alpha threshold and the pass
# records the needle beneath it.
scene.view_layers[0].use_pass_object_index = True
scene.frame_current = 1
scene.use_nodes = True
ct = scene.node_tree
ct.nodes.clear()
rl = ct.nodes.new("CompositorNodeRLayers")
comp = ct.nodes.new("CompositorNodeComposite")
ct.links.new(rl.outputs["Image"], comp.inputs["Image"])
idm = ct.nodes.new("CompositorNodeIDMask")
idm.index = 1
idm.use_antialiasing = True
ct.links.new(rl.outputs["IndexOB"], idm.inputs["ID value"])
fo = ct.nodes.new("CompositorNodeOutputFile")
fo.base_path = job["mask_dir"]
fo.file_slots[0].path = "needle_mask_"
fo.format.file_format = "PNG"
fo.format.color_mode = "BW"
ct.links.new(idm.outputs["Alpha"], fo.inputs[0])

scene.render.filepath = job["out_path"]
bpy.ops.render.render(write_still=True)
