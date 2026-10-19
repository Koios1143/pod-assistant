"""The Pod's animation clips, one per UI state, as functions from frame to pose.

Rig axes (Blender, Z up): the Pod faces -X, its left arm is on +Y, the whole Pod is 1 unit tall.
Every clip sets every channel on every frame, so switching clips never leaves a joint where
the previous clip put it.

The eye light cannot travel through glb -> balsam as a material animation, so it is carried by
an empty, EyeLightCtl: its scale holds the colour and its location.x the emission strength.
Blender scale is written as (r, b, g) because the glTF exporter swaps Y and Z; in the glb, and so
in QML, the node's scale reads (r, g, b).
"""

import math
from dataclasses import dataclass, field

FPS = 30

YELLOW = (1.0, 0.72, 0.15)
CYAN = (0.35, 0.85, 1.0)
WHITE = (1.0, 0.9, 0.72)
RED = (1.0, 0.12, 0.06)
GREEN = (0.3, 1.0, 0.45)
GLOW = 2.5


@dataclass
class Pose:
    body_loc: tuple = (0.0, 0.0, 0.0)
    body_rot: tuple = (0.0, 0.0, 0.0)  # degrees; Y pitches the top toward the back
    shoulder: dict = field(default_factory=lambda: {"L": (0, 0, 0), "R": (0, 0, 0)})
    elbow: dict = field(default_factory=lambda: {"L": (0, 0, 0), "R": (0, 0, 0)})
    light: tuple = YELLOW
    glow: float = GLOW


def arms(shoulder, elbow):
    """Left-arm angles, mirrored onto the right arm (X and Z flip sign across the y=0 plane)."""
    def mirror(r):
        return (-r[0], r[1], -r[2])
    return {"L": shoulder, "R": mirror(shoulder)}, {"L": elbow, "R": mirror(elbow)}


@dataclass
class Clip:
    name: str
    frames: int
    # Frame the loop restarts from, or None for a one-shot that holds its last frame.
    loop_start: int | None
    pose: object

    def manifest(self):
        ms = lambda f: None if f is None else round(f * 1000 / FPS)
        return {"frames": self.frames, "fps": FPS, "loopStart": self.loop_start,
                "durationMs": ms(self.frames), "loopStartMs": ms(self.loop_start)}


def wave(t, cycles, phase=0.0):
    return math.sin(2 * math.pi * (cycles * t + phase))


def sway(t, cycles, phase, amp):
    """A phase-shifted wave that is still exactly 0 at t = 0, so the loop starts from rest."""
    return amp * (wave(t, cycles, phase) - wave(0, cycles, phase))


def smooth(a, b, x):
    x = min(max((x - a) / (b - a), 0.0), 1.0)
    return x * x * (3 - 2 * x)


def bump(a, b, c, d, x):
    """0 before a, rises to 1 by b, holds, falls back to 0 between c and d."""
    return smooth(a, b, x) * (1 - smooth(c, d, x))


def lerp(a, b, k):
    if isinstance(a, tuple):
        return tuple(lerp(x, y, k) for x, y in zip(a, b))
    return a + (b - a) * k


def blink(t, cycles, low, high):
    """A soft on/off blink: mostly high, dipping to low once per cycle."""
    x = (cycles * t) % 1.0
    return lerp(high, low, bump(0.55, 0.65, 0.8, 0.95, x))


def idle(f):
    t = f / 240
    adjust = bump(0.55, 0.62, 0.75, 0.85, t)
    sh, el = arms((0, sway(t, 2, 0.08, 3) - 6 * adjust, 0), (0, sway(t, 2, 0.2, 4), 0))
    sh["R"] = (0, sway(t, 2, 0.3, 3) - 2 * adjust, 0)
    return Pose(
        body_loc=(0, 0.006 * wave(t, 1), 0.02 * wave(t, 2)),
        body_rot=(1.5 * wave(t, 1), -4 * adjust, sway(t, 1, 0.15, 3) + 8 * adjust),
        shoulder=sh, elbow=el,
        glow=GLOW + 0.5 * wave(t, 2),
    )


TUCK = arms((-6, -10, 0), (0, 70, 0))
STEADY = arms((0, -5, 0), (0, 20, 0))
SPREAD = arms((30, -15, 0), (0, -15, 0))
INTRO = 12


def _toward(target_arms, f):
    k = smooth(0, INTRO, f)
    rest = arms((0, 0, 0), (0, 0, 0))
    return tuple({s: lerp(rest[i][s], target_arms[i][s], k) for s in "LR"} for i in range(2))


def thinking(f):
    t = max(f - INTRO, 0) / 120
    sh, el = _toward(TUCK, f)
    return Pose(
        body_loc=(0, 0.012 * wave(t, 1), 0.015 * wave(t, 2)),
        body_rot=(sway(t, 1, 0.25, 2), 0, 0),
        shoulder=sh, elbow=el,
        light=lerp(YELLOW, CYAN, smooth(0, INTRO, f)),
        glow=blink(t, 6, 0.3, 3.0),
    )


def working(f):
    t = max(f - INTRO, 0) / 60
    sh, el = _toward(STEADY, f)
    return Pose(
        body_loc=(0, 0.03 * wave(t, 1), 0.005 * wave(t, 2)),
        body_rot=(-3 * wave(t, 1), 0, 0),
        shoulder=sh, elbow=el,
        light=CYAN,
        glow=blink(t, 6, 0.2, 3.5),
    )


def report(f):
    t = max(f - INTRO, 0) / 120
    lift = smooth(0, INTRO, f)
    # Left arm presents twice per loop; the right arm answers half a beat later, smaller.
    left = bump(0.05, 0.18, 0.32, 0.45, t) + bump(0.55, 0.66, 0.8, 0.92, t)
    right = bump(0.3, 0.42, 0.55, 0.68, t)
    sh = {"L": (8 * left, lift * (-8 - 22 * left), 0), "R": (-4 * right, lift * (-4 - 12 * right), 0)}
    el = {"L": (0, -25 * left, 0), "R": (0, 10 * lift - 20 * right, 0)}
    return Pose(
        body_loc=(0, 0.004 * wave(t, 2), 0.015 * wave(t, 2)),
        body_rot=(0, -3 * lift, 4 * (left - right)),
        shoulder=sh, elbow=el,
        light=lerp(YELLOW, WHITE, lift),
        glow=GLOW + 0.4 * wave(t, 4),
    )


def alert(f):
    # Dies out completely before the loop starts at frame 14.
    shake = math.exp(-f / 6) * math.sin(f * 2.2) * (1 - smooth(9, 14, f))
    t = max(f - 14, 0) / 60
    k = smooth(0, 5, f)
    rest = arms((0, 0, 0), (0, 0, 0))
    sh = {s: lerp(rest[0][s], SPREAD[0][s], k) for s in "LR"}
    el = {s: lerp(rest[1][s], SPREAD[1][s], k) for s in "LR"}
    return Pose(
        body_loc=(0.01 * shake, 0.05 * shake + 0.002 * wave(t, 8), 0.01 * wave(t, 1)),
        body_rot=(10 * shake, 0, 6 * shake),
        shoulder=sh, elbow=el,
        light=RED,
        glow=4.0 * math.exp(-f / 4) * (1 - smooth(9, 14, f)) + blink(t, 2, 1.0, 3.0),
    )


def enter(f):
    k = 1 - (1 - smooth(0, 36, f)) ** 2
    overshoot = math.sin(math.pi * smooth(24, 45, f)) * 0.02
    trail = 1 - smooth(0, 40, f)
    sh, el = arms((0, 18 * trail, 0), (0, -12 * trail, 0))
    return Pose(
        body_loc=(0, 1.6 * (1 - k), 0.9 * (1 - k) - overshoot),
        body_rot=(-20 * trail, 6 * trail, 0),
        shoulder=sh, elbow=el,
        glow=GLOW * smooth(20, 45, f),
    )


def exit_(f):
    dip = math.sin(math.pi * smooth(0, 10, f)) * (1 - smooth(8, 12, f))
    go = smooth(8, 36, f) ** 2
    sh, el = arms((-4 * go, -8 * dip + 15 * go, 0), (0, 30 * smooth(0, 10, f), 0))
    return Pose(
        body_loc=(0, 1.8 * go, -0.04 * dip + 1.2 * go),
        body_rot=(25 * go, -6 * dip, 0),
        shoulder=sh, elbow=el,
        glow=GLOW * (1 - smooth(10, 30, f)),
    )


def confirm(f):
    nod = -12 * bump(0, 6, 6, 13, f) + 3 * bump(9, 14, 14, 21, f)
    flash = bump(0, 3, 10, 22, f)
    sh, el = arms((0, 4 * bump(0, 6, 8, 16, f), 0), (0, 0, 0))
    return Pose(
        body_loc=(0, 0, -0.012 * bump(0, 6, 8, 16, f)),
        body_rot=(0, nod, 0),
        shoulder=sh, elbow=el,
        light=lerp(YELLOW, GREEN, flash),
        glow=GLOW + 2.0 * flash,
    )


CLIPS = [
    Clip("idle", 240, 0, idle),
    Clip("thinking", INTRO + 120, INTRO, thinking),
    Clip("working", INTRO + 60, INTRO, working),
    Clip("report", INTRO + 120, INTRO, report),
    Clip("alert", 14 + 60, 14, alert),
    Clip("enter", 45, None, enter),
    Clip("exit", 36, None, exit_),
    Clip("confirm", 24, None, confirm),
]
