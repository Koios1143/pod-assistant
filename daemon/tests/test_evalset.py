import json

import pytest

from pod_assistant import evalset
from pod_assistant.cli import main


def line(**kw):
    base = {"id": "r1", "query": "q", "intent": "do", "expect": "none"}
    return json.dumps({**base, **kw}, ensure_ascii=False)


FIXTURE = "\n".join(
    [
        line(id="r001", query="把這個 svg 轉成 png", expect="svg-to-png", context={"selection.file": "/a.svg"}),
        line(id="r002", query="轉成 1024 寬", intent="followup", follow="r001", expect="svg-to-png", slots={"width": 1024}),
        line(id="r003", query="連不上 wifi", intent="diagnose", expect="wifi-diagnose"),
        line(id="r004", query="wifi 密碼是什麼", intent="fact", expect="wifi-password"),
        line(id="r005", query="另一種 wifi 密碼", intent="fact", expect="wifi-password"),
        line(id="r006", query="怎麼壓縮", intent="howto", expect="tar-create"),
        line(id="r007", query="你好", intent="chat", expect="none", note="閒聊"),
        "",
    ]
)


@pytest.fixture
def eval_file(write):
    return write("eval/router.jsonl", FIXTURE)


def messages(path):
    return [(e.line, e.message) for e in evalset.check_file(path).errors]


def test_fixture_is_valid(eval_file):
    report = evalset.check_file(eval_file)
    assert report.errors == []
    assert len(report.entries) == 7


def test_coverage_counts(eval_file):
    report = evalset.check_file(eval_file)
    known = {"svg-to-png", "wifi-diagnose"}
    assert dict(report.by_intent()) == {"do": 1, "followup": 1, "diagnose": 1, "fact": 2, "howto": 1, "chat": 1}
    assert report.expect_existing(known) == 3
    assert report.expect_none() == 1
    assert report.pending(known) == [("wifi-password", 2), ("tar-create", 1)]


@pytest.mark.parametrize(
    ("bad", "fragment"),
    [
        ("{not json", "不是合法的 JSON"),
        (line(intent="gossip"), "intent"),
        (line(expect="Not An Id"), "expect"),
        (line(extra=1), "不認得的欄位"),
        (line(context={"selection.nope": "x"}), "context"),
        (line(follow="r0"), "follow"),
        (line(intent="followup"), "follow"),
        (line(query=""), "query"),
    ],
)
def test_validation_errors_report_line_numbers(write, bad, fragment):
    path = write("e.jsonl", line(id="r0") + "\n\n" + bad + "\n")
    errors = messages(path)
    assert errors and errors[0][0] == 3
    assert fragment in errors[0][1]


def test_duplicate_ids_and_forward_follow(write):
    path = write(
        "e.jsonl",
        "\n".join([line(id="a"), line(id="a"), line(id="b", intent="followup", follow="c"), line(id="c")]),
    )
    assert messages(path) == [(2, "id「a」重複"), (3, "follow「c」必須是前面出現過的 id")]


def test_cli_reports_pending_recipes(eval_file, capsys):
    assert main(["eval", "check", str(eval_file)]) == 0
    out = capsys.readouterr().out
    assert "共 7 筆" in out
    assert "尚未寫的 recipe 3 筆" in out
    assert out.index("wifi-password  2") < out.index("tar-create  1")
    assert "wifi-diagnose" not in out.split("尚未寫的 recipe（")[1]


def test_cli_exit_code_on_invalid_file(write, capsys):
    path = write("e.jsonl", "oops\n")
    assert main(["eval", "check", str(path)]) == 1
    assert f"{path}:1: 錯誤" in capsys.readouterr().out


def test_cli_missing_file(tmp_path):
    assert main(["eval", "check", str(tmp_path / "none.jsonl")]) == 2
