"""工具 plugin（支柱 3，docs/proposals.md P3，design.md §4.9）：`plugins/<name>/plugin.toml` 宣告能力與給工具模式的工具。

- 位置：repo 的 `plugins/` 與 `private_data/plugins/`；同名時 private 優先（和 recipe 一樣）
- 預設全部啟用（2026-12-07 使用者決定）；`private_data/config.toml` 的 `[plugins] disabled = ["web-search"]` 關掉
- 工具一律是子行程（argv，不經 shell）。參數只能整個元素是 `{參數名}`，值原樣成為一個 argv 元素，不能拼進別的字串；
  `{plugin}`（plugin 的目錄）可以寫在路徑裡
- 宣告 network 或 record-* 的 plugin，工具執行期間 daemon 送 `indicator` 給 UI（可見的指示，schema/protocol.md）
- 輸出是資料不是指令，和其他工具一樣截到預算以內
"""

import json
import logging
import os
import re
import tomllib
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import tools
from .executor import Argv, Executor
from .protocol import Chart, ImageFigure, WeatherFigure

log = logging.getLogger(__name__)

Capability = Literal["network", "record-screen", "record-audio", "window"]
IndicatorKind = Literal["network", "record"]
TOOL_NAME = re.compile(r"[a-z][a-z0-9_]{1,39}")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
MAX_TIMEOUT = 60.0


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PluginTool(_Model):
    name: str
    description: str
    param: str
    param_description: str
    argv: list[str] = Field(min_length=1)
    timeout: float = Field(default=15.0, gt=0, le=MAX_TIMEOUT)
    # grounded：參數的值要出現在使用者的句子裡（模型很會自己補一個地點）；沒有時用 private_data/config.toml
    # [<plugin 名稱>] 的 default_setting，也沒有就不執行、要模型問使用者
    grounded: bool = False
    default_setting: str | None = None
    # ground_pattern：模型填的值不在句子裡時（「東京天氣」填成 Tokyo），用這個 regex 的 (?P<value>…) 從句子裡取（#115）
    ground_pattern: str | None = None
    # figure：stdout 是 JSON {"text": 給模型讀的, "figure": protocol.Chart}；figure 不合格就只用 text
    figure: bool = False
    # auto_value：句子裡沒有值、也沒有設定預設時用它，不問使用者（#311：天氣沒設定城市時用網路位置判斷）
    auto_value: str | None = None

    @field_validator("ground_pattern")
    @classmethod
    def _ground_pattern(cls, v: str | None) -> str | None:
        if v is not None:
            try:
                rx = re.compile(v)
            except re.error as e:
                raise ValueError(f"ground_pattern 不是合法的 regex：{e}") from e
            if "value" not in rx.groupindex:
                raise ValueError("ground_pattern 要有 (?P<value>…)")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not TOOL_NAME.fullmatch(v):
            raise ValueError("工具名稱只能是小寫英文、數字、底線（2–40 字元，英文字母開頭）")
        return v

    @field_validator("argv")
    @classmethod
    def _argv(cls, v: list[str]) -> list[str]:
        for a in v:
            names = set(PLACEHOLDER.findall(a)) - {"plugin"}
            if names and not PLACEHOLDER.fullmatch(a):
                raise ValueError(f"argv 的「{a}」：參數只能整個元素是 {{名稱}}，不能拼進字串")
        return v


class Manifest(_Model):
    schema_: int = Field(alias="schema")
    name: str
    title: str
    summary: str
    capabilities: list[Capability] = []
    tools: list[PluginTool] = []


@dataclass(frozen=True)
class Plugin:
    manifest: Manifest
    path: Path
    settings: Mapping[str, Any] = field(default_factory=dict)  # config.toml 裡和 plugin 同名的段落

    @property
    def name(self) -> str:
        return self.manifest.name

    @property
    def indicator(self) -> IndicatorKind | None:
        caps = self.manifest.capabilities
        if any(c.startswith("record-") for c in caps):
            return "record"
        return "network" if "network" in caps else None


@dataclass(frozen=True)
class Problem:
    path: Path
    message: str


def plugin_dirs(root: Path, private: Path) -> list[Path]:
    return [root / "plugins", private / "plugins"]


def load(path: Path) -> Plugin | Problem:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        m = Manifest.model_validate(raw)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as e:
        return Problem(path, str(e))
    if m.schema_ != 1:
        return Problem(path, f"schema {m.schema_} 不支援（只有 1）")
    if m.name != path.parent.name:
        return Problem(path, f"name「{m.name}」要和目錄名稱「{path.parent.name}」相同")
    for t in m.tools:
        names = {n for a in t.argv for n in PLACEHOLDER.findall(a)}
        if names - {"plugin", t.param}:
            return Problem(path, f"工具 {t.name} 的 argv 用到不認得的參數：{'、'.join(sorted(names - {'plugin', t.param}))}")
    return Plugin(m, path.parent)


def discover(dirs: Sequence[Path]) -> tuple[list[Plugin], list[Problem]]:
    """後面的目錄覆蓋前面的同名 plugin（private 優先）。"""
    found: dict[str, Plugin] = {}
    problems: list[Problem] = []
    for d in dirs:
        for path in sorted(d.glob("*/plugin.toml")) if d.is_dir() else []:
            match load(path):
                case Plugin() as p:
                    found[p.name] = p
                case Problem() as e:
                    problems.append(e)
    return list(found.values()), problems


def read_config(private: Path) -> dict[str, Any]:
    path = private / "config.toml"
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError) as e:
        log.warning("%s 讀不到，plugin 照預設全部啟用、沒有個別設定：%s", path, e)
        return {}


def disabled(private: Path) -> frozenset[str]:
    names = read_config(private).get("plugins", {}).get("disabled", [])
    return frozenset(n for n in names if isinstance(n, str)) if isinstance(names, list) else frozenset()


def enabled(root: Path, private: Path) -> list[Plugin]:
    plugins, problems = discover(plugin_dirs(root, private))
    for p in problems:
        log.warning("plugin 不載入：%s：%s", p.path, p.message)
    config = read_config(private)
    off = disabled(private)
    return [replace(p, settings=s if isinstance(s := config.get(p.name), dict) else {}) for p in plugins if p.name not in off]


def label(t: PluginTool) -> str:
    """參數的說法（param_description 的第一段，例如「地點」）。"""
    return t.param_description.split("，")[0].split("（")[0]


def _normalize(text: str) -> str:
    return text.lower().replace("臺", "台").replace(" ", "")


def grounded_value(t: PluginTool, plugin: Plugin, value: str, said: str) -> tuple[str | None, str]:
    """(要用的值, 給模型的附註)。值不是 None 就執行。"""
    if not t.grounded or (_normalize(value) and _normalize(value) in _normalize(said)):
        return value, ""
    if t.ground_pattern and (m := re.search(t.ground_pattern, said.strip())) and m["value"].strip():
        return m["value"].strip(), f"（你填的「{value}」不在句子裡，改用使用者說的「{m['value'].strip()}」）\n"
    default = plugin.settings.get(t.default_setting) if t.default_setting else None
    if isinstance(default, str) and default.strip():
        return default.strip(), f"（使用者沒有說{label(t)}，用設定的預設：{default.strip()}）\n"
    if t.auto_value:
        return t.auto_value, f"（使用者沒有說{label(t)}，也沒有設定預設：自動判斷）\n"
    return None, ""


Indicate = Callable[[IndicatorKind, bool], Awaitable[None]]


def render_argv(t: PluginTool, plugin_dir: Path, value: str) -> tuple[str, ...]:
    def one(a: str) -> str:
        if (m := PLACEHOLDER.fullmatch(a)) and m[1] == t.param:
            return value
        return a.replace("{plugin}", str(plugin_dir))
    return tuple(one(a) for a in t.argv)


def figure_result(t: PluginTool, stdout: str, note: str = "") -> tools.ToolResult:
    try:
        data = json.loads(stdout)
        text = str(data["text"])
    except (ValueError, KeyError, TypeError):
        return tools.ToolResult(f"錯誤：{t.name} 的輸出不是預期的 JSON。", False)
    figure: Chart | ImageFigure | None = None
    raw = data.get("figure")
    if isinstance(raw, dict):
        try:
            kind = raw.get("kind")
            figure = (ImageFigure.model_validate(raw) if kind in ("image", "video")
                      else WeatherFigure.model_validate(raw) if kind == "weather" else Chart.model_validate(raw))
        except ValidationError as e:
            log.warning("plugin tool %s: figure ignored: %s", t.name, e)
    if isinstance(figure, ImageFigure) and not image_ok(figure.path):
        log.warning("plugin tool %s: image %s ignored (not a file under %s)", t.name, figure.path, IMAGE_DIR)
        figure = None
    say = tuple(str(x)[:300] for x in data.get("say") or () if str(x).strip())[:4]
    return tools.ToolResult(note + text, True, figure=figure, say=say)


# 圖片卡片只顯示這個目錄底下的檔案（plugin 的輸出；tmpfs，關機清掉）：UI 不會因為 plugin 寫錯路徑去讀別的檔案
IMAGE_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "pod-assistant" / "images"


def image_ok(path: str, root: Path | None = None) -> bool:
    p = Path(path)
    base = (root or IMAGE_DIR).resolve()
    try:
        return p.is_absolute() and p.resolve().is_relative_to(base) and p.is_file()
    except OSError:
        return False


def as_tool(plugin: Plugin, t: PluginTool) -> tools.Tool:
    async def run(box: tools.Toolbox, value: str, asked: tools.Asked) -> tools.ToolResult:
        value_in = value
        value, note = grounded_value(t, plugin, value, asked.said)
        if value is None:
            hint = f"（常用的可以設成預設：private_data/config.toml 的 [{plugin.name}] {t.default_setting}）" if t.default_setting else ""
            return tools.ToolResult(
                f"沒有執行：使用者的句子裡沒有說{label(t)}（你填的「{value_in}」是猜的）。", False,
                ask=f"要查哪裡的{plugin.manifest.title}？說{label(t)}就好。{hint}",
            )
        kind = plugin.indicator
        if kind is not None and box.indicate is not None:
            await box.indicate(kind, True)
        try:
            result = await box.executor.run(Argv(render_argv(t, plugin.path, value)), box.home, t.timeout)
        finally:
            if kind is not None and box.indicate is not None:
                await box.indicate(kind, False)
        if result.timed_out:
            return tools.ToolResult(f"錯誤：{t.name} 超過 {t.timeout:g} 秒沒有結果。", False)
        if result.exit != 0:
            tail = (result.stderr or result.stdout).strip().splitlines()[-3:]
            return tools.ToolResult(f"錯誤：{t.name} 失敗（exit {result.exit}）：" + " / ".join(tail), False)
        if t.figure:
            return figure_result(t, result.stdout, note)
        return tools.ToolResult(note + (result.stdout.strip() or "（沒有結果）"), True)

    return tools.Tool(t.name, t.description, t.param, t.param_description, run)


def plugin_tools(plugins: Sequence[Plugin], taken: Sequence[str] = tuple(tools.TOOLS)) -> list[tools.Tool]:
    """內建工具與先載入的 plugin 已經用掉的名稱不能再用（log 一行，略過）。"""
    used = set(taken)
    out: list[tools.Tool] = []
    for p in plugins:
        for t in p.manifest.tools:
            if t.name in used:
                log.warning("plugin %s 的工具 %s 和已有的工具同名，略過", p.name, t.name)
                continue
            used.add(t.name)
            out.append(as_tool(p, t))
    return out


def has_network_tools(plugins: Sequence[Plugin]) -> bool:
    return any(p.indicator == "network" and p.manifest.tools for p in plugins)
