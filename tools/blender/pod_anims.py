"""The Pod's animation clips, one per UI state, as functions from frame to pose.

Poses are in the Pod's own frame (Blender, Z up): it faces -X, its right arm is on +Y, and it is
1 unit tall. A static root node turns that frame so the Pod faces -Y, Blender's front view.
Arm angles are anatomical: the same numbers on both arms make a mirrored pose, X+ spreads an arm
outward, and Y+ on the elbow lifts the forearm. Every clip sets every channel on every frame, so
switching clips never leaves a joint where the previous clip put it.

The eye light cannot travel through glb -> balsam as a material animation, so it is carried by
an empty, EyeLightCtl: its scale holds the colour and its location.x the emission strength.
Blender scale is written as (r, b, g) because the glTF exporter swaps Y and Z; in the glb, and so
in QML, the node's scale reads (r, g, b).
"""

import math
from dataclasses import dataclass, field

FPS = 30

# A warm palette in the spirit of NieR's UI: states differ mostly by brightness and blink rhythm.
YELLOW = (1.0, 0.72, 0.32)   # idle, enter, exit
ORANGE = (1.0, 0.3, 0.03)    # thinking
GOLD = (1.0, 0.58, 0.12)     # working
CREAM = (1.0, 0.84, 0.6)     # report
EMBER = (1.0, 0.1, 0.02)     # alert
SPARK = (1.0, 0.95, 0.55)    # confirm
GLOW = 2.5
# Glow values in this file are relative; this turns them into emission strength.
EMISSION = 0.3


@dataclass
class Pose:
    body_loc: tuple = (0.0, 0.0, 0.0)
    body_rot: tuple = (0.0, 0.0, 0.0)  # degrees; Y pitches the top toward the back
    shoulder: dict = field(default_factory=lambda: {"L": (0, 0, 0), "R": (0, 0, 0)})
    elbow: dict = field(default_factory=lambda: {"L": (0, 0, 0), "R": (0, 0, 0)})
    light: tuple = YELLOW
    glow: float = GLOW


def arms(shoulder, elbow):
    """The same anatomical angles on both arms: a symmetric pose."""
    return {"L": shoulder, "R": shoulder}, {"L": elbow, "R": elbow}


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


STEADY = arms((0, -5, 0), (0, 20, 0))
INTRO = 12


def _toward(target_arms, f):
    k = smooth(0, INTRO, f)
    rest = arms((0, 0, 0), (0, 0, 0))
    return tuple({s: lerp(rest[i][s], target_arms[i][s], k) for s in "LR"} for i in range(2))


def spring(x, dur):
    """0 -> 1 over dur frames with a ~7% overshoot, landing exactly on 1 at dur."""
    if x <= 0:
        return 0.0
    s = min(x / dur, 1.0)
    return 1 - math.exp(-5 * s) * math.cos(6 * s) * (1 - smooth(0.8, 1.0, s))


def gesture(u, a, b, c, d, wind=0.12):
    """A small counter-move before a, springs up by b, holds, springs back down by d."""
    anticip = -wind * math.sin(math.pi * smooth(a - 6, a, u)) if u < a else 0.0
    return anticip + spring(u - a, b - a) - spring(u - c, d - c)


def thinking(f):
    """Looks around: big yaw turns with a lean into the turn, the arms lagging behind."""
    t = max(f - INTRO, 0) / 120
    k = smooth(0, INTRO, f)
    look = k * wave(t, 1)
    lag = k * wave(t, 1, -0.08)
    sh = {"L": (-3 * lag, 4 * k, 0), "R": (3 * lag, 4 * k, 0)}
    el = arms((0, 0, 0), (0, 8 * k, 0))[1]
    return Pose(
        body_loc=(0, 0.025 * wave(t, 1), 0.035 * wave(t, 2)),
        body_rot=(-5 * look, 0, 20 * look),
        shoulder=sh, elbow=el,
        light=lerp(YELLOW, ORANGE, k),
        glow=blink(t, 6, 0.3, 3.0),
    )


SPIN = 30


def working(f):
    """One flourishing turn on entering, arms flung out mid-turn, then a steady side-to-side drift."""
    turn = smooth(2, SPIN - 2, f)
    fling = bump(2, 10, SPIN - 10, SPIN - 2, f)
    k = smooth(0, SPIN, f)
    t = max(f - SPIN, 0) / 60
    sh, el = arms((25 * fling, -5 * k, 0), (0, 20 * k - 25 * fling, 0))
    return Pose(
        body_loc=(0, 0.03 * wave(t, 1), 0.005 * wave(t, 2) + 0.04 * fling),
        # Modulo a turn, so the loop holds the identity rotation rather than 360 degrees.
        body_rot=(-3 * wave(t, 1), 0, (360 * turn) % 360),
        shoulder=sh, elbow=el,
        light=GOLD,
        glow=blink(t, 6, 0.2, 3.5) + 3.0 * fling,
    )


def report(f):
    """Two different gestures by the left arm (point forward, open outward), the right answering."""
    u = max(f - INTRO, 0)
    k = smooth(0, INTRO, f)
    t = u / 120
    g1 = gesture(u, 10, 22, 40, 54)
    g2 = gesture(u, 64, 76, 92, 106)
    # The elbow follows the shoulder four frames late.
    g1e = gesture(u, 14, 26, 44, 58)
    g2e = gesture(u, 68, 80, 96, 110)
    gr = gesture(u, 44, 56, 62, 74, wind=0.08)
    beat = bump(18, 22, 22, 30, u) + bump(72, 76, 76, 84, u)
    sh = {"L": (4 * g1 + 22 * g2, -6 * k - 10 * g1 - 4 * g2, -4 * g1 + 14 * g2),
          "R": (6 * gr, -4 * k - 5 * gr, 6 * gr)}
    el = {"L": (0, 8 * k + 32 * g1e + 18 * g2e, 0),
          "R": (0, 6 * k + 16 * gr, 0)}
    lean = g1 + g2 - 0.6 * gr
    # The left arm is on -Y, so leaning and turning toward it are negative roll and yaw.
    return Pose(
        body_loc=(0, -0.012 * (g1e + g2e - gr), 0.012 * wave(t, 2) - 0.012 * beat),
        body_rot=(4 * lean, -3 * k - 2 * beat, -6 * (g1e + g2e) + 4 * gr),
        shoulder=sh, elbow=el,
        light=lerp(YELLOW, CREAM, k),
        glow=GLOW + 0.8 * (g1 + g2 + 0.5 * gr) * k,
    )


ALERT_HOP = 20


def alert(f):
    """Startled: a small hop and recoil, arms jerk out then come in to a guard, then alert hovering."""
    hop = spring(f, 5) - spring(f - 6, 12)
    jerk = spring(f, 4) - spring(f - 5, 10)
    guard = smooth(4, 16, f)
    t = max(f - ALERT_HOP, 0) / 60
    sh, el = arms((18 * jerk + 4 * guard, -6 * guard, 0), (0, 28 * guard - 10 * jerk, 0))
    return Pose(
        body_loc=(0.03 * hop, 0, 0.06 * hop + 0.02 * wave(t, 1)),
        body_rot=(4 * sway(t, 1, 0.1, 1) * guard, 10 * hop, 0),
        shoulder=sh, elbow=el,
        light=lerp(YELLOW, EMBER, smooth(0, 4, f)),
        glow=GLOW + 2.5 * hop + (blink(t, 2, 1.0, 3.5) - GLOW) * smooth(14, ALERT_HOP, f),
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
        light=lerp(YELLOW, SPARK, flash),
        glow=GLOW + 2.0 * flash,
    )


CLIPS = [
    Clip("idle", 240, 0, idle),
    Clip("thinking", INTRO + 120, INTRO, thinking),
    Clip("working", SPIN + 60, SPIN, working),
    Clip("report", INTRO + 120, INTRO, report),
    Clip("alert", ALERT_HOP + 60, ALERT_HOP, alert),
    Clip("enter", 45, None, enter),
    Clip("exit", 36, None, exit_),
    Clip("confirm", 24, None, confirm),
]
