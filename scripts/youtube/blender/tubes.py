# Bent, overlapping gradient tubes on a bright glow, after a picture the user liked (a variation of the Bad Normals
# capsule style, without glass): rainbow runs with white ends, colours bending at the rounded edges, film grain.
#
#   /Applications/Blender.app/Contents/MacOS/Blender -b -P scripts/youtube/blender/tubes.py -- out.png [1280 720 [grain]]
#   ... -- out.mp4 1920 1080 14 anim [samples]   5 seconds at 30 fps: rows drift, the tubes slowly bend, the grain changes
import math
import os
import random
import sys

import bpy
from mathutils import Matrix

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from gradients import args, bloom, camera, capsule, finish, glow_plane, gradient, move, setup  # noqa: E402

A = args()
random.seed(5)

# Dark to light, ending in near white; Generated X runs along the tube.
RUNS = [
    ["#1E0063", "#2F5BEA", "#4FD3C4", "#B9F5A0"],
    ["#5A0010", "#C2185B", "#FF5E8A", "#F4ECEA"],
    ["#240070", "#8E1BC2", "#E8336D", "#F4ECEA"],
    ["#1E0063", "#2F5BEA", "#39D98A", "#E7F23A"],
    ["#3B0A4A", "#E07A2E", "#F5B97A", "#F6EDE6"],
    ["#0B1F8F", "#2F7BEA", "#9AD7FF", "#F2EEF0"],
    ["#5A1A00", "#E07A2E", "#F7C9A0", "#FBF4EE"],
    ["#2A0F8F", "#E8336D", "#F6C7A8", "#FFF8F2"],
]

scene = setup(A["size"], A["samples"])
group = bpy.data.objects.new("Tubes", None)
scene.collection.objects.link(group)
camera(scene, 11.0, push_to=10.4 if A["anim"] else None)
bloom(scene, strength=0.7, size=0.9, threshold=0.7)

RADIUS, ROW = 0.5, 1.02
REACH = 9 if A["anim"] else 7  # rows run past the frame so that drifting never shows their ends
for r in range(-8, 9):
    row = bpy.data.objects.new(f"Row {r}", None)
    scene.collection.objects.link(row)
    row.parent = group
    x, k = -REACH + random.uniform(-2, 0), 0
    while x < REACH:
        length = random.uniform(3.0, 6.0)
        run = random.choice(RUNS)
        run = [run[0], *run, run[-1]]  # longer deep and white ends
        colours = run if random.random() < 0.5 else list(reversed(run))
        tube = capsule(f"Tube {r} {k}", length, 2 * RADIUS, 2 * RADIUS, 0.49, loops=28)
        tube.data.transform(Matrix.Rotation(math.radians(-90), 4, "Z"))  # length along X, so it can bend in the picture
        bend = tube.modifiers.new("Bend", "SIMPLE_DEFORM")
        bend.deform_method, bend.deform_axis = "BEND", "Z"
        bend.angle = random.choice((-1, 1)) * random.uniform(0.15, 0.55)
        if A["anim"]:  # the bend breathes a little
            bend.keyframe_insert("angle", frame=scene.frame_start)
            bend.angle *= random.uniform(0.6, 1.4)
            bend.keyframe_insert("angle", frame=scene.frame_end)
        tube.location = (x + length / 2, r * ROW + random.uniform(-0.15, 0.15), random.uniform(0, 1.2))  # height sets the overlap
        tube.rotation_euler.z = math.radians(random.uniform(-12, 12))
        tube.data.materials.append(gradient(f"Gradient {r} {k}", colours, random.uniform(-0.4, 0.4), glow=9.0, along="X", rim=0.5, occlusion=0.6))
        tube.parent = row
        x, k = x + length * random.uniform(0.75, 1.0), k + 1  # often overlapping the previous one
    drift = (1 if r % 2 else -1) * random.uniform(0.8, 1.6)  # neighbouring rows drift opposite ways
    if A["anim"]:
        move(scene, row, drift, index=0)

glow_plane(group, z=-0.4, colour=(1.0, 0.97, 0.9))
group.rotation_euler = (0, 0, math.radians(18))

finish(scene, A)
