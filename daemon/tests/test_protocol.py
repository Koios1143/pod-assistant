import json

import pytest

from pod_assistant.protocol import Ack, Choose, Dismiss, Error, Hello, Option, Query, Say, Segment, State, parse_line, serialize

SAMPLES = [
    Hello(client="ui"),
    Query(text="轉 png", context={"selection.file": "/a.svg"}),
    Query(text="hi"),
    Choose(turn="t1", option="run"),
    Ack(turn="t1", index=0),
    Dismiss(),
    Say(turn="t1", segments=[Segment(tag="report", text="好")], options=[Option(id="run", label="執行")]),
    Say(turn="t1", segments=[Segment(tag="alert", text="警告")]),
    State(pod="thinking"),
    Error(message="boom"),
]


@pytest.mark.parametrize("msg", SAMPLES, ids=lambda m: m.type)
def test_round_trip(msg):
    line = serialize(msg)
    assert line.endswith(b"\n") and line.count(b"\n") == 1
    assert parse_line(line) == msg


def test_serialized_is_utf8_without_nulls():
    obj = json.loads(serialize(Say(turn="t", segments=[Segment(tag="report", text="好")])))
    assert obj == {"type": "say", "turn": "t", "segments": [{"tag": "report", "text": "好"}]}


def test_unknown_type_is_ignored():
    assert parse_line('{"type":"progress","pct":3}') is None


@pytest.mark.parametrize("bad", ["nope", "[]", '{"x":1}', '{"type":"state","pod":"dancing"}', '{"type":"say","turn":"t","segments":[]}'])
def test_malformed_raises(bad):
    with pytest.raises(ValueError):
        parse_line(bad)
