"""explain-clips 的範本（manim）。clip.py 用 manim 執行這個檔案裡的一個 Scene；顏色照 Pod 的 Theme（ui/Theme.qml）。"""

import random

from manim import (DOWN, LEFT, PI, RIGHT, UP, Arrow, Axes, Circle, Create, DashedLine, Dot, FadeIn, GrowArrow, Line, Rectangle, Scene,
                   Text, ValueTracker, VGroup, always_redraw, linear, np)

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


class TcpHandshake(Scene):
    def construct(self):
        self.camera.background_color = BG
        self.add(title("TCP 三次握手：連線前先確認雙方都收得到"))
        left = VGroup(Rectangle(width=2.2, height=0.8, color=MUTED), Text("用戶端", font=FACE, font_size=24, color=INK)).move_to(LEFT * 4.5 + UP * 1.6)
        right = VGroup(Rectangle(width=2.2, height=0.8, color=MUTED), Text("伺服器", font=FACE, font_size=24, color=INK)).move_to(RIGHT * 4.5 + UP * 1.6)
        lines = VGroup(DashedLine(left.get_bottom(), left.get_bottom() + DOWN * 4.2, color=MUTED),
                       DashedLine(right.get_bottom(), right.get_bottom() + DOWN * 4.2, color=MUTED))
        self.play(FadeIn(left), FadeIn(right), Create(lines), run_time=0.8)
        steps = [("SYN：我想連線（序號 x）", 1, 0.7), ("SYN-ACK：收到 x，我也要連（序號 y）", -1, -0.5), ("ACK：收到 y", 1, -1.7)]
        for text, direction, y in steps:
            a, b = (LEFT * 4.5, RIGHT * 4.5) if direction > 0 else (RIGHT * 4.5, LEFT * 4.5)
            arrow = Arrow(a + UP * y, b + UP * (y - 0.5), color=ACCENT, buff=0, stroke_width=4, max_tip_length_to_length_ratio=0.04)
            label = Text(text, font=FACE, font_size=22, color=INK).next_to(arrow, UP, buff=0.1)
            self.play(GrowArrow(arrow), FadeIn(label), run_time=1.0)
            self.wait(0.4)
        done = Text("連線建立，開始傳資料", font=FACE, font_size=24, color=ACCENT).to_edge(DOWN)
        self.play(FadeIn(done), run_time=0.5)
        self.wait(1.0)


class GitBranch(Scene):
    def construct(self):
        self.camera.background_color = BG
        self.add(title("git 分支：從某個 commit 分出去，各自前進，再合併回來"))
        main_y, feat_y = 0.4, -1.0
        def commit(x, y, color=MUTED):
            return Dot([x, y, 0], radius=0.16, color=color)
        mains = [commit(x, main_y) for x in (-5, -3.5, -2)]
        self.play(*[FadeIn(c) for c in mains], *[Create(Line(mains[i].get_center(), mains[i + 1].get_center(), color=MUTED)) for i in range(2)], run_time=0.8)
        self.add(Text("main", font=FACE, font_size=22, color=MUTED).next_to(mains[0], LEFT))
        feats = [commit(x, feat_y, ACCENT) for x in (-0.5, 1)]
        self.play(Create(Line(mains[-1].get_center(), feats[0].get_center(), color=ACCENT)), FadeIn(feats[0]), run_time=0.6)
        self.add(Text("feature", font=FACE, font_size=22, color=ACCENT).next_to(feats[0], DOWN))
        self.play(Create(Line(feats[0].get_center(), feats[1].get_center(), color=ACCENT)), FadeIn(feats[1]), run_time=0.6)
        m2 = commit(0.2, main_y)
        self.play(Create(Line(mains[-1].get_center(), m2.get_center(), color=MUTED)), FadeIn(m2), run_time=0.6)
        merge = commit(2.8, main_y, INK)
        self.play(Create(Line(m2.get_center(), merge.get_center(), color=MUTED)), Create(Line(feats[1].get_center(), merge.get_center(), color=ACCENT)),
                  FadeIn(merge), run_time=0.9)
        self.play(FadeIn(Text("merge commit：兩邊的改動都在", font=FACE, font_size=22, color=INK).next_to(merge, UP)), run_time=0.5)
        self.wait(1.0)


class ProcessThread(Scene):
    def construct(self):
        self.camera.background_color = BG
        self.add(title("行程有自己的記憶體；執行緒在行程裡，共用那份記憶體"))
        def process(x, label, n_threads):
            box = Rectangle(width=4.6, height=3.6, color=MUTED, stroke_width=2).move_to([x, -0.4, 0])
            name = Text(label, font=FACE, font_size=24, color=INK).next_to(box, UP, buff=0.12)
            mem = VGroup(Rectangle(width=3.8, height=0.8, color=ACCENT, fill_color=ACCENT, fill_opacity=0.18, stroke_width=2),
                         Text("記憶體（變數、堆積）", font=FACE, font_size=20, color=INK)).move_to([x, 0.6, 0])
            threads = VGroup(*[Line([x - 1.4 + i * 1.4, -0.4, 0], [x - 1.4 + i * 1.4, -1.9, 0], color=INK, stroke_width=4) for i in range(n_threads)])
            labels = VGroup(*[Text(f"執行緒 {i + 1}", font=FACE, font_size=16, color=MUTED).next_to(t, DOWN, buff=0.08) for i, t in enumerate(threads)])
            return box, name, mem, threads, labels
        a = process(-3.0, "行程 A", 3)
        b = process(3.0, "行程 B", 1)
        for box, name, mem, threads, labels in (a, b):
            self.play(Create(box), FadeIn(name), run_time=0.5)
            self.play(FadeIn(mem), run_time=0.4)
            self.play(*[Create(t) for t in threads], FadeIn(labels), run_time=0.6)
        # 同一個行程的執行緒都碰得到同一份記憶體
        links = VGroup(*[DashedLine(t.get_top(), [t.get_top()[0], 0.2, 0], color=ACCENT, stroke_width=2) for t in a[3]])
        self.play(Create(links), run_time=0.6)
        wall = Text("✕ 不能直接讀", font=FACE, font_size=20, color=ALERT).move_to([0, 0.6, 0])
        self.play(FadeIn(wall), run_time=0.5)
        note = Text("執行緒切換便宜、要小心同時改同一個變數；行程彼此隔離，要用管線、socket 才能交換資料",
                    font=FACE, font_size=18, color=MUTED).to_edge(DOWN)
        self.play(FadeIn(note), run_time=0.6)
        self.wait(1.2)
