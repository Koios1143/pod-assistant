"""Turn the Sketchfab Pod glb into a rig: Pod (static) -> Body -> a shoulder and an elbow pivot per side.

The glb stores the left and right arm in the same mesh, so every mesh that crosses the
mirror plane (y = 0) is cut in two first; each piece is then assigned to a group by
where it sits. Coordinates below are the imported model's world units (about 740 tall).

The source faces -X (the grippers point that way), so its right arm is on +Y. Body and the
pivots keep that frame; the static Pod root turns it to face -Y, Blender's front.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

# Shoulder axle: the empties the original author placed for the arms sit on it.
SHOULDER = Vector((-36.2, 120.0, 96.7))
# Elbow: the centre of the magenta joint ring behind the body.
ELBOW = Vector((240.0, 200.0, 45.0))
# The small bent arms below the body hang low but are parented to the shoulder axle in the source.
SHOULDER_HUNG = ("Circle.013", "Circle.014", "Circle.015", "Circle.016")
# The whole Pod is scaled to this height so animation offsets read in body heights.
TARGET_HEIGHT = 1.0


def _world_bounds(ob):
    # From the vertices, not ob.bound_box: that cache goes stale after mesh.transform().
    pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    lo = Vector([min(p[k] for p in pts) for k in range(3)])
    hi = Vector([max(p[k] for p in pts) for k in range(3)])
    return lo, hi


def _bake_world(ob):
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.data.transform(mw)
    # A mirroring transform (Cylinder.009's empty has negative scale) turns the faces inside out.
    if mw.determinant() < 0:
        ob.data.flip_normals()
    ob.matrix_world = Matrix.Identity(4)


def _cut_at_mirror(ob):
    """Split a mesh crossing y=0 into a +y and a -y object."""
    lo, hi = _world_bounds(ob)
    if lo.y > -1.0 or hi.y < 1.0:
        return [ob]
    other = ob.copy()
    other.data = ob.data.copy()
    other.name = ob.name + "_R"
    bpy.context.scene.collection.objects.link(other)
    for keep_positive, piece in ((True, ob), (False, other)):
        bm = bmesh.new()
        bm.from_mesh(piece.data)
        doomed = [f for f in bm.faces if (f.calc_center_median().y >= 0) != keep_positive]
        bmesh.ops.delete(bm, geom=doomed, context="FACES")
        bm.to_mesh(piece.data)
        bm.free()
    return [p for p in (ob, other) if len(p.data.polygons)]


def _group_of(ob):
    """'Body', or the name of the arm pivot the piece hangs from."""
    lo, hi = _world_bounds(ob)
    c = (lo + hi) / 2
    if c.z > 140 or abs(c.y) < 60:
        return "Body"
    side = "R" if c.y > 0 else "L"
    on_shoulder = c.z >= 60 or ob.name.startswith(SHOULDER_HUNG)
    return ("Shoulder" if on_shoulder else "Elbow") + side


def _empty(name, parent, location):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "ARROWS"
    e.empty_display_size = 0.08
    bpy.context.scene.collection.objects.link(e)
    e.parent = parent
    e.location = location
    e.rotation_mode = "XYZ"
    return e


def build(glb_path):
    """Import the glb into an empty scene and rig it. Returns (pivots by name, mesh pieces)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    bpy.context.view_layer.update()

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for ob in meshes:
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        _bake_world(ob)
    for ob in [o for o in bpy.data.objects if o.type == "EMPTY"]:
        bpy.data.objects.remove(ob)

    pieces = [p for ob in meshes for p in _cut_at_mirror(ob)]
    groups = {p.name: _group_of(p) for p in pieces}

    lo = Vector((1e9,) * 3)
    hi = Vector((-1e9,) * 3)
    for p in pieces:
        a, b = _world_bounds(p)
        lo = Vector(map(min, lo, a))
        hi = Vector(map(max, hi, b))
    centre = (lo + hi) / 2
    to_rig = Matrix.Scale(TARGET_HEIGHT / (hi.z - lo.z), 4) @ Matrix.Translation(-centre)
    for p in pieces:
        p.data.transform(to_rig)

    body = _empty("Body", None, (0, 0, 0))
    pivots = {"Body": body}
    for side, sign in (("L", -1.0), ("R", 1.0)):
        mirror = Vector((1.0, sign, 1.0))
        sh = to_rig @ SHOULDER * mirror
        el = to_rig @ ELBOW * mirror
        pivots[f"Shoulder{side}"] = _empty(f"Shoulder{side}", body, sh)
        pivots[f"Elbow{side}"] = _empty(f"Elbow{side}", pivots[f"Shoulder{side}"], el - sh)
    bpy.context.view_layer.update()

    for p in pieces:
        parent = pivots[groups[p.name]]
        p.parent = parent
        p.matrix_parent_inverse = parent.matrix_world.inverted()
        p.name = p.name.replace("_Material", "")

    root = _empty("Pod", None, (0, 0, 0))
    body.parent = root
    root.rotation_euler = (0, 0, math.radians(90))
    return pivots, pieces
