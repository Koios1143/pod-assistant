"""explain-clips 的範本（manim）。clip.py 用 manim 執行這個檔案裡的一個 Scene；顏色照 Pod 的 Theme（ui/Theme.qml）。"""

import random

from manim import (DOWN, LEFT, PI, RIGHT, UP, Axes, Circle, DashedLine, Dot, FadeIn, Line, Rectangle, Scene, Text, ValueTracker,
                   VGroup, always_redraw, linear, np)

BG, ACCENT, INK, MUTED, ALERT = "#171817", "#d99b45", "#d7d0c4", "#8a8377", "#c8553d"
FACE = "IBM Plex Sans TC"


def title(text: str) -> Text:
    return Text(text, font=FACE, font_size=28, color=INK).to_edge(UP)


class UnitCircleSine(Scene):
    def construct(self):
        self.camera.background_color = BG
        circle = Circle(radius=1.2, color=MUTED).shift(LEFT * 4)
        axes = Axes(x_range=[0, 2 * PI, PI / 2], y_range=[-1.3, 1.3, 1], x_length=6.5, y_length=2.8,
                    axis_config={"color": MUTED, "include_ticks": False, "tip_width": 0.15, "tip_height": 0.15}).shift(RIGHT * 1.6)
        t = ValueTracker(0)
        dot = always_redraw(lambda: Dot(circle.point_at_angle(t.get_value()), color=ACCENT))
        radius = always_redraw(lambda: Line(circle.get_center(), dot.get_center(), color=INK, stroke_width=2))
        height = always_redraw(lambda: Line(dot.get_center(), [dot.get_center()[0], circle.get_center()[1], 0], color=ACCENT, stroke_width=3))
        curve = always_redraw(lambda: axes.plot(np.sin, x_range=[0, max(t.get_value(), 0.001)], color=ACCENT))
        link = always_redraw(lambda: DashedLine(dot.get_center(), axes.c2p(t.get_value(), np.sin(t.get_value())), color=MUTED, stroke_width=1.5))
        self.add(circle, axes, radius, height, dot, curve, link)
        self.play(FadeIn(title("sin θ = 單位圓上那一點的高度")))
        self.play(t.animate.set_value(2 * PI), run_time=6, rate_func=linear)
        self.wait(0.5)


class BubbleSort(Scene):
    def construct(self):
        self.camera.background_color = BG
        random.seed(7)
        values = random.sample(range(1, 10), 7)
        bars = VGroup(*[Rectangle(width=0.7, height=v * 0.45, fill_color=MUTED, fill_opacity=1, stroke_width=0) for v in values])
        bars.arrange(RIGHT, buff=0.25, aligned_edge=DOWN).shift(DOWN * 1.2)
        self.add(title("泡泡排序：相鄰的兩個比大小，大的往後換"), bars)
        n = len(values)
        for end in range(n - 1, 0, -1):
            for i in range(end):
                a, b = bars[i], bars[i + 1]
                self.play(a.animate.set_fill(ACCENT), b.animate.set_fill(ACCENT), run_time=0.12)
                if values[i] > values[i + 1]:
                    self.play(a.animate.move_to([b.get_center()[0], a.get_center()[1], 0]),
                              b.animate.move_to([a.get_center()[0], b.get_center()[1], 0]), run_time=0.25)
                    bars[i], bars[i + 1] = b, a
                    values[i], values[i + 1] = values[i + 1], values[i]
                self.play(bars[i].animate.set_fill(MUTED), bars[i + 1].animate.set_fill(MUTED), run_time=0.08)
            self.play(bars[end].animate.set_fill(INK), run_time=0.1)
        self.play(bars[0].animate.set_fill(INK), run_time=0.1)
        self.wait(0.6)


class BinarySearch(Scene):
    def construct(self):
        self.camera.background_color = BG
        values = [3, 8, 12, 17, 21, 26, 30, 34, 41, 47, 52]
        target = 34
        cells = VGroup(*[VGroup(Rectangle(width=0.85, height=0.85, color=MUTED, stroke_width=2),
                                Text(str(v), font=FACE, font_size=24, color=INK)) for v in values]).arrange(RIGHT, buff=0.08)
        self.add(title(f"二分搜尋：找 {target}，每次看中間、丟掉一半"), cells)
        lo, hi = 0, len(values) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            self.play(cells[mid][0].animate.set_stroke(ACCENT, width=5), run_time=0.4)
            if values[mid] == target:
                self.play(cells[mid][0].animate.set_fill(ACCENT, opacity=0.35), run_time=0.4)
                break
            drop = range(lo, mid + 1) if values[mid] < target else range(mid, hi + 1)
            self.play(*[cells[i].animate.set_opacity(0.2) for i in drop], run_time=0.5)
            lo, hi = (mid + 1, hi) if values[mid] < target else (lo, mid - 1)
        self.wait(0.8)
