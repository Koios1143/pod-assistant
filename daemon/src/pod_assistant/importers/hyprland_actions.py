"""Hyprland 動作的對照表：Lua dispatcher 或 exec_cmd 的指令 → 中文說法、風險、關鍵字。

新增一種動作只需要在表裡加一列；沒收錄的動作一律當成 system 風險並用通用說法，
這樣不會把不認得的東西誤報成安全的。
"""

import os
from dataclasses import dataclass
from typing import Any

from .emit import slugify
from ..recipe import RiskLevel
from .lua import Call, LuaTable
from .shellcmd import program_of, words_of

ANY = object()


@dataclass(frozen=True)
class ActionKind:
    slug: str
    phrase: str
    risk: RiskLevel
    keywords: tuple[str, ...] = ()
    synonyms: tuple[str, ...] = ()
    templated: bool = True
    # 直接要它做的口語說法（「大聲一點」）：例句原本都是「怎麼調高音量」這種問法，口語的要求配不上（2026-12-07 #46）
    requests: tuple[str, ...] = ()


@dataclass(frozen=True)
class DspRule:
    dispatcher: str
    conds: tuple[tuple[str, Any], ...]
    kind: ActionKind

    def specificity(self, call: Call) -> int:
        if call.func != self.dispatcher:
            return -1
        args = dispatcher_args(call)
        for name, want in self.conds:
            if name not in args or (want is not ANY and args[name] != want):
                return -1
        return len(self.conds)


@dataclass(frozen=True)
class ExecRule:
    words: frozenset[str]
    kind: ActionKind

    def specificity(self, words: frozenset[str]) -> int:
        return len(self.words) if self.words <= words else -1


def dispatcher_args(call: Call) -> dict[str, Any]:
    """具名參數照名字取；位置參數叫 _0、_1。"""
    out: dict[str, Any] = {}
    for i, arg in enumerate(call.args):
        if isinstance(arg, LuaTable):
            out.update(arg.named())
            out.update({f"_{j}": v for j, v in enumerate(arg.positional())})
        else:
            out[f"_{i}"] = arg
    return out


def _k(
    slug: str, phrase: str, risk: RiskLevel, keywords: tuple[str, ...] = (), synonyms: tuple[str, ...] = (), requests: tuple[str, ...] = (),
) -> ActionKind:
    return ActionKind(slug, phrase, risk, keywords, synonyms, requests=requests)


def _dsp(dispatcher: str, kind: ActionKind, **conds: Any) -> DspRule:
    return DspRule(dispatcher, tuple(conds.items()), kind)


DSP_RULES: tuple[DspRule, ...] = (
    _dsp("hl.dsp.window.close", _k("window-close", "關閉目前視窗", "write", ("視窗", "close", "kill"), ("關視窗",))),
    _dsp("hl.dsp.window.float", _k("window-float", "切換視窗的浮動模式", "write", ("浮動", "float", "懸浮"))),
    _dsp("hl.dsp.window.pseudo", _k("window-pseudo", "切換視窗的偽平鋪（pseudo）", "write", ("pseudo", "偽平鋪"))),
    _dsp("hl.dsp.layout", _k("layout-togglesplit", "切換分割方向（橫向或直向）", "write", ("togglesplit", "dwindle", "分割")), _0="togglesplit"),
    _dsp("hl.dsp.layout", _k("layout-swapsplit", "交換分割中的兩個視窗", "write", ("swapsplit", "dwindle", "分割")), _0="swapsplit"),
    _dsp("hl.dsp.window.swap", _k("window-swap", "與相鄰的視窗交換位置", "write", ("swap", "交換視窗", "方向鍵"))),
    _dsp("hl.dsp.window.fullscreen", _k("window-maximize", "將視窗最大化", "write", ("最大化", "maximize", "fullscreen")), mode=1),
    _dsp("hl.dsp.window.fullscreen", _k("window-fullscreen", "將視窗全螢幕", "write", ("全螢幕", "fullscreen")), mode=0),
    _dsp("hl.dsp.focus", _k("focus-window", "移動焦點到相鄰的視窗", "read", ("focus", "焦點", "方向鍵")), direction=ANY),
    _dsp("hl.dsp.focus", _k("workspace-next", "切換到下一個工作區", "read", ("workspace", "工作區", "滾輪")), workspace="e+1"),
    _dsp("hl.dsp.focus", _k("workspace-prev", "切換到上一個工作區", "read", ("workspace", "工作區", "滾輪")), workspace="e-1"),
    _dsp("hl.dsp.focus", _k("switch-workspace", "切換到指定的工作區", "read", ("workspace", "工作區", "桌面")), workspace=ANY),
    _dsp(
        "hl.dsp.window.move",
        _k("move-to-special-workspace", "把視窗移到暫存工作區（special）", "write", ("special", "scratchpad", "暫存工作區", "工作區")),
        workspace="special:magic",
    ),
    _dsp("hl.dsp.window.move", _k("move-to-workspace", "把視窗移到指定的工作區", "write", ("workspace", "工作區", "桌面", "移動視窗")), workspace=ANY),
    _dsp("hl.dsp.workspace.toggle_special", _k("toggle-special-workspace", "顯示或隱藏暫存工作區", "write", ("special", "scratchpad", "暫存工作區"))),
    _dsp("hl.dsp.window.drag", _k("window-drag", "用滑鼠拖曳移動視窗", "write", ("拖曳", "drag", "滑鼠"))),
    _dsp("hl.dsp.window.resize", _k("window-resize-mouse", "用滑鼠拖曳調整視窗大小", "write", ("拖曳", "resize", "滑鼠", "調整大小"))),
    _dsp("hl.dsp.window.resize", _k("window-resize-step", "以固定幅度調整視窗大小", "write", ("resize", "調整大小", "方向鍵")), x=ANY),
    _dsp("hl.dsp.exit", _k("exit-hyprland", "登出 Hyprland（結束桌面環境）", "system", ("exit", "登出", "logout"))),
)


def _e(words: str, kind: ActionKind) -> ExecRule:
    return ExecRule(frozenset(words.split()), kind)


EXEC_RULES: tuple[ExecRule, ...] = (
    _e("grimblast area", _k("screenshot-area", "區域截圖", "write", ("截圖", "screenshot", "grimblast", "螢幕擷取"), ("截圖",))),
    _e("grimblast screen", _k("screenshot-screen", "截取整個螢幕", "write", ("截圖", "screenshot", "grimblast", "整個螢幕"))),
    _e("grimblast active", _k("screenshot-window", "截取目前的視窗", "write", ("截圖", "screenshot", "grimblast", "視窗"))),
    _e("flameshot gui", _k("screenshot-flameshot", "用 Flameshot 截圖並標註", "write", ("截圖", "screenshot", "flameshot", "標註"))),
    _e("hyprpicker", _k("color-picker", "吸取螢幕上的顏色", "write", ("顏色", "color", "picker", "hyprpicker", "色碼"))),
    _e("lock.sh", _k("lock", "鎖定螢幕", "system", ("鎖定", "lock", "鎖屏", "螢幕鎖"), ("鎖屏",), ("我要離開一下，先鎖起來", "離開座位前鎖定電腦"))),
    _e("kitty", _k("open-terminal", "開啟終端機", "write", ("kitty", "終端機", "terminal"))),
    _e("dolphin", _k("open-file-manager", "開啟檔案管理員", "write", ("dolphin", "檔案管理員", "file manager"))),
    _e("qs nier-launcher toggle", _k("app-launcher", "開啟應用程式啟動器", "write", ("launcher", "啟動器", "nier-launcher"))),
    _e("qs nier-launcher calc", _k("launcher-calculator", "開啟啟動器的計算機", "write", ("計算機", "calc", "launcher"))),
    _e("qs nierbar musicEffect", _k("toggle-music-effect", "切換狀態列的音樂特效", "write", ("音樂", "music", "nierbar", "特效"))),
    _e("qs ipc pod summon", _k("pod-summon", "叫出 Pod 對話框", "write", ("Pod", "叫出", "summon", "助理", "對話框"), ("叫出 Pod",))),
    _e("qs nier-clipboard", _k("clipboard-history", "開啟剪貼簿歷史", "write", ("剪貼簿", "clipboard", "歷史"))),
    _e("quickshell powermenu", _k("power-menu", "開啟電源選單", "system", ("電源", "power", "關機", "重新開機", "powermenu"))),
    _e("wpctl set-volume 5%+", _k("volume-up", "調高音量", "write", ("音量", "volume", "wpctl", "大聲"), requests=("大聲一點", "音量開大一點", "聽不太到，聲音大一點"))),
    _e("wpctl set-volume 5%-", _k("volume-down", "調低音量", "write", ("音量", "volume", "wpctl", "小聲"), requests=("小聲一點", "音量轉小一點", "太吵了，聲音小一點"))),
    _e("wpctl set-mute @DEFAULT_AUDIO_SINK@", _k("volume-mute", "靜音或取消靜音", "write", ("靜音", "mute", "音量", "wpctl"), requests=("靜音", "先把聲音關掉"))),
    _e("wpctl set-mute @DEFAULT_AUDIO_SOURCE@", _k("mic-mute", "麥克風靜音或取消靜音", "write", ("麥克風", "mic", "mute", "靜音", "wpctl"), requests=("麥克風關掉", "把麥克風靜音"))),
    _e("brightnessctl 5%+", _k("brightness-up", "調高螢幕亮度", "write", ("亮度", "brightness", "brightnessctl", "調亮"), requests=("螢幕亮一點", "太暗了看不清楚"))),
    _e("brightnessctl 5%-", _k("brightness-down", "調低螢幕亮度", "write", ("亮度", "brightness", "brightnessctl", "調暗"), requests=("亮度降低一點", "螢幕太刺眼了"))),
    _e("playerctl next", _k("media-next", "播放下一首", "write", ("下一首", "playerctl", "媒體", "next"), requests=("下一首", "換下一首歌"))),
    _e("playerctl previous", _k("media-previous", "播放上一首", "write", ("上一首", "playerctl", "媒體", "previous"), requests=("上一首", "回到上一首歌"))),
    _e("playerctl play-pause", _k("media-play-pause", "播放或暫停音樂", "write", ("播放", "暫停", "playerctl", "媒體", "play-pause"), requests=("暫停音樂", "繼續播放"))),
    _e("hyprctl keyword monitor disable", _k("monitor-disable", "停用螢幕輸出（闔上筆電螢幕時）", "system", ("螢幕", "monitor", "闔上", "lid", "筆電蓋"))),
    _e("hyprctl keyword monitor", _k("monitor-set", "設定螢幕的模式與位置（掀開筆電螢幕時）", "system", ("螢幕", "monitor", "掀開", "lid", "筆電蓋"))),
    _e("hyprshutdown", _k("exit-hyprland", "登出 Hyprland（結束桌面環境）", "system", ("exit", "登出", "logout", "hyprshutdown", "關機"))),
    _e("DAMX", _k("predator-sense", "開啟 DAMX（Acer Predator 控制中心）", "system", ("DAMX", "Predator", "Acer"))),
)

def exec_token_set(command: str) -> frozenset[str]:
    """指令裡的每個字，路徑拆成各段、逗號拆開，讓規則可以比對 lock.sh、powermenu、disable 這類部分。"""
    tokens: set[str] = set()
    for word in words_of(command):
        tokens.add(word)
        if "/" in word:
            tokens.update(p for p in word.split("/") if p)
        if "," in word:
            tokens.update(p for p in word.split(",") if p)
    return frozenset(tokens)


def classify_dispatcher(call: Call) -> ActionKind:
    best, score = None, -1
    for rule in DSP_RULES:
        s = rule.specificity(call)
        if s > score:
            best, score = rule.kind, s
    if best is not None:
        return best
    name = call.func.removeprefix("hl.dsp.")
    return ActionKind(
        slugify(name.replace(".", "-")) or "action",
        f"執行 Hyprland 動作 {name}",
        "system",
        tuple(p for p in name.split(".") if p),
        templated=False,
    )


def classify_exec(command: str) -> ActionKind:
    words = exec_token_set(command)
    best, score = None, -1
    for rule in EXEC_RULES:
        s = rule.specificity(words)
        if s > score:
            best, score = rule.kind, s
    if best is not None:
        return best
    prog = program_of(command) or "command"
    plain = [w for w in words_of(command) if not w.startswith("-") and "/" not in w]
    return ActionKind(
        slugify("-".join(plain[:4])) or "command",
        f"執行 {os.path.basename(prog)}",
        "system",
        (os.path.basename(prog),),
        templated=False,
    )
