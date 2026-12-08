"""規則層的直接路由（2026-12-07 #71）：句型很固定、召回卻常常抓不到的要求，用正規表示式直接交給一份 recipe，並帶上 slot。

「誰在用 8080 port」：FTS 和 embedding 都弱（NoMatch），交給模型後它在沒有網路的沙箱裡查，回答「沒有程式在用 8080」——
llama-swap 就在 8080。替 port-owner 加例句會讓別的說法掉出去（「8080 port 被誰佔用」→ tldr 的 ss），和 #29 一樣，所以改成規則。
規則只決定「用哪份 recipe、slot 是什麼」，之後照常走 recipe 的流程（風險、確認都不變）。
"""

import re
from dataclasses import dataclass, field

from .slots import Values


@dataclass(frozen=True)
class Hit:
    recipe: str
    slots: Values = field(default_factory=dict)


PORT_OWNER = re.compile(r"(?:port|埠|連接埠)\s*(?P<a>\d{2,5})|(?P<b>\d{2,5})\s*(?:port|號?埠|連接埠)", re.I)
WHO = re.compile(r"誰|哪個|哪一個|什麼程式|什麼服務|佔|占|被用|在用|在聽|in use|using|listen", re.I)


# 固定、常見、召回卻抓不到的說法 → recipe（2026-12-08 #95：experiments/ux 的預期跑 eval，這三句一直 NoMatch 交給模型）。
# 只放意思明確的；「怎麼設定」這類問作法的句子不在這裡。
PHRASES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?:電腦|筆電|系統|整台)\s*(?:好|很|超|有點|變得?)\s*(?:卡|慢|lag|頓)"), "top-processes"),
    (re.compile(r"(?:筆電|電腦|CPU|機器)\s*(?:現在)?\s*(?:好|很|超|有點|多|會不會太?|會太|是不是太?)?\s*(?:燙|熱)(?:嗎|不|耶|欸)?[？?]?$", re.I), "temperatures"),
    (re.compile(r"(?:wifi|wi-fi|無線網路)\s*(?:的)?\s*訊號", re.I), "network/connection-status"),
    # #103：「清一下垃圾」模型提了 sudo rm -rf ~/.cache/*；cache-usage 會先說各佔多少、怎麼安全地清
    (re.compile(r"清(?:一下|理)?\s*(?:垃圾(?!桶)|快取|暫存檔?|cache)|釋放(?:硬碟|磁碟)?空間|騰出空間", re.I), "cache-usage"),
    # #103：問「要不要更新」（不是「更新系統」這種要做的）：模型編了「沒有待更新的套件」
    (re.compile(r"(?:系統|套件)?\s*(?:要|需要|可以|有沒有|有)\s*(?:套件)?\s*(?:可以)?\s*更新(?:嗎|了沒|的)?[？?]?$|有幾個更新"), "pacman-pending"),
    # #106：wifi 密碼（加例句會漂移，#29）
    (re.compile(r"(?:wifi|wi-fi|無線網路|網路)\s*(?:的)?\s*密碼\s*(?:是|給我|多少|是多少|是什麼)?|密碼.{0,4}(?:wifi|wi-fi)", re.I), "wifi-show-password"),
    # #68：「聲音開到 80」加例句會讓 eval 7 → 10；數字照 volume-set 的 int slot 從句子抽（含中文數字）
    (re.compile(r"(?:聲音|音量)\s*(?:開|調|轉|設)(?:到|成|為)\s*(?:百分之)?(?:\d{1,3}|[零一二兩三四五六七八九十百]+|一半)"), "volume-set"),
    # #138：靜音鍵是切換；明確的「靜音」「取消靜音」走 set-mute（麥克風、問句不算）
    (re.compile(r"^(?:幫我|請)?\s*(?:把)?\s*(?:聲音|音量|喇叭)?\s*(?:取消|解除)靜音(?:一下)?[。！!]?$|^(?:幫我|請)?\s*(?:把)?\s*(?:聲音|喇叭)(?:打開|恢復)[。！!]?$"), "audio/unmute"),
    (re.compile(r"^(?:幫我|請)?\s*(?:把)?\s*(?:聲音|音量|喇叭)?\s*(?:設成|調成)?\s*靜音(?:一下)?[。！!]?$|^(?:幫我|請)?\s*(?:先)?\s*(?:把)?\s*(?:聲音|喇叭)關(?:掉|起來)(?:一下)?[。！!]?$"), "audio/mute"),
)


# 句子另外點名了別的對象時，交給一般的路由（#102：「電腦好卡，記憶體是不是不夠」該是 memory-status，不是 top-processes）
NAMED_ELSEWHERE = {
    "top-processes": re.compile(r"記憶體|RAM|硬碟|磁碟|空間|網路|wifi|溫度|風扇", re.I),
    "wifi-show-password": re.compile(r"改|換|設定|修改|重設|忘記|破解"),  # 「怎麼改 wifi 密碼」不是要看密碼
}


# 「node 版本」：模型講了 nvm 怎麼裝，沒有回答這台裝的是哪一版（#108）。「X 版本」交給 pacman-installed-check（指令名稱也查得到所屬套件）；
# 「python 是什麼版本」也是（#171：之前落到模型，說這台裝的是 3.12，實際是 3.14）。「最新版本」是問網路上的，kernel 要用 uname（交給一般的路由）
VERSION = re.compile(r"^(?:我的|這台的?)?\s*(?P<x>[A-Za-z][A-Za-z0-9._+-]{1,30})\s*(?:的)?\s*(?:現在)?\s*(?:裝的)?\s*(?:是)?\s*(?:什麼|哪一?個|哪一?|幾)?\s*(?:版本|版)(?:是多少|是幾|是什麼|是啥|多少|呢)?[？?]?$")


# 「我的核心是幾版」：hardware-specs 把「核心」當成 CPU 核心，答「共 14 個核心」（#175）
KERNEL_VERSION = re.compile(r"^(?:我的|這台的?|現在用的是?|目前的?)?\s*(?:哪個)?\s*(?:linux\s*)?(?:核心|kernel)\s*(?:的)?\s*(?:是)?\s*(?:什麼|哪一?個|哪一?|幾)?\s*(?:版本|版)(?:是多少|是幾|是什麼|多少|呢)?[？?]?$", re.IGNORECASE)

# 「更新完核心要重開機嗎」是問句，判斷選了 power/reboot（#175）
KERNEL_REBOOT = re.compile(r"(?:更新|升級|裝).{0,4}(?:核心|kernel).{0,6}(?:要|需要|得|該)(?:不要)?重開機?(?:嗎|呢|？|\?)", re.IGNORECASE)


# 「幫我開 Firefox」「打開 vlc」：英文名稱的程式不在任何 recipe 的例句裡，召回抓不到 open-app（#283：Firefox 交給模型 7 秒、
# vlc 被 tldr 的 kde-inhibit 範例接走）。開關類的（wifi、藍牙、vpn）是別的 recipe
OPEN_APP = re.compile(r"^(?:幫我|請|麻煩)?\s*(?:打開|開一下|開啟|啟動|開)\s*(?P<app>[A-Za-z][A-Za-z0-9._+-]*(?: [A-Za-z0-9._+-]+){0,2})\s*(?:吧|一下|好嗎)?[。！!？?]?$")
NOT_APPS = re.compile(r"^(?:wi-?fi|bluetooth|bt|vpn|gpu|ssh|hdmi|dnd|nightlight|night light|airplane mode|caps ?lock|num ?lock)$", re.IGNORECASE)


def match(text: str) -> Hit | None:
    t = text.strip()
    if (m := OPEN_APP.match(t)) and not NOT_APPS.match(m["app"].strip()):
        return Hit("desktop/open-app", {"app": m["app"].strip()})
    if (KERNEL_VERSION.match(t) and "最新" not in t) or KERNEL_REBOOT.search(t):
        return Hit("system/kernel-version")
    if (v := VERSION.match(t)) and v["x"].lower() not in ("kernel", "linux-kernel") and "最新" not in t:
        return Hit("pacman-installed-check", {"package": v["x"]})
    if not re.search(r"怎麼設定|如何設定|設定檔", t):
        for pattern, recipe in PHRASES:
            if pattern.search(t) and not (recipe in NAMED_ELSEWHERE and NAMED_ELSEWHERE[recipe].search(t)):
                return Hit(recipe)
    if (m := PORT_OWNER.search(text)) and WHO.search(text) and not re.search(r"怎麼|如何|開放|防火牆|轉發|forward", text):
        port = int(m["a"] or m["b"])
        if 0 < port < 65536:
            return Hit("port-owner", {"port": port})
    return None
