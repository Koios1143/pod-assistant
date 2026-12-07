from datetime import datetime

import pytest
from test_brain import DIRECT, FakeExecutor, Harness, option_ids, say_of, texts

from pod_assistant import reminders as rm

NOW = datetime(2026, 12, 7, 22, 59, 30)


@pytest.mark.parametrize("text, when, msg", [
    ("十分鐘後叫我", "2026-12-07 23:09:30", "時間到了"),
    ("5 分鐘後提醒我關火", "2026-12-07 23:04:30", "關火"),
    ("半小時後提醒我休息", "2026-12-07 23:29:30", "休息"),
    ("兩個小時後提醒我倒垃圾", "2026-12-08 00:59:30", "倒垃圾"),
    ("明天早上 8 點提醒我開會", "2026-12-08 08:00:00", "開會"),
    ("明天下午三點半提醒我交報告", "2026-12-08 15:30:00", "交報告"),
    ("8點提醒我吃藥", "2026-12-08 08:00:00", "吃藥"),  # 今天的 8 點已過
    ("後天晚上 7 點 15 分提醒我打電話", "2026-12-09 19:15:00", "打電話"),
])
def test_parse(text, when, msg):
    r = rm.parse(text, NOW)
    assert r is not None and f"{r.when:%Y-%m-%d %H:%M:%S}" == when and r.message == msg


@pytest.mark.parametrize("text", ["提醒是什麼", "十分鐘後關機", "怎麼設定提醒", "25 點提醒我", "0 分鐘後提醒我"])
def test_not_a_reminder(text):
    assert rm.parse(text, NOW) is None


def test_message_braces_do_not_become_slots():
    assert "{" not in rm.parse("十分鐘後提醒我 {x}", NOW).message


def test_describe_rounds_to_the_minute():
    assert rm.describe(datetime(2026, 12, 7, 23, 9, 30), datetime(2026, 12, 7, 22, 59, 30, 900000)) == "今天 23:09（10 分鐘後）"


@pytest.mark.parametrize("text", ["現在幾點", "現在幾點？", "今天幾號", "今天星期幾", "幾點了"])
def test_time_answer(text):
    assert rm.time_answer(text, NOW) == "現在是 2026 年 12 月 7 日（星期一）22:59。"


@pytest.mark.parametrize("text", ["幾點睡覺比較好", "現在幾點的火車還有", "今天天氣"])
def test_not_a_time_question(text):
    assert rm.time_answer(text, NOW) is None


@pytest.mark.asyncio
async def test_reminder_is_proposed_and_runs_systemd_run_only_after_confirmation(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("十分鐘後提醒我關火"))
    assert texts(say)[0].startswith("report:要在 今天 ") and texts(say)[0].endswith("提醒你：關火。")
    assert option_ids(say)[0] == "run" and h.executor.calls == []
    await h.choose(say.turn, "run")
    argv = h.executor.calls[0]
    assert argv[:2] == ["systemd-run", "--user"] and argv[-1] == "關火" and "notify-send" in argv
    assert h.actions()[0]["recipe"] == "pod/reminder"


@pytest.mark.asyncio
async def test_time_question_is_answered_without_routing(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("現在幾點"))
    assert texts(say)[0].startswith("report:現在是 ") and h.executor.calls == []
