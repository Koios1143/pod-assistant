"""Build the animated Pod: rig the source glb, bake every clip, save a .blend and export a glb.

    blender -b --factory-startup --python tools/blender/build_pod.py -- SOURCE.glb OUT_DIR

Writes OUT_DIR/pod.blend, OUT_DIR/pod.glb and OUT_DIR/pod-clips.json (frames, fps and loop
start of each clip, which the UI needs because a glb has no notion of looping).
"""

import json
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pod_anims  # noqa: E402
import pod_rig  # noqa: E402

JOINTS = ("ShoulderL", "ShoulderR", "ElbowL", "ElbowR")
# Written into the glb's asset.copyright; the source model is CC BY 4.0 (assets/CREDITS.md).
CREDIT = ('Based on "XYZ Homework Nier Pod" (https://skfb.ly/onPUQ) by ekHidos, CC BY 4.0 '
          "(http://creativecommons.org/licenses/by/4.0/); rigged and animated for pod-assistant")


# The lamp on top: its large cylinder is the eye light; the thin rings above and below it are trim.
LAMP = "Circle.017"
LAMP_GLASS = "Material.005"
LAMP_TRIM = ("Material.006", "Material.007")


def setup_light(pivots, pieces):
    """EyeLightCtl drives the EyeLight material on the lamp cylinder; the trim rings stop glowing."""
    ctl = bpy.data.objects.new("EyeLightCtl", None)
    bpy.context.scene.collection.objects.link(ctl)
    ctl.parent = pivots["Body"]
    # Its location.x is the glow strength, which would park it far beside the Pod in the viewport.
    ctl.hide_set(True)

    eye = bpy.data.materials.new("EyeLight")
    trim = bpy.data.materials["Material.007"]
    trim.name = "LampTrim"
    trim_bsdf = trim.node_tree.nodes["Principled BSDF"]
    trim_bsdf.inputs["Base Color"].default_value = (0.75, 0.68, 0.52, 1)
    trim_bsdf.inputs["Emission Strength"].default_value = 0.0
    for p in pieces:
        if p.name.startswith(LAMP):
            name = p.data.materials[0].name
            if name == LAMP_GLASS:
                p.data.materials[0] = eye
            elif name in LAMP_TRIM or name == "LampTrim":
                p.data.materials[0] = trim

    bsdf = eye.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.05, 0.05, 0.05, 1)
    bsdf.inputs["Roughness"].default_value = 0.4
    colour = bsdf.inputs["Emission Color"]
    for i, axis in enumerate(("SCALE_X", "SCALE_Z", "SCALE_Y")):
        _drive(colour, i, ctl, axis)
    _drive(bsdf.inputs["Emission Strength"], None, ctl, "LOC_X")
    return ctl


def _drive(socket, index, ob, transform):
    fc = socket.driver_add("default_value", index) if index is not None else socket.driver_add("default_value")
    var = fc.driver.variables.new()
    var.type = "TRANSFORMS"
    var.targets[0].id = ob
    var.targets[0].transform_type = transform
    var.targets[0].transform_space = "LOCAL_SPACE"
    fc.driver.expression = var.name


def apply_pose(pose, pivots, ctl):
    body = pivots["Body"]
    body.location = pose.body_loc
    body.rotation_euler = [math.radians(a) for a in pose.body_rot]
    for side in "LR":
        pivots["Shoulder" + side].rotation_euler = _joint(side, pose.shoulder[side])
        pivots["Elbow" + side].rotation_euler = _joint(side, pose.elbow[side])
    r, g, b = pose.light
    ctl.scale = (r, b, g)
    ctl.location = (pose.glow * pod_anims.EMISSION, 0, 0)


def _joint(side, angles):
    """Anatomical angles to Euler radians. The left arm (-Y) mirrors the right one across y=0."""
    x, y, z = angles
    if side == "L":
        x, z = -x, -z
    return [math.radians(x), math.radians(y), math.radians(z)]


def channels(pivots, ctl):
    yield pivots["Body"], "location"
    yield pivots["Body"], "rotation_euler"
    for j in JOINTS:
        yield pivots[j], "rotation_euler"
    yield ctl, "location"
    yield ctl, "scale"


def bake(clip, pivots, ctl):
    """One action per object, each pushed onto an NLA track named after the clip."""
    obs = [pivots["Body"], *[pivots[j] for j in JOINTS], ctl]
    for ob in obs:
        ob.animation_data_create()
        ob.animation_data.action = bpy.data.actions.new(f"{clip.name}.{ob.name}")
    for f in range(clip.frames + 1):
        apply_pose(clip.pose(f), pivots, ctl)
        for ob, path in channels(pivots, ctl):
            ob.keyframe_insert(path, frame=f + 1)
    for ob in obs:
        action = ob.animation_data.action
        for fc in _fcurves(action):
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
        track = ob.animation_data.nla_tracks.new()
        track.name = clip.name
        track.strips.new(clip.name, 1, action)
        track.mute = True
        ob.animation_data.action = None


def _fcurves(action):
    if hasattr(action, "fcurves"):
        return action.fcurves
    return [fc for layer in action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves]


def check_seams():
    """Looping clips must end where they restart; every clip must start or end at rest."""
    rest = pod_anims.Pose()
    bad = []
    for clip in pod_anims.CLIPS:
        if clip.loop_start is not None:
            d = _distance(clip.pose(clip.loop_start), clip.pose(clip.frames))
            if d > 1e-3:
                bad.append(f"{clip.name}: loop seam off by {d:.4f}")
        ends = {"enter": clip.frames, "exit": 0}.get(clip.name, 0)
        d = _distance(clip.pose(ends), rest, light=False)
        if d > 0.05:
            bad.append(f"{clip.name}: frame {ends} is {d:.3f} away from rest")
    return bad


def _distance(a, b, light=True):
    """Largest difference in rough 'visible' units; angles compare modulo a full turn."""
    def angles(p):
        return [*p.body_rot, *(x for s in "LR" for x in (*p.shoulder[s], *p.elbow[s]))]

    def others(p):
        return [*(x * 10 for x in p.body_loc), *((*p.light, p.glow / 3) if light else ())]

    turn = [abs((x - y + 180) % 360 - 180) / 10 for x, y in zip(angles(a), angles(b))]
    rest = [abs(x - y) for x, y in zip(others(a), others(b))]
    return max(turn + rest)


def main():
    src, out = sys.argv[sys.argv.index("--") + 1:]
    os.makedirs(out, exist_ok=True)
    bad = check_seams()
    if bad:
        raise SystemExit("seam check failed:\n  " + "\n  ".join(bad))

    pivots, pieces = pod_rig.build(src)
    ctl = setup_light(pivots, pieces)
    scene = bpy.context.scene
    scene.render.fps = pod_anims.FPS
    # AgX washes bright emission out to white; Standard is closer to how Qt Quick 3D shows it.
    scene.view_settings.view_transform = "Standard"
    for clip in pod_anims.CLIPS:
        bake(clip, pivots, ctl)
    apply_pose(pod_anims.Pose(), pivots, ctl)
    idle = pod_anims.CLIPS[0]
    for ob in pivots["Body"].children_recursive + [pivots["Body"]]:
        if ob.animation_data:
            ob.animation_data.nla_tracks[idle.name].mute = False
    scene.frame_start, scene.frame_end = 1, idle.frames + 1
    # Material preview cannot keep 30 fps here; drop frames so clips play at their real speed.
    scene.sync_mode = "FRAME_DROP"
    for ob in scene.objects:
        ob.select_set(False)
    bpy.context.view_layer.objects.active = None

    bpy.context.preferences.filepaths.save_version = 0  # no pod.blend1 backup on rebuild
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "pod.blend"))
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(out, "pod.glb"),
        export_format="GLB",
        export_animation_mode="NLA_TRACKS",
        export_force_sampling=True,
        export_anim_slide_to_zero=True,
        export_optimize_animation_size=False,
        export_optimize_animation_keep_anim_object=True,
        export_def_bones=False,
        export_copyright=CREDIT,
    )
    manifest = {c.name: c.manifest() for c in pod_anims.CLIPS}
    with open(os.path.join(out, "pod-clips.json"), "w") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")
    print("BUILT", out, ", ".join(manifest))


main()
