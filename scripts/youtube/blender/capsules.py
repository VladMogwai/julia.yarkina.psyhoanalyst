# Gradient capsules under glass plates, in the channel's colours, built the way the Bad Normals tutorial
# "How to make this style in Blender" does it (after the art of Damong):
#   - capsules in columns, with a gap between their tips at uneven heights;
#   - a bottom-to-top gradient whose colours bend near the rounded edges (the surface normal is added in);
#   - ends that face each other are alike (dark to dark, light to light);
#   - a plane cutting the capsules halfway catches their light, so the gaps glow (dark colours glow less);
#   - flat glass plates on top; through them the capsules keep full brightness and their edges glow.
# Film grain goes on the finished picture (ffmpeg), like in the original artwork.
#
#   /Applications/Blender.app/Contents/MacOS/Blender -b -P scripts/youtube/blender/capsules.py -- out.png [1280 720 [grain]]
#   ... -- out.mp4 1920 1080 14 anim [samples]   5 seconds at 30 fps: the columns slide, the glass drifts, the grain changes
#   ... -- out.mp4 1920 1080 14 loop [samples [seconds]]   an endless loop: each column repeats and moves by exactly two
#       repeats, its glass by one (use 24 seconds for the usual speed)
#
# Also saves the .blend next to the picture, to open and tweak by hand.
import math
import os
import random
import sys

import bpy

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from gradients import args, camera, capsule, finish, glow_plane, gradient, move, setup  # noqa: E402

A = args()
random.seed(11)

# Colour runs from dark to light. COLOURS=channel: only the YouTube covers' colours (make/cover.mjs); COLOURS=site: the
# website's (src/app/globals.css); otherwise the first, freer mix.
RUNS = {
    "channel": [
        ["#0B1230", "#16224A", "#2F5BEA", "#FFD2DF"],
        ["#16224A", "#E8336D", "#FF7A3D", "#FFD84A"],
        ["#16224A", "#2F5BEA", "#E8336D", "#FFD2DF"],
        ["#0E2A22", "#2E6B57", "#FFD2DF", "#F6F1EA"],
        ["#3A0716", "#E8336D", "#FFD2DF", "#F6F1EA"],
        ["#2A0F05", "#FF7A3D", "#FFD84A", "#F6F1EA"],
    ],
    "site": [
        ["#1E2620", "#2F4538", "#3F5A4A", "#ECE3D7"],
        ["#2B2622", "#6F655C", "#ECE3D7", "#F6F1EA"],
        ["#2B2622", "#D63A6E", "#F2B8C8", "#F6F1EA"],
        ["#2F4538", "#3F5A4A", "#D63A6E", "#F6F1EA"],
    ],
}.get(os.environ.get("COLOURS"), [
    ["#0B1230", "#16224A", "#2F5BEA", "#9AB8FF"],
    ["#3A0716", "#E8336D", "#FF7A3D", "#FFD84A"],
    ["#0C241C", "#2E6B57", "#2F5BEA", "#FFD2DF"],
    ["#16224A", "#7A3FD1", "#E8336D", "#FFD2DF"],
    ["#2A0F05", "#FF7A3D", "#FFB36B", "#FFF1C2"],
])

scene = setup(A["size"], A["samples"], animation=A["anim"])
group = bpy.data.objects.new("Capsules", None)
scene.collection.objects.link(group)
cam = camera(scene, 9.0, push_to=8.6 if A["anim"] and not A["loop"] else None, seconds=A["seconds"])

WIDTH, GAP, GAP_Y, DEPTH = 1.0, 0.14, 0.14, 0.6
PITCH = WIDTH + GAP
REACH = 10 if A["anim"] else 7  # columns run past the frame so that moving never shows their ends

# Clear, white, thin glass: thick or stacked plates show extra outlines inside them.
glass = bpy.data.materials.new("Glass")
glass.use_nodes = True
gb = next(n for n in glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
gb.inputs["Transmission Weight"].default_value = 1.0
gb.inputs["Roughness"].default_value = 0.0
gb.inputs["IOR"].default_value = 1.45
gb.inputs["Base Color"].default_value = (1, 1, 1, 1)
glass_columns = set(random.sample(range(-5, 6), 5))  # one plate per chosen column, so plates never overlap
# The glass is a layer of its own: each plate slides the same way as the column under it, at half its speed. In a loop
# a column moves by LAPS repeats while its plates, which also repeat every period, move by one.
LAPS = 2 if A["loop"] else 1


def piece(dark_below):
    """Length, colours (bottom to top) and bend of one capsule."""
    run = random.choice(RUNS)
    return random.uniform(2.6, 4.4), list(run) if dark_below else list(reversed(run)), random.uniform(-0.35, 0.35)


for col in range(-6, 7):
    column = bpy.data.objects.new(f"Column {col}", None)
    scene.collection.objects.link(column)
    column.parent = group
    dark_below = random.random() < 0.5  # tone of the bottom end; ends that face each other share a tone
    period = 0
    if A["loop"]:
        # In a loop a column is one repeat over and over: two capsules, so the tones still alternate across each seam,
        # and the column moves by exactly one repeat, so the last frame leads into the first.
        repeat = [piece(dark_below), piece(not dark_below)]
        materials = [gradient(f"Gradient {col} {i}", c, b) for i, (_, c, b) in enumerate(repeat)]
        period = sum(p[0] for p in repeat) + 2 * GAP_Y
    y, k = -REACH - LAPS * period + random.uniform(-1.5, 0), 0
    while y < REACH + LAPS * period:
        if A["loop"]:
            length, material = repeat[k % 2][0], materials[k % 2]
        else:
            length, colours, bend = piece(dark_below)
            material = gradient(f"Gradient {col} {k}", colours, bend)
        pill = capsule(f"Capsule {col} {k}", length, WIDTH, DEPTH)
        pill.location = (col * PITCH, y + length / 2, 0)
        pill.data.materials.append(material)
        pill.parent = column
        dark_below = not dark_below  # this capsule's top tone is the next one's bottom tone
        y, k = y + length + GAP_Y, k + 1
    direction = 1 if col % 2 else -1  # neighbours go opposite ways
    shift = LAPS * period if A["loop"] else random.uniform(1.6, 2.6)
    if col in glass_columns:  # a plate half over the next column
        plates = bpy.data.objects.new(f"Glass {col}", None)
        scene.collection.objects.link(plates)
        plates.parent = group
        plate_len, plate_y = random.uniform(2.6, 3.6), random.uniform(-3, 3)
        for m in range(-3, 4) if A["loop"] else (0,):
            plate = capsule(f"Glass plate {col} {m}", plate_len, WIDTH, 0.06, 0.45)
            plate.location = (col * PITCH + PITCH / 2, plate_y + m * period, DEPTH / 2 + 0.3)
            plate.data.materials.append(glass)
            plate.parent = plates
        if A["anim"]:
            move(scene, plates, direction * shift / 2, loop=A["loop"])
    if A["anim"]:
        move(scene, column, direction * shift, loop=A["loop"])

glow_plane(group)
group.rotation_euler = (0, 0, math.radians(-18))

finish(scene, A)
