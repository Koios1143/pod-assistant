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


def match(text: str) -> Hit | None:
    if (m := PORT_OWNER.search(text)) and WHO.search(text) and not re.search(r"怎麼|如何|開放|防火牆|轉發|forward", text):
        port = int(m["a"] or m["b"])
        if 0 < port < 65536:
            return Hit("port-owner", {"port": port})
    return None
