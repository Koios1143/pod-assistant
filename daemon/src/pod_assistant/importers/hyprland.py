"""從 hyprland.lua 產生 answer recipe（trust = config）。

流程：原始碼 → Bind（解析）→ BindGroup（同一種動作的按鍵併在一起）→ AnswerRecipe。
Lua 只做靜態解析，不執行；`hyprctl binds -j` 只用來對照有沒有漏掉。
"""

import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..recipe import (
    Action,
    AnswerBlock,
    AnswerRecipe,
    Explain,
    Match,
    Offer,
    Requires,
    Say,
    Source,
)
from .emit import Imported, SlugPool, home_relative, slugify, source_time
from .hyprland_actions import ActionKind, classify_dispatcher, classify_exec
from .shellcmd import program_of
from .lua import Call, Closure, Evaluator, LuaError, LuaTable, Token, block_end, render, tokenize

DEFAULT_CONFIG = Path("~/.config/hypr/hyprland.lua")
SOURCE_PREFIX = "hyprland-bind"
Getenv = Callable[[str], str | None]


@dataclass(frozen=True)
class Bind:
    line: int
    keys: str
    action: Call | Closure
    options: dict[str, Any]
    comment: str
    in_loop: bool

    @property
    def mouse(self) -> bool:
        return bool(self.options.get("mouse"))


@dataclass
class Parsed:
    binds: list[Bind] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


_CODE_LIKE = re.compile(r"\w[.:]\w+\(")


def _comment_lines(tokens: list[Token]) -> dict[int, str]:
    """只佔一整行的 `--` 註解，行號 → 文字。註解掉的程式碼和只有網址的行不是說明，丟掉。"""
    out: dict[int, str] = {}
    for t in tokens:
        if t.kind == "comment" and t.own_line and not t.block:
            text = t.text.lstrip("-").strip()
            out[t.line] = "" if (not text or _CODE_LIKE.search(text) or "http" in text) else text
    return out


def _comment_above(lines: dict[int, str], line: int) -> str:
    """緊貼在上方、連續的註解行；中間被丟掉的行（程式碼、網址）不會截斷這一段。"""
    parts: list[str] = []
    n = line - 1
    while n in lines:
        if lines[n]:
            parts.append(lines[n])
        n -= 1
    return " ".join(reversed(parts))


class _Walker:
    def __init__(self, src: str, getenv: Getenv) -> None:
        self.src = src
        self.all_tokens = tokenize(src)
        self.tokens = [t for t in self.all_tokens if t.kind != "comment"]
        self.comments = _comment_lines(self.all_tokens)
        self.trailing = {t.line: t.text.lstrip("-").strip() for t in self.all_tokens if t.kind == "comment" and not t.own_line and not t.block}
        self.getenv = getenv
        self.parsed = Parsed()

    def run(self) -> Parsed:
        self._walk(0, len(self.tokens), {}, None)
        return self.parsed

    def _eval(self, pos: int, env: dict[str, Any]) -> tuple[Any, int]:
        return Evaluator(self.tokens, self.src, env, self.getenv).evaluate(pos)

    def _is(self, i: int, *words: str) -> bool:
        return i < len(self.tokens) and self.tokens[i].text in words and self.tokens[i].kind in ("name", "op")

    def _walk(self, lo: int, hi: int, env: dict[str, Any], loop_line: int | None) -> None:
        i = lo
        while i < hi:
            t = self.tokens[i]
            if t.kind == "name" and t.text == "local" and i + 3 < hi and self._is(i + 2, "=") and not self._is(i + 3, "hl"):
                try:
                    env[self.tokens[i + 1].text], i = self._eval(i + 3, env)
                except LuaError:
                    i += 3
            elif t.kind == "name" and t.text == "function":
                i = block_end(self.tokens, i) + 1
            elif t.kind == "name" and t.text == "for":
                i = self._loop(i, env, loop_line)
            elif t.kind == "name" and t.text == "hl" and self._is(i + 1, ".") and self._is(i + 2, "bind") and self._is(i + 3, "("):
                i = self._bind(i, env, loop_line)
            else:
                i += 1

    def _loop(self, i: int, env: dict[str, Any], outer: int | None) -> int:
        do = next(j for j in range(i, len(self.tokens)) if self._is(j, "do"))
        end = block_end(self.tokens, do)
        anchor = outer if outer is not None else self.tokens[i].line
        if self._is(i + 2, "="):
            try:
                var = self.tokens[i + 1].text
                start, pos = self._eval(i + 3, env)
                assert self._is(pos, ",")
                stop, pos = self._eval(pos + 1, env)
                step = 1
                if self._is(pos, ","):
                    step, pos = self._eval(pos + 1, env)
                for n in range(start, stop + 1, step):
                    self._walk(do + 1, end, {**env, var: n}, anchor)
                return end + 1
            except (LuaError, AssertionError, TypeError):
                pass
        if any(self._is(j, "bind") and self._is(j - 1, ".") for j in range(do, end)):
            self.parsed.skipped.append(f"第 {self.tokens[i].line} 行的迴圈裡有 hl.bind，但迴圈範圍算不出來")
        return end + 1

    def _bind(self, i: int, env: dict[str, Any], loop_line: int | None) -> int:
        first = self.tokens[i]
        try:
            keys, pos = self._eval(i + 4, env)
            if not self._is(pos, ","):
                raise LuaError(f"第 {first.line} 行：hl.bind 缺少動作")
            action, pos = self._eval(pos + 1, env)
            options: dict[str, Any] = {}
            if self._is(pos, ","):
                opts, pos = self._eval(pos + 1, env)
                options = opts.named() if isinstance(opts, LuaTable) else {}
            if not self._is(pos, ")"):
                raise LuaError(f"第 {first.line} 行：hl.bind 的括號沒有對上")
            if not isinstance(keys, str) or not isinstance(action, (Call, Closure)):
                raise LuaError(f"第 {first.line} 行：hl.bind 的按鍵或動作不是預期的型別")
        except LuaError as exc:
            self.parsed.skipped.append(str(exc))
            return i + 4
        last_line = self.tokens[pos].line
        above = _comment_above(self.comments, loop_line if loop_line is not None else first.line)
        trailing = self.trailing.get(last_line, "")
        self.parsed.binds.append(
            Bind(first.line, keys, action, options, " ".join(x for x in (above, trailing) if x), loop_line is not None)
        )
        return pos + 1


def parse_binds(src: str, getenv: Getenv = os.environ.get) -> Parsed:
    return _Walker(src, getenv).run()


# ---------------------------------------------------------------- 按鍵

_MODS = {"SUPER": ("Super", 64), "CTRL": ("Ctrl", 4), "CONTROL": ("Ctrl", 4), "SHIFT": ("Shift", 1), "ALT": ("Alt", 8)}
_KEY_NAMES = {
    "left": "←", "right": "→", "up": "↑", "down": "↓", "plus": "+", "equal": "=", "minus": "-",
    "Escape": "Esc", "Return": "Enter", "mouse:272": "滑鼠左鍵", "mouse:273": "滑鼠右鍵",
    "mouse_down": "滑鼠滾輪向下", "mouse_up": "滑鼠滾輪向上",
    "switch:on:Lid Switch": "闔上筆電螢幕（Lid Switch）", "switch:off:Lid Switch": "掀開筆電螢幕（Lid Switch）",
    "XF86AudioRaiseVolume": "音量增加鍵（XF86AudioRaiseVolume）", "XF86AudioLowerVolume": "音量減少鍵（XF86AudioLowerVolume）",
    "XF86AudioMute": "靜音鍵（XF86AudioMute）", "XF86AudioMicMute": "麥克風靜音鍵（XF86AudioMicMute）",
    "XF86MonBrightnessUp": "亮度增加鍵（XF86MonBrightnessUp）", "XF86MonBrightnessDown": "亮度減少鍵（XF86MonBrightnessDown）",
    "XF86AudioNext": "下一首鍵（XF86AudioNext）", "XF86AudioPrev": "上一首鍵（XF86AudioPrev）",
    "XF86AudioPlay": "播放鍵（XF86AudioPlay）", "XF86AudioPause": "暫停鍵（XF86AudioPause）",
}


def _split_keys(expr: str) -> tuple[list[str], str]:
    parts = [p.strip() for p in expr.split(" + ")]
    return parts[:-1], parts[-1]


def pretty_keys(expr: str) -> str:
    mods, key = _split_keys(expr)
    named = [_MODS[m.upper()][0] if m.upper() in _MODS else m for m in mods]
    return " + ".join([*named, _KEY_NAMES.get(key, key)])


def modmask(expr: str) -> tuple[int, str]:
    """對照 hyprctl 用的 (修飾鍵遮罩, 小寫按鍵名)。"""
    mods, key = _split_keys(expr)
    return sum(_MODS[m.upper()][1] for m in mods if m.upper() in _MODS), key.lower()


def _join_keys(keys: list[str]) -> str:
    if len(keys) > 4:
        return f"{keys[0]} 到 {keys[-1]}（共 {len(keys)} 個）"
    return "、".join(keys[:-1]) + " 或 " + keys[-1] if len(keys) > 1 else keys[0]


def _key_words(expr: str) -> list[str]:
    mods, key = _split_keys(expr)
    return [*(_MODS[m.upper()][0] for m in mods if m.upper() in _MODS), key]


# ---------------------------------------------------------------- 分組與對應

@dataclass(frozen=True)
class BindGroup:
    kind: ActionKind
    binds: tuple[Bind, ...]

    @property
    def keys(self) -> list[str]:
        return list(dict.fromkeys(pretty_keys(b.keys) for b in self.binds))

    @property
    def first_line(self) -> int:
        return min(b.line for b in self.binds)

    @property
    def comment(self) -> str:
        return next((b.comment for b in sorted(self.binds, key=lambda b: b.line) if b.comment), "")

    @property
    def actions(self) -> list[str]:
        return list(dict.fromkeys(_action_text(b) for b in self.binds))


def _action_text(bind: Bind) -> str:
    return "(自訂的 Lua 函式)" if isinstance(bind.action, Closure) else render(bind.action)


def classify(bind: Bind) -> ActionKind:
    action = bind.action
    if isinstance(action, Closure):
        slug = "custom-" + slugify(bind.keys.replace(" + ", " "))
        return ActionKind(slug, "執行自訂的 Lua 動作", "system", templated=False)
    if action.func == "hl.dsp.exec_cmd" and action.args and isinstance(action.args[0], str):
        return classify_exec(action.args[0])
    return classify_dispatcher(action)


def group_binds(binds: list[Bind]) -> list[BindGroup]:
    by_slug: dict[str, list[Bind]] = {}
    kinds: dict[str, ActionKind] = {}
    for b in sorted(binds, key=lambda b: b.line):
        kind = classify(b)
        by_slug.setdefault(kind.slug, []).append(b)
        kinds.setdefault(kind.slug, kind)
    return [BindGroup(kinds[s], tuple(bs)) for s, bs in by_slug.items()]


_ASCII_SENTENCE = re.compile(r"^[\x20-\x7e]+$")


def _first_sentence(comment: str) -> str:
    return re.split(r"(?<=[.!?])\s|:\s", comment, maxsplit=1)[0].rstrip(".")


def _examples(group: BindGroup) -> list[str]:
    """設定檔的註解是作者的筆記（「dwindle only」「Requires playerctl」），不是使用者會說的話，
    所以對照表收錄的動作只用表裡的說法；註解只在沒收錄的動作當例句，那時它是唯一的說明。
    （「summon Pod assistant」當例句時，「嗨 Pod」對它的 cosine 0.789，直接採用了這個快捷鍵。）"""
    kind = group.kind
    out: list[str] = []
    in_loop = any(b.in_loop for b in group.binds)
    sentence = _first_sentence(group.comment)
    if not kind.templated and sentence and not in_loop and len(sentence) <= 100 and _ASCII_SENTENCE.match(sentence):
        out.append(sentence)
    if kind.templated:
        for p in (kind.phrase, *kind.synonyms):
            out.append(f"怎麼{p}")
        out += [f"{kind.phrase}的快捷鍵是什麼", f"{kind.phrase}要按什麼"]
    out += kind.requests
    for key in group.keys[:2]:
        if key.isascii():
            out.append(f"按 {key} 會怎樣")
    return list(dict.fromkeys(out))[:10]


def _keywords(group: BindGroup) -> list[str]:
    kind = group.kind
    words = [kind.phrase, *kind.synonyms, *kind.keywords]
    for b in group.binds:
        words += _key_words(b.keys)
        words.append(pretty_keys(b.keys))
        if isinstance(b.action, Call):
            if b.action.func == "hl.dsp.exec_cmd" and isinstance(b.action.args[0], str):
                if prog := program_of(b.action.args[0]):
                    words.append(os.path.basename(prog))
            else:
                words += [p for p in b.action.func.removeprefix("hl.dsp.").split(".") if p]
    return list(dict.fromkeys(w for w in words if len(w) > 1))


def _requires(group: BindGroup) -> list[str]:
    cmds: list[str] = []
    for b in group.binds:
        if isinstance(b.action, Call) and b.action.func == "hl.dsp.exec_cmd" and isinstance(b.action.args[0], str):
            prog = program_of(b.action.args[0])
            if prog and "/" not in prog:
                cmds.append(prog)
    return list(dict.fromkeys(cmds))


def _offer(group: BindGroup) -> Offer | None:
    """只有整組按鍵都對應同一個動作、而且不是滑鼠操作時，才有「現在執行」。"""
    binds = group.binds
    if len(group.actions) != 1 or any(isinstance(b.action, Closure) or b.mouse for b in binds):
        return None
    return Offer(
        label=group.kind.phrase,
        run=Action(argv=["hyprctl", "dispatch", group.actions[0]], risk=group.kind.risk),
        on_request=bool(group.kind.requests) and group.kind.risk == "write",
    )


def _concept(group: BindGroup, where: str) -> str:
    lines = [f"這個快捷鍵寫在 {where} 第 {group.first_line} 行。"]
    if group.comment:
        lines.append(f"設定檔裡的註解：{group.comment}")
    closures = [b for b in group.binds if isinstance(b.action, Closure)]
    for b in closures:
        lines.append(f"這個快捷鍵執行一段 Lua 函式（第 {b.action.first_line}–{b.action.last_line} 行）：\n{b.action.source}")
    if len(group.actions) > 1 and not closures:
        lines.append("各按鍵對應的 Hyprland 動作：")
        lines += [f"- {pretty_keys(b.keys)}：{_action_text(b)}" for b in group.binds[:12]]
        if len(group.binds) > 12:
            lines.append(f"- 其餘 {len(group.binds) - 12} 個按鍵類似")
    return "\n".join(lines)


def to_recipe(group: BindGroup, slug: str, config: Path, generated_at: datetime) -> AnswerRecipe:
    kind, where = group.kind, home_relative(config)
    keys_text = _join_keys(group.keys)
    title = kind.phrase if kind.templated else f"{kind.phrase}（{keys_text}）"
    summary = f"{kind.phrase}的快捷鍵：{keys_text}" if kind.templated else title
    say = [Say(tag="report", text=f"「{kind.phrase}」的快捷鍵是 {{keys}}。")]
    data: dict[str, Any] = {"keys": keys_text, "file": where, "line": group.first_line}
    offer = _offer(group)
    requires = _requires(group) + (["hyprctl"] if offer else [])
    concept = _concept(group, where)
    return AnswerRecipe(
        schema=1,
        kind="answer",
        id=f"{SOURCE_PREFIX}/{slug}",
        title=title,
        summary=summary,
        tags=["keybind", "hyprland"],
        trust="config",
        source=Source(type="hyprland-binds", ref=f"{where}:{group.first_line}", generated_at=generated_at),
        match=Match(examples=_examples(group), keywords=_keywords(group)),
        requires=Requires(cmd=list(dict.fromkeys(requires))),
        answer=AnswerBlock(say=say, data=data, offer=offer),
        explain=Explain(concept=concept, see_also=[f"file:{where}:{group.first_line}"]),
    )


def config_recipe(config: Path, src: str, binds: list[Bind], generated_at: datetime) -> AnswerRecipe | None:
    """「Hyprland 的設定檔在哪」「怎麼改快捷鍵」：設定檔的位置、快捷鍵在第幾行，並從使用者自己的設定檔拿一行當寫法範例。
    2026-12-07 #57：沒有這份時，模型把舊的 hyprland.conf 語法（bind = …）echo >> 進使用者的 Lua 設定檔。"""
    if not binds:
        return None
    where = home_relative(config)
    lines = src.splitlines()
    first, last = min(b.line for b in binds), max(b.line for b in binds)
    single = [b for b in binds if isinstance(b.action, Call) and not b.in_loop and b.line <= len(lines)
              and lines[b.line - 1].strip().endswith(")") and len(lines[b.line - 1].strip()) <= 100]
    example = single[0] if single else None
    say = [Say(tag="report", text="Hyprland 的設定檔是 {file}，快捷鍵寫在第 {first}–{last} 行。")]
    data: dict[str, Any] = {"file": where, "first": first, "last": last}
    if example is not None:
        data |= {"example": lines[example.line - 1].strip(), "example_line": example.line}
        say.append(Say(tag="report", text="寫法和第 {example_line} 行一樣：{example}"))
    say.append(Say(tag="alert", text="這是 Lua 寫法，不是舊的 hyprland.conf（bind = …）；改完存檔後用 hyprctl reload 套用，寫錯時 Hyprland 會在畫面上顯示錯誤。"))
    return AnswerRecipe(
        schema=1,
        kind="answer",
        id=f"{SOURCE_PREFIX}/config",
        title="Hyprland 的設定檔與快捷鍵在哪裡改",
        summary=f"設定檔是 {where}（Lua），快捷鍵在第 {first}–{last} 行；附一行自己設定檔裡的寫法當範例",
        tags=["keybind", "hyprland", "config"],
        trust="config",
        source=Source(type="hyprland-binds", ref=f"{where}:{first}", generated_at=generated_at),
        match=Match(
            examples=["Hyprland 設定檔在哪裡", "我想自己加一個快捷鍵", "怎麼改 Hyprland 的快捷鍵", "快捷鍵寫在哪個檔案", "hyprland.lua 在哪"],
            keywords=["設定檔", "hyprland.lua", "改快捷鍵", "新增快捷鍵", "config", "hl.bind"],
            negative=["截圖的快捷鍵是什麼", "鎖定螢幕的快捷鍵是什麼"],
        ),
        requires=Requires(cmd=["xdg-open"]),
        answer=AnswerBlock(say=say, data=data, offer=Offer(label="用預設的程式打開設定檔", run=Action(argv=["xdg-open", str(config)], risk="read"))),
        explain=Explain(
            concept="Hyprland 0.56 起可以用 Lua 寫設定（hyprland.lua）：快捷鍵是 hl.bind(按鍵, 動作)，動作用 hl.dsp.* 的 dispatcher。\n"
                    "Pod 的快捷鍵回答就是從這個檔案匯入的；改完之後跑一次 pod-dev import hyprland，Pod 才會知道新的快捷鍵。",
            see_also=[f"file:{where}:{first}"],
        ),
    )


def import_hyprland(config: Path = DEFAULT_CONFIG, getenv: Getenv = os.environ.get, hyprctl: list[dict[str, Any]] | None = None) -> Imported:
    config = config.expanduser()
    parsed = parse_binds(config.read_text(encoding="utf-8"), getenv)
    stamp = source_time(config)
    pool = SlugPool()
    recipes = [to_recipe(g, pool.take(g.kind.slug), config, stamp) for g in group_binds(parsed.binds)]
    if (cfg := config_recipe(config, config.read_text(encoding="utf-8"), parsed.binds, stamp)) is not None:
        recipes.append(cfg)
    notes = [f"{config}：解析到 {len(parsed.binds)} 個 bind，合併成 {len(recipes)} 份 recipe"]
    notes += [f"略過：{s}" for s in parsed.skipped]
    if hyprctl is not None:
        notes += compare_with_hyprctl(parsed.binds, hyprctl)
    return Imported(recipes, notes)


def read_hyprctl_binds() -> list[dict[str, Any]] | None:
    try:
        out = subprocess.run(["hyprctl", "binds", "-j"], capture_output=True, text=True, timeout=5, check=True).stdout
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def compare_with_hyprctl(binds: list[Bind], hypr: list[dict[str, Any]]) -> list[str]:
    from collections import Counter

    mine = Counter(modmask(b.keys) for b in binds)
    theirs = Counter((h["modmask"], str(h["key"]).lower()) for h in hypr)
    notes = [f"hyprctl 回報 {len(hypr)} 個 bind，來源解析到 {len(binds)} 個"]
    missed = theirs - mine
    extra = mine - theirs
    notes += [f"hyprctl 有、來源沒解析到：mask={m} key={k}（{n} 個）" for (m, k), n in sorted(missed.items())]
    notes += [f"來源有、hyprctl 沒有：mask={m} key={k}（{n} 個）" for (m, k), n in sorted(extra.items())]
    return notes
