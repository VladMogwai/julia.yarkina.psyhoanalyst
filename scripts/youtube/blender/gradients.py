# What the gradient-capsule styles share (after the Bad Normals tutorial "How to make this style in Blender"):
# the scene set-up, rounded capsules, the bending gradient emission, the glow plane and rendering with film grain.
import math
import os
import subprocess
import sys

import bmesh
import bpy
from bpy_extras import anim_utils


def args():
    """out [width height [grain [anim|loop [samples [seconds]]]]] after "--" on the Blender command line.
    anim: 5 seconds; loop: an endless loop (default 12 seconds) whose last frame leads into the first without a jump."""
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    loop = len(a) > 4 and a[4] == "loop"
    anim = len(a) > 4 and a[4] in ("anim", "loop")
    return {
        "loop": loop,
        "seconds": float(a[6]) if len(a) > 6 else (12 if loop else 5),
        "out": a[0] if a else "/tmp/gradients.png",
        "size": (int(a[1]), int(a[2])) if len(a) > 2 else (1280, 720),
        "grain": float(a[3]) if len(a) > 3 else 14,
        "anim": anim,
        "samples": int(a[5]) if len(a) > 5 else (64 if anim else 256),
    }


def rgb(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb) + (1,)


def setup(size, samples, background=(0.002, 0.002, 0.003), animation=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.transmission_bounces, scene.cycles.max_bounces = (8, 12) if animation else (16, 24)
    # Stop sampling where the picture is already clean. No persistent data: with it, Cycles on Metal rendered one capsule
    # black for hundreds of frames (frames 102-335 of a 12 s loop) though the scene was fine.
    if animation:
        scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = True, 0.02
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except Exception as e:  # no GPU: the CPU renders the same, slower
        print("GPU not used:", e)
    for view in ("Khronos PBR Neutral", "AgX"):  # the tutorial's colour management keeps the colours rich
        try:
            scene.view_settings.view_transform = view
            break
        except TypeError:
            pass
    world = bpy.data.worlds.new("Background")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (*background, 1)
    scene.world = world
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"  # steady movement
    return scene


def capsule(name, length, width, depth, round_=0.49, loops=0):
    """A pill along local Y, centred at the origin, rounded all round (a flat plate when depth is small).
    loops adds cuts across its length, so that it can be bent smoothly."""
    bm = bmesh.new()
    r, half, steps, pts = width / 2, length / 2 - width / 2, 24, []
    for i in range(steps + 1):
        a = math.pi * i / steps
        pts.append((r * math.cos(a), half + r * math.sin(a)))
    for i in range(steps + 1):
        a = math.pi + math.pi * i / steps
        pts.append((r * math.cos(a), -half + r * math.sin(a)))
    face = bm.faces.new([bm.verts.new((x, y, -depth / 2)) for x, y in pts])
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, verts=[v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, 0, depth))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for i in range(1, loops + 1):
        y = -length / 2 + length * i / (loops + 1)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, y, 0), plane_no=(0, 1, 0))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if round_ > 0:
        bevel = obj.modifiers.new("Round", "BEVEL")
        bevel.width, bevel.segments = depth * round_, 12
    for p in mesh.polygons:
        p.use_smooth = True
    bpy.context.scene.collection.objects.link(obj)
    return obj


def gradient(name, colours, bend, edge_glow=12.0, glow=4.0, along="Y", shade=0.0, rim=0.0, occlusion=0.0):
    """Emission: a ramp along the capsule (Generated Y, or X with along="X"), bent at the rounded edges, with shade
    darkening the edges for the camera so the shape looks round, rim brightening them instead, and occlusion darkening
    the parts close to other objects (where one lies over another); full brightness for the camera and
    through glass, edges brighter through glass; for everything else (the glow on the plane) dark colours give little light."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new

    def math_node(op, a, b=None):
        n = N("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L(v, n.inputs[i])
        return n.outputs[0]

    coord, sep_y = N("ShaderNodeTexCoord"), N("ShaderNodeSeparateXYZ")
    L(coord.outputs["Generated"], sep_y.inputs[0])
    geo, sep_n = N("ShaderNodeNewGeometry"), N("ShaderNodeSeparateXYZ")
    L(geo.outputs["Normal"], sep_n.inputs[0])
    up = math_node("MAXIMUM", sep_n.outputs["Z"], 0.0)  # 0 at the edges, 1 in the middle
    bent = N("ShaderNodeMath")
    bent.operation = "MULTIPLY_ADD"
    L(up, bent.inputs[0])
    bent.inputs[1].default_value = bend
    L(sep_y.outputs[along], bent.inputs[2])
    fit = N("ShaderNodeMapRange")  # back into 0–1, so neither end colour takes over
    L(bent.outputs[0], fit.inputs["Value"])
    fit.inputs["From Min"].default_value, fit.inputs["From Max"].default_value = min(0.0, bend), 1 + max(0.0, bend)
    fit.clamp = True
    ramp = N("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "B_SPLINE"
    els = ramp.color_ramp.elements
    els[0].color, els[1].color = rgb(colours[0]), rgb(colours[-1])
    for i, c in enumerate(colours[1:-1], 1):
        els.new(i / (len(colours) - 1)).color = rgb(c)
    L(fit.outputs["Result"], ramp.inputs[0])

    path = N("ShaderNodeLightPath")
    seen = math_node("MINIMUM", math_node("ADD", path.outputs["Is Camera Ray"], path.outputs["Is Transmission Ray"]), 1.0)
    edge = math_node("MULTIPLY", math_node("POWER", math_node("SUBTRACT", 1.0, up), 2.0), edge_glow)
    seen_strength = math_node("ADD", 1.0, math_node("MULTIPLY", edge, path.outputs["Is Transmission Ray"]))
    if shade:
        roundness = math_node("ADD", 1.0 - shade, math_node("MULTIPLY", math_node("POWER", up, 0.6), shade))
        seen_strength = math_node("MULTIPLY", seen_strength, roundness)
    if rim:
        seen_strength = math_node("MULTIPLY", seen_strength, math_node("ADD", 1.0, math_node("MULTIPLY", math_node("POWER", math_node("SUBTRACT", 1.0, up), 2.0), rim)))
    if occlusion:
        ao = N("ShaderNodeAmbientOcclusion")
        ao.inputs["Distance"].default_value = 1.2
        seen_strength = math_node("MULTIPLY", seen_strength, math_node("ADD", 1.0 - occlusion, math_node("MULTIPLY", ao.outputs["AO"], occlusion)))
    bw = N("ShaderNodeRGBToBW")
    L(ramp.outputs["Color"], bw.inputs[0])
    other_strength = math_node("MULTIPLY", math_node("POWER", bw.outputs[0], 1.5), glow)
    strength = N("ShaderNodeMix")  # other rays → seen rays
    strength.data_type = "FLOAT"
    L(seen, strength.inputs["Factor"])
    L(other_strength, strength.inputs["A"])
    L(seen_strength, strength.inputs["B"])
    emit, out = N("ShaderNodeEmission"), N("ShaderNodeOutputMaterial")
    L(ramp.outputs["Color"], emit.inputs["Color"])
    L(strength.outputs["Result"], emit.inputs["Strength"])
    L(emit.outputs[0], out.inputs[0])
    return m


def bloom(scene, strength=0.8, size=0.9, threshold=0.6):
    """A soft halo around the bright parts, done in the compositor after rendering."""
    comp = bpy.data.node_groups.new("Bloom", "CompositorNodeTree")
    comp.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers, glare, out = comp.nodes.new("CompositorNodeRLayers"), comp.nodes.new("CompositorNodeGlare"), comp.nodes.new("NodeGroupOutput")
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Threshold"].default_value, glare.inputs["Strength"].default_value, glare.inputs["Size"].default_value = threshold, strength, size
    comp.links.new(layers.outputs["Image"], glare.inputs["Image"])
    comp.links.new(glare.outputs[0], out.inputs[0])
    scene.compositing_node_group = comp
    scene.render.use_compositing = True


def glow_plane(parent, z=0.0, colour=(0.8, 0.8, 0.8)):
    """A big plane lit by the capsules: it fills the space between them with their glow."""
    plane = capsule("Glow plane", 80, 80, 0.002, 0.0)
    plane.location.z = z
    m = bpy.data.materials.new("Glow catcher")
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*colour, 1), 1.0
    plane.data.materials.append(m)
    plane.parent = parent
    return plane


def camera(scene, scale, push_to=None, seconds=5, fps=30):
    """A camera looking straight down; with push_to it slowly zooms in over the animation."""
    scene.frame_start, scene.frame_end, scene.render.fps = 1, round(seconds * fps), fps
    data = bpy.data.cameras.new("Camera")
    data.type, data.ortho_scale = "ORTHO", scale
    cam = bpy.data.objects.new("Camera", data)
    cam.location = (0, 0, 20)
    scene.collection.objects.link(cam)
    scene.camera = cam
    if push_to:
        data.keyframe_insert("ortho_scale", frame=scene.frame_start)
        data.ortho_scale = push_to
        data.keyframe_insert("ortho_scale", frame=scene.frame_end)
        data.ortho_scale = scale
    return cam


def move(scene, obj, delta, index=1, loop=False):
    """Moves obj along one axis (Y by default) by delta over the whole animation. In a loop the move ends one frame after
    the last, so that the last frame leads into the first."""
    obj.keyframe_insert("location", index=index, frame=scene.frame_start)
    obj.location[index] += delta
    obj.keyframe_insert("location", index=index, frame=scene.frame_end + (1 if loop else 0))
    obj.location[index] -= delta
    # Steady speed; the preference for new keys is ignored in background mode, which eased every move in and out.
    data = obj.animation_data
    for curve in anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def finish(scene, a):
    """Renders the still or the animation, then lays film grain over it with ffmpeg (the denoiser would wipe out grain
    made inside the materials); in an animation the grain changes every frame. Saves the .blend next to it."""
    base = a["out"].rsplit(".", 1)[0]
    bpy.ops.wm.save_as_mainfile(filepath=base + ".blend")
    if a["anim"]:
        frames = base + "-frames"
        os.makedirs(frames, exist_ok=True)
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = os.path.join(frames, "f_")
        scene.render.use_overwrite = False  # a stopped render goes on from where it was, keeping the frames it made
        bpy.ops.render.render(animation=True)
        grain = f"noise=alls={a['grain']:g}:allf=t+u," if a["grain"] > 0 else ""
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(scene.render.fps), "-i", os.path.join(frames, "f_%04d.png"),
                        "-vf", f"{grain}format=yuv420p", "-c:v", "libx264", "-crf", "16", a["out"]], check=True)
    else:
        clean = base + "-clean.png"
        scene.render.filepath = clean
        bpy.ops.render.render(write_still=True)
        if a["grain"] > 0:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", clean, "-vf", f"noise=alls={a['grain']:g}:allf=u", a["out"]], check=True)
            os.remove(clean)
        else:
            os.replace(clean, a["out"])
    print("rendered", a["out"])
