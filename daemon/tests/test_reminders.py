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


@pytest.mark.parametrize("text", ["現在幾點", "現在幾點？", "今天幾號", "今天星期幾", "幾點了", "今天幾號是星期幾", "今天幾月幾號，禮拜幾", "現在幾點幾分", "現在時間", "目前的時間"])
def test_time_answer(text):
    assert rm.time_answer(text, NOW) == "現在是 2026 年 12 月 7 日（星期一）22:59。"


@pytest.mark.parametrize("text", ["幾點睡覺比較好", "現在幾點的火車還有", "今天天氣", "幾號要交報告", "幫我複製現在時間"])
def test_not_a_time_question(text):
    assert rm.time_answer(text, NOW) is None


@pytest.mark.asyncio
async def test_reminder_is_proposed_and_runs_systemd_run_only_after_confirmation(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("十分鐘後提醒我關火"))
    assert texts(say)[0].startswith("report:要在 ") and texts(say)[0].endswith("提醒你：關火。")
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


SHOW = """Id=pod-remind-20261208-080000.timer
Description=Pod 提醒：開會
ActiveState=active

Id=pod-remind-20261207-231000.timer
Description=Pod 提醒：關火
ActiveState=active

Id=pod-remind-20261207-200000.timer
Description=Pod 提醒：過期的
ActiveState=active

Id=pod-remind-20261209-090000.timer
Description=Pod 提醒：停掉的
ActiveState=inactive
"""

LIVE = SHOW.replace("20261208-080000", "20991208-080000").replace("20261207-231000", "20991207-231000")  # brain 用真的時鐘


def test_reminder_unit_carries_the_message_as_description():
    argv = rm.parse("十分鐘後提醒我關火", NOW).argv()
    assert argv[argv.index("--description") + 1] == "Pod 提醒：關火"


def test_active_lists_future_running_reminders_in_order():
    assert [(a.message, f"{a.when:%d %H:%M}") for a in rm.active(SHOW, NOW)] == [("關火", "07 23:10"), ("開會", "08 08:00")]


@pytest.mark.parametrize("text, target", [
    ("取消提醒", ""), ("取消開會的提醒", "開會"), ("把開會的提醒取消", "開會"), ("取消全部提醒", "*"), ("不用提醒我了", ""),
    ("怎麼取消提醒", None), ("提醒我取消訂閱", None), ("取消訂閱", None),
])
def test_cancel_target(text, target):
    assert rm.cancel_target(text) == target


def test_pick_needs_a_target_when_there_are_several():
    items = rm.active(SHOW, NOW)
    assert rm.pick(items, "") == [] and [a.message for a in rm.pick(items, "開會")] == ["開會"] and rm.pick(items, "*") == items
    assert rm.pick(items[:1], "") == items[:1]


@pytest.mark.asyncio
async def test_listing_reads_the_timers_without_confirmation(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"systemctl": LIVE}), DIRECT)
    say = say_of(await h.query("有哪些提醒"))
    assert "開會" in texts(say)[0] and "過期的" not in texts(say)[0] and say.options is None
    assert h.actions() == []


@pytest.mark.asyncio
async def test_cancel_one_is_proposed_then_stops_that_timer(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"systemctl": LIVE}), DIRECT)
    say = say_of(await h.query("取消開會的提醒"))
    assert option_ids(say)[0] == "run" and len(h.executor.calls) == 1 and texts(say)[0].endswith("的「開會」。")
    await h.choose(say.turn, "run")
    assert h.executor.calls[-1] == ["systemctl", "--user", "stop", "pod-remind-20991208-080000.timer"]


@pytest.mark.asyncio
async def test_ambiguous_cancel_lists_and_asks(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"systemctl": LIVE}), DIRECT)
    say = say_of(await h.query("取消提醒"))
    assert texts(say)[0].startswith("query:") and "取消全部提醒" in texts(say)[0] and say.options is None


@pytest.mark.asyncio
async def test_no_reminders(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"systemctl": ""}), DIRECT)
    assert texts(say_of(await h.query("取消提醒"))) == ["report:目前沒有 Pod 設定的提醒。"]


def test_far_reminders_are_described_in_days():
    assert rm.describe(datetime(2030, 1, 1, 9, 0), NOW) == "2030/01/01 09:00（1121 天後）"


@pytest.mark.parametrize("text, yes", [("怎麼取消提醒", True), ("如何設定提醒？", True), ("Pod 怎麼設提醒", True), ("提醒是什麼意思", False)])
def test_howto(text, yes):
    assert rm.howto(text) is yes


@pytest.mark.asyncio
async def test_the_reminder_proposal_is_plain_and_the_command_is_in_the_explanation(tmp_path):
    h = Harness(tmp_path, FakeExecutor(), DIRECT)
    say = say_of(await h.query("十分鐘後提醒我關火"))
    assert texts(say)[1] == "proposal:要這樣設定嗎？（完整指令在 ▸ 解說）"
    msgs = await h.choose(say.turn, "explain")
    shown = " ".join([t for m in msgs if hasattr(m, "segments") for t in texts(m)] + [m.content for m in msgs if hasattr(m, "content")])
    assert "完整指令：systemd-run --user" in shown


def test_asking_for_the_days_plan_is_an_agenda_question():
    from pod_assistant import reminders as r
    assert r.wants_agenda("我今天要做什麼") and r.wants_agenda("我的行事曆") and r.wants_agenda("今天有什麼行程")
    assert not r.wants_agenda("提醒我等一下要做什麼") and not r.wants_agenda("我今天要做什麼報告")


def test_the_week_number_is_answered_without_the_model():
    from datetime import datetime
    from pod_assistant import reminders as r
    assert r.time_answer("今天是第幾週", datetime(2026, 12, 8, 18, 0)) == "今天是 2026 年第 50 週（ISO 週，12/07（一）到 12/13（日））。"
    assert r.time_answer("這週是今年的第幾週", datetime(2026, 12, 8, 18, 0)).startswith("今天是 2026 年第 50 週")


def test_remember_something_for_a_day_sets_a_reminder_at_a_guessed_hour():
    from datetime import datetime
    from pod_assistant import reminders as r
    now = datetime(2026, 12, 8, 18, 30)
    rem = r.parse("幫我記一下明天要繳電費", now)
    assert rem is not None and rem.when == datetime(2026, 12, 9, 9, 0) and rem.message == "繳電費" and rem.guessed
    assert r.parse("明天晚上提醒我倒垃圾", now).when.hour == 20
    assert not r.parse("十分鐘後提醒我喝水", now).guessed
    assert r.parse("記一下這個連結", now) is None  # 沒有日子：不是提醒（files/save-link）


def test_week_agenda_questions_list_pods_reminders():
    """#278：「這週有什麼行程」交給模型 5.2 秒，說沒有行事曆；Pod 自己的提醒才是它看得到的。"""
    for q in ("這週有什麼行程", "下禮拜有什麼事", "週末要做什麼"):
        assert rm.wants_agenda(q), q
    assert not rm.wants_agenda("這週天氣")


def test_timers_and_pomodoros_are_reminders():
    """#323：「幫我設一個 25 分鐘的番茄鐘」沒有「提醒我」，原本交給模型寫 sleep 25m && notify-send。"""
    from datetime import datetime
    from pod_assistant import reminders
    now = datetime(2026, 12, 9, 10, 0)
    tomato = reminders.parse("幫我設一個 25 分鐘的番茄鐘", now)
    assert tomato.when == datetime(2026, 12, 9, 10, 25) and "番茄鐘" in tomato.message
    assert reminders.parse("開番茄鐘", now).when == datetime(2026, 12, 9, 10, 25)   # 沒說多久：25 分鐘
    assert reminders.parse("倒數三分鐘", now).when == datetime(2026, 12, 9, 10, 3)
    assert reminders.parse("設一個 30 秒的計時器", now).when == datetime(2026, 12, 9, 10, 0, 30)
    assert reminders.parse("番茄鐘怎麼用", now) is None and reminders.parse("番茄鐘是什麼", now) is None
