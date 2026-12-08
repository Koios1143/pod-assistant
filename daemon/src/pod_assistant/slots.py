"""Slot 填值（§3）。

順序：句子 → `from` 的情境來源 → `default` → `ask`。
句子這一步：router 交給小模型判斷時，模型會一起抽 slot，值經過 `accept`（同使用者回答的檢查）才採用；
其餘只做便宜、確定的抽取：存在的路徑（或符合 glob）、唯一的 int slot 配上句子裡唯一的整數、
句子裡逐字出現的 enum 選項。抽不到的就交給 ask。
"""

import fnmatch
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .recipe import BoolSlot, EnumSlot, FloatSlot, IntSlot, PathSlot, Scalar, Slot, StringSlot
from .template import Unbound, render_text

Values = dict[str, Scalar]
Context = Mapping[str, Any]


@dataclass(frozen=True)
class Invalid:
    message: str


@dataclass(frozen=True)
class Filled:
    values: Values


@dataclass(frozen=True)
class Need:
    name: str
    slot: Slot


@dataclass(frozen=True)
class Unfillable:
    name: str


Completion = Filled | Need | Unfillable


def base_dir(context: Context) -> Path:
    """相對路徑以前景終端機的 cwd 為準；沒有情境時用家目錄。"""
    cwd = context.get("window.cwd")
    if isinstance(cwd, str) and Path(cwd).is_dir():
        return Path(cwd)
    return Path.home()


_QUOTES = "\"'`「」『』"


def as_path(raw: str, base: Path) -> Path:
    p = Path(os.path.expanduser(raw.strip().strip(_QUOTES)))
    return Path(os.path.normpath(p if p.is_absolute() else base / p))


_TRUE = {"true", "yes", "y", "1", "是", "對", "要", "好"}
_FALSE = {"false", "no", "n", "0", "否", "不", "不要", "不用"}


def mentioned_choices(choices: Sequence[str], text: str) -> list[str]:
    """句子裡提到的選項；包含在另一個也提到的選項裡的不算（#318：「改成 1.25」同時含 1 和 1.25）。"""
    found = [c for c in choices if c.lower() in text.lower()]
    return [c for c in found if not any(c != o and c.lower() in o.lower() for o in found)]


def parse_value(slot: Slot, raw: str, base: Path) -> Scalar | Invalid:
    text = raw.strip()
    if not text:
        return Invalid("沒有收到值")
    match slot:
        case PathSlot(glob=glob, default=default):
            word = text.strip(_QUOTES).removesuffix("資料夾").removesuffix("目錄").removesuffix("的")
            path = xdg_dir(word) if word in _XDG_NAMES else as_path(text, base)
            if glob is None:
                # 輸入檔（沒有 default 樣板；輸出檔才有）要存在：句子、使用者的回答、判斷抽出的值都一樣
                # （2026-12-07 #51、#53：「這個」被當成檔名、打錯的檔名照收，到執行時才失敗）
                if default is None and not _exists(str(path)):
                    return Invalid(f"找不到 {str(path)[:200]}")
                return str(path)
            try:
                found = path.exists()
            except OSError:  # 名稱太長、含 NUL 等：不是能開的路徑
                found = False
            if not found:
                return Invalid(f"找不到 {str(path)[:200]}")
            if not fnmatch.fnmatch(path.name, glob):
                return Invalid(f"{path.name} 不符合 {glob}")
            return str(path)
        case StringSlot(pattern=str(pattern)) if re.fullmatch(pattern, text) is None:
            return Invalid(f"「{text[:40]}」不像{slot.pattern_hint or '這裡要的值'}")
        case StringSlot():
            return text
        case IntSlot():
            try:
                return int(text)
            except ValueError:
                if (n := cjk_int(text.strip().removeprefix("百分之").rstrip("%％趴"))) is not None:
                    return n
                return Invalid(f"「{text}」不是整數")
        case FloatSlot():
            try:
                return float(text)
            except ValueError:
                return Invalid(f"「{text}」不是數字")
        case BoolSlot():
            if text.lower() in _TRUE:
                return True
            if text.lower() in _FALSE:
                return False
            return Invalid("請回答 是 或 否")
        case EnumSlot(choices=None):
            return text  # choices_cmd 的選項只是建議（例如掃不到的 SSID 也要能回答）
        case EnumSlot(choices=choices):
            for c in choices:
                if c.lower() == text.lower():
                    return c
            # 回答裡剛好提到一個選項（「開飛航模式」→ 開、「pdf 檔」→ pdf，#220）；提到兩個以上就不猜
            mentioned = mentioned_choices(choices, text)
            if len(mentioned) == 1 and len(text) <= 20:
                return mentioned[0]
            return Invalid(f"只能是 {'、'.join(choices)}")


_SPLIT = re.compile(r"[\s，。、！？；：「」『』（）()]+")
_INT = re.compile(r"(?<![A-Za-z0-9_.\-/])\d+(?![A-Za-z0-9_./])")


_LATIN_TOKEN = re.compile(r"[A-Za-z0-9@._+-]*[A-Za-z][A-Za-z0-9@._+-]*")
_BARE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")


# 中文說的使用者資料夾（「下載資料夾」「文件的目錄」）→ XDG user dirs（~/.config/user-dirs.dirs，沒設就用英文預設）。
# 要帶「資料夾／目錄」才算：「下載」「桌面」單獨出現常是動詞或 Hyprland 的工作區（2026-12-08 #216）
_XDG_NAMES = {"下載": ("DOWNLOAD", "Downloads"), "文件": ("DOCUMENTS", "Documents"), "圖片": ("PICTURES", "Pictures"),
              "照片": ("PICTURES", "Pictures"), "音樂": ("MUSIC", "Music"), "影片": ("VIDEOS", "Videos"),
              "桌面": ("DESKTOP", "Desktop"), "範本": ("TEMPLATES", "Templates")}
_XDG_WORD = re.compile(rf"({'|'.join(_XDG_NAMES)})的?(?:資料夾|目錄|檔案夾)")


def xdg_dir(word: str) -> Path:
    key, fallback = _XDG_NAMES[word]
    try:
        text = (Path.home() / ".config/user-dirs.dirs").read_text()
    except OSError:
        text = ""
    m = re.search(rf'^XDG_{key}_DIR="([^"]+)"', text, re.MULTILINE)
    raw = m.group(1).replace("$HOME", str(Path.home())) if m else str(Path.home() / fallback)
    return Path(raw)


def named_dirs(text: str) -> list[Path]:
    """句子裡用中文說的使用者資料夾，存在的才算。"""
    return list(dict.fromkeys(p for w in _XDG_WORD.findall(text) if (p := xdg_dir(w)).is_dir()))


def _path_like(token: str) -> bool:
    return any(ch in token for ch in "/.~")


_DIGIT = re.compile(r"[0-9０-９]")
_CJK_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
# 句子裡的中文數字只在「到／成／為／是」後面才算（「調到三十」「設成一半」）；「調暗一點」的「一」不是數字（2026-12-07 #68）
_CJK_AFTER_VERB = re.compile(r"(?:到|成|為|是)\s*(?:第|工作區|桌面)?\s*(?:百分之)?(?P<n>一半|[零〇一二兩三四五六七八九十百]+)(?:%|％|趴)?(?![零〇一二兩三四五六七八九十百點下些])")


def cjk_int(text: str) -> int | None:
    """「三十」→ 30、「一百」→ 100、「十五」→ 15、「一半」→ 50；不是就 None。只處理 0–999。"""
    if text == "一半":
        return 50
    if not text or any(c not in _CJK_DIGITS and c not in "十百" for c in text):
        return None
    total, cur = 0, None
    for c in text:
        if c == "百":
            total += (1 if cur is None else cur) * 100
            cur = None
        elif c == "十":
            total += (1 if cur is None else cur) * 10
            cur = None
        else:
            if cur is not None:
                return None  # 「三三」這種
            cur = _CJK_DIGITS[c]
    return total + (cur or 0)
_CJK_NUMBER = re.compile(r"[零〇一二兩三四五六七八九十百千萬]+")  # 只有整句都是中文數字才算：「一個」「一下」不是數字


def could_be_answer(slot: Slot, text: str, base: Path) -> bool:
    """等 slot 時收到的一句話，有沒有可能是這個 slot 的值（打錯的也算）。

    只對「一眼就看得出不是」的型別說否：path 的回答裡沒有任何像路徑的詞（沒有 / . ~），也沒有在 base 或家目錄底下存在的名字
    （「Downloads」「桌面」），int／float 的回答裡沒有任何阿拉伯數字，也不是整句中文數字。其餘（enum、bool、string）一律當成回答，答錯就再問。"""
    tokens = [t.strip(_QUOTES) for t in _SPLIT.split(text) if t.strip(_QUOTES)]
    match slot:
        case PathSlot():
            return bool(named_dirs(text)) or any(_path_like(t) or _exists_under(t, (base, Path.home())) for t in tokens)
        case IntSlot() | FloatSlot():
            return _DIGIT.search(text) is not None or _CJK_NUMBER.fullmatch(text.strip()) is not None
        case _:
            return True


def _exists_under(name: str, bases: Sequence[Path]) -> bool:
    try:
        return any((b / name).exists() for b in bases)
    except OSError:  # 名稱太長之類
        return False


def from_sentence(slots: Mapping[str, Slot], text: str, context: Context) -> Values:
    base = base_dir(context)
    tokens = [t.strip(_QUOTES) for t in _SPLIT.split(text) if t.strip(_QUOTES)]
    # 像路徑的詞（有 / . ~），或在目前的資料夾底下真的存在的英文名稱（「幫我把 Downloads 資料夾壓縮起來」，2026-12-07 #53）
    found = {str(as_path(t, base)): t for t in tokens if (_path_like(t) or _BARE_NAME.fullmatch(t)) and _exists(str(as_path(t, base)))}
    for p in named_dirs(text):
        found.setdefault(str(p), p.name)
    existing = list(found)
    out: Values = {}

    path_slots = {n: s for n, s in slots.items() if isinstance(s, PathSlot)}
    # 輸出檔（default 是引用別的 slot 的樣板）不從句子撿現有的檔案；沒有 glob 的輸入 slot 只有一個時才填。
    # 只寫 default = "~" 這種的仍是輸入（#185：make-dir 的 parent，「在 Downloads 裡開一個 notes 資料夾」）
    inputs = {n: s for n, s in path_slots.items() if s.default is None or "{" not in s.default}
    for name, slot in path_slots.items():
        if slot.glob is not None:
            hits = [p for p in existing if fnmatch.fnmatch(Path(p).name, slot.glob)]
        else:
            hits = existing if name in inputs and len(inputs) == 1 else []
        if len(hits) == 1:
            out[name] = hits[0]

    int_slots = [n for n, s in slots.items() if isinstance(s, IntSlot)]
    numbers = _INT.findall(" ".join(t for t in tokens if not _path_like(t)))
    if len(int_slots) == 1 and len(numbers) == 1:
        out[int_slots[0]] = int(numbers[0])
    elif len(int_slots) == 1 and not numbers and len(cjk := _CJK_AFTER_VERB.findall(text)) == 1 and (n := cjk_int(cjk[0])) is not None:
        out[int_slots[0]] = n

    lowered = text.lower()
    for name, slot in slots.items():
        if isinstance(slot, EnumSlot) and slot.choices:
            mentioned = mentioned_choices(slot.choices, lowered)
            if len(mentioned) == 1:
                out[name] = mentioned[0]
    taken = {str(v).lower() for n, v in out.items() if isinstance(slots[n], EnumSlot)}
    taken |= {found[str(v)].lower() for n, v in out.items() if isinstance(slots[n], PathSlot) and str(v) in found}

    # 有 pattern 的 string slot：句子裡唯一符合的英文詞（「有沒有裝 ffmpeg」→ package=ffmpeg，#75）；
    # 已經是 enum 選項的詞不算（「幫我找叫 report 的 pdf」→ term=report、kind=pdf，#168）
    for name, slot in slots.items():
        if isinstance(slot, StringSlot) and slot.pattern and name not in out:
            # 空白分開的整段也試（#240：網址有 : / ? =，_LATIN_TOKEN 會切斷）
            words = _LATIN_TOKEN.findall(text) + [w.strip(_QUOTES) for w in text.split() if w.isascii()]
            hits = list(dict.fromkeys(
                t for t in words if t and re.fullmatch(slot.pattern, t) and t.lower() not in taken
            ))
            if len(hits) == 1:
                out[name] = hits[0]
    return out


def from_context(slot: Slot, context: Context) -> Scalar | None:
    base = base_dir(context)
    for source in slot.from_:
        if source == "window.cwd_pick":
            glob = getattr(slot, "glob", None)
            cwd = context.get("window.cwd")
            if glob and isinstance(cwd, str) and Path(cwd).is_dir():
                picks = [p for p in Path(cwd).glob(glob) if p.is_file()]
                if len(picks) == 1:
                    return str(picks[0])
            continue
        raw = context.get(source)
        if isinstance(raw, str) and raw:
            value = parse_value(slot, raw, base)
            if not isinstance(value, Invalid):
                return value
    return None


def user_words(query: str, context: Context) -> list[str]:
    """使用者實際說出或給出的字：句子，以及情境裡的字串值（選取的檔案、剪貼簿……）。"""
    return [query, *(v for v in context.values() if isinstance(v, str))]


def _free_text(slot: Slot) -> bool:
    """值沒有固定集合可以檢查的 slot：模型只能從使用者的字裡拿，不能自己編。"""
    return isinstance(slot, (PathSlot, StringSlot)) or (isinstance(slot, EnumSlot) and not slot.choices)


def _numbers_in(words: Sequence[str]) -> set[int]:
    """句子與情境裡出現的數字：阿拉伯數字、中文數字（「三十」「一半」）。"""
    found: set[int] = set()
    for w in words:
        found |= {int(n) for n in re.findall(r"\d+", w)}
        found |= {n for run in re.findall(r"一半|[零〇一二兩三四五六七八九十百]+", w) if (n := cjk_int(run)) is not None}
    return found


# 「tar.gz 怎麼解壓縮」→ 判斷把 targz_file 填成「tar.gz」（#194）：只是格式名稱、沒有主檔名的值不是檔名
_FORMAT_ONLY = re.compile(r"\.?(?:tar\.(?:gz|xz|bz2|zst)|tgz|zip|7z|rar|gz|xz|pdf|png|jpe?g|gif|webp|svg|mp4|mkv|webm|mov|mp3|flac|wav|ogg|docx?|pptx?|xlsx?|odt|txt|md|csv|json|iso|deb|rpm|appimage)", re.IGNORECASE)


def _names_a_file(name: str, slot: Slot) -> bool:
    return isinstance(slot, PathSlot) or any(w in name.lower() for w in ("file", "archive", "path", "image", "input", "output"))


def accept(slots: Mapping[str, Slot], raw: Mapping[str, Scalar], base: Path, words: Sequence[str]) -> tuple[Values, dict[str, str]]:
    """小模型抽出的值是不可信的輸入。回傳（採用的值, 丟掉的 slot → 原因）。

    path／string／沒有固定選項的 enum：值要逐字出現在 words（句子或情境）裡，否則丟掉；模型選對 recipe
    之後還能編一個「看起來合理」的路徑或字串，進到指令裡。其餘型別走和使用者回答一樣的 parse_value。"""
    accepted: Values = {}
    dropped: dict[str, str] = {}
    for name, value in raw.items():
        slot = slots.get(name)
        if slot is None:
            continue
        text = str(value).lower() if isinstance(value, bool) else str(value)
        if _names_a_file(name, slot) and _FORMAT_ONLY.fullmatch(text.strip()):
            dropped[name] = "這是格式名稱，不是檔名"
            continue
        if _free_text(slot) and not (text.strip() and any(text.strip() in w for w in words)):
            dropped[name] = "句子與情境裡找不到這個值"
            continue
        # 有固定選項的 enum：句子沒提到就不填（#112：「下載資料夾有幾個檔案」被填成 kind=pdf；
        # #189：必填的也一樣，「整理下載資料夾」被填成 kind=pdf、to=文件，直接提案搬檔案。沒填的會問使用者）
        if isinstance(slot, EnumSlot) and slot.choices and not any(text.strip().lower() in w.lower() for w in words):
            dropped[name] = "句子沒有提到這個選項"
            continue
        parsed = parse_value(slot, text, base)
        # 數字也要是使用者說的（#179：「哪個 port 有在聽」被抽成 port=3000，那是 recipe 例句裡的數字）
        if isinstance(slot, IntSlot) and isinstance(parsed, int) and parsed not in _numbers_in(words):
            dropped[name] = "句子裡沒有這個數字"
            continue
        if isinstance(parsed, Invalid):
            dropped[name] = parsed.message
        else:
            accepted[name] = parsed
    return accepted, dropped


def _exists(path: str) -> bool:
    try:
        return Path(path).exists()
    except OSError:
        return False


def _extends(slot: Slot, deterministic: Scalar, judged: Scalar) -> bool:
    """模型的值嚴格包含確定的抽取值（「my logo.svg」包含「logo.svg」）：確定的抽取被空白切斷了詞。
    只看沒有固定集合的文字值；path 要在同一個資料夾，比檔名。"""
    if not _free_text(slot) or not isinstance(deterministic, str) or not isinstance(judged, str) or deterministic == judged:
        return False
    if isinstance(slot, PathSlot):
        d, j = Path(deterministic), Path(judged)
        return d.parent == j.parent and d.name in j.name
    return deterministic in judged


def prefill(
    slots: Mapping[str, Slot], given: Values, text: str, context: Context, judged: Values | None = None
) -> tuple[Values, frozenset[str]]:
    """句子與情境能填的都先填上；default 與 ask 留給 complete。回傳（值, 值來自模型判斷的 slot 名稱）。

    句子這一步，確定的抽取優先：使用者明講的路徑不能被模型換成別的檔案。唯一的例外是模型的值（已經過 accept）
    嚴格包含確定的抽取值：確定的抽取只看空白切開的詞，「把 my logo.svg 轉成 png」時它拿到 logo.svg，
    而 logo.svg 剛好也存在。"""
    values = dict(given)
    from_judge: set[str] = set()
    sentence = from_sentence(slots, text, context)
    judged = judged or {}
    for name, slot in slots.items():
        if name in values:
            continue
        if name in judged and (name not in sentence or _extends(slot, sentence[name], judged[name])):
            values[name] = judged[name]
            from_judge.add(name)
        elif name in sentence:
            values[name] = sentence[name]
        elif (v := from_context(slot, context)) is not None:
            values[name] = v
    return values, frozenset(from_judge)


def apply_defaults(slots: Mapping[str, Slot], values: Values) -> Values:
    """default 可以引用其他 slot，所以反覆套用到不再變動為止。"""
    out = dict(values)
    changed = True
    while changed:
        changed = False
        for name, slot in slots.items():
            if name in out or slot.default is None:
                continue
            if isinstance(slot.default, str):
                try:
                    value = render_text(slot.default, out)
                except Unbound:
                    continue
                # path 的 default 寫 ~ 是家目錄（#185：「~」原樣進了 argv，mkdir 會建一個叫 ~ 的資料夾）
                out[name] = os.path.expanduser(value) if isinstance(slot, PathSlot) else value
            else:
                out[name] = slot.default
            changed = True
    return out


def complete(slots: Mapping[str, Slot], values: Values) -> Completion:
    filled = apply_defaults(slots, values)
    for name, slot in slots.items():
        if slot.required and name not in filled:
            return Need(name, slot) if slot.ask else Unfillable(name)
    return Filled(filled)
