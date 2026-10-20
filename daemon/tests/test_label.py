import json
from pathlib import Path

import pytest

from pod_assistant import label
from pod_assistant.cli import main
from pod_assistant.evalset import check_file

CORPUS = {
    "demo-convert": label.RecipeInfo("示範轉檔", "command"),
    "demo-fact": label.RecipeInfo("示範知識", "answer"),
    "wifi-diagnose": label.RecipeInfo("診斷 Wi-Fi", "playbook"),
}


def direct(ts, query, rid, judge=None):
    return {
        "ts": ts, "query": query, "fts": [[rid, 9.0], ["demo-fact", 3.0]], "sem": [["wifi-diagnose", 0.8], [rid, 0.7]],
        "stage1": {"kind": "direct", "recipe": rid}, "judge": judge, "outcome": {"kind": "direct", "recipe": rid},
    }


def clarify(ts, query):
    cands = ["demo-fact", "wifi-diagnose"]
    return {
        "ts": ts, "query": query, "fts": [], "sem": None, "stage1": {"kind": "clarify", "candidates": cands, "pool": cands},
        "judge": None, "outcome": {"kind": "clarify", "candidates": cands, "pool": cands},
    }


def nomatch(ts, query):
    return {"ts": ts, "query": query, "fts": [], "sem": None, "stage1": {"kind": "nomatch"}, "judge": {"error": "timeout"},
            "outcome": {"kind": "nomatch"}}


RECORDS = [direct("t1", "轉檔", "demo-convert"), clarify("t2", "網路"), nomatch("t3", "今天好累")]


def drive(tmp_path, records, answers, corpus=CORPUS):
    store = label.EntryStore(tmp_path / "real.jsonl")
    script = iter(answers)
    log: list[str] = []

    def ask(prompt):
        log.append(prompt)
        try:
            return next(script)
        except StopIteration:
            raise EOFError from None

    n = label.run(records, label.Session(store, corpus, ask, log.append))
    return n, store, log


def test_card_lists_pod_answer_first_then_stage1_candidates():
    card = label.build_card(RECORDS[0], CORPUS)
    assert card.final == "demo-convert" and "規則直接採用" in card.outcome
    assert [c.id for c in card.candidates] == ["demo-convert", "wifi-diagnose", "demo-fact"]
    assert card.candidates[0].sem == 0.7 and card.candidates[0].fts == 9.0
    assert "1. 示範轉檔  demo-convert  (fts 9.00 sem 0.70)" in "\n".join(label.render_card(card, "1/3"))


def test_card_for_clarify_and_judge_failure():
    assert not label.build_card(RECORDS[1], CORPUS).final_is_clear
    assert "模型失敗：timeout" in label.build_card(RECORDS[2], CORPUS).outcome


def test_labels_become_entries_with_guessed_or_given_intent(tmp_path):
    n, store, _ = drive(tmp_path, RECORDS, ["y", "", "2", "h", "n", "c"])
    assert n == 3
    got = [(e.query, e.expect, e.intent, e.source_ts) for e in store.entries()]
    assert got == [("轉檔", "demo-convert", "do", "t1"), ("網路", "wifi-diagnose", "howto", "t2"), ("今天好累", "none", "chat", "t3")]


def test_y_on_a_clarify_is_refused(tmp_path):
    _, store, log = drive(tmp_path, RECORDS[1:2], ["y", "q"])
    assert store.entries() == [] and any("反問" in line and "選編號" in line for line in log)


def test_rerun_skips_labelled_records(tmp_path):
    drive(tmp_path, RECORDS, ["y", "", "n", "", "q"])
    n, store, log = drive(tmp_path, RECORDS, ["q"])
    assert n == 0 and any(line.startswith("1 筆還沒標") for line in log)
    assert len(store.entries()) == 2


def test_skip_is_not_recorded_so_it_returns_next_run(tmp_path):
    drive(tmp_path, RECORDS[:1], ["s"])
    assert label.EntryStore(tmp_path / "real.jsonl").entries() == []
    n, _, _ = drive(tmp_path, RECORDS[:1], ["y", ""])
    assert n == 1


def test_undo_removes_the_last_label_and_shows_the_record_again(tmp_path):
    n, store, _ = drive(tmp_path, RECORDS[:2], ["y", "", "u", "n", "c", "n", ""])
    assert [(e.source_ts, e.expect, e.intent) for e in store.entries()] == [("t1", "none", "chat"), ("t2", "none", "chat")]
    assert n == 2


def test_undo_with_nothing_labelled_is_a_noop(tmp_path):
    _, store, log = drive(tmp_path, RECORDS[:1], ["u", "q"])
    assert store.entries() == [] and any("還沒標過" in line for line in log)


def test_alternatives_land_in_also(tmp_path):
    _, store, _ = drive(tmp_path, RECORDS[:1], ["1", "a", "demo-fact", "a", "2", "a", "demo-convert", "d"])
    assert store.entries()[0].also == ["demo-fact", "wifi-diagnose"]


def test_alternative_must_exist_and_none_cannot_have_one(tmp_path):
    _, store, log = drive(tmp_path, RECORDS[:1], ["1", "a", "nope-recipe", "a", "9", ""])
    assert store.entries()[0].also is None
    assert any("語料裡沒有" in line for line in log) and any("沒有這個編號" in line for line in log)
    _, _, log = drive(tmp_path, RECORDS[2:], ["n", "a", "x"])
    assert not any("替代答案" in line for line in log)


def test_typed_id_validated_and_unwritten_id_needs_confirmation(tmp_path):
    _, store, log = drive(tmp_path, RECORDS[:1], ["/", "Bad Id!", "/", "not-written", "n", "/", "not-written", "y", ""])
    assert [e.expect for e in store.entries()] == ["not-written"]
    assert any("不是合法" in line for line in log)


def test_duplicate_query_offers_reuse(tmp_path):
    dup = RECORDS[:1] + [direct("t9", "轉檔", "demo-convert")]
    n, store, log = drive(tmp_path, dup, ["2", "a", "1", "g", ""])
    first, second = store.entries()
    assert second.query == first.query and second.source_ts == "t9" and second.id != first.id
    assert (second.expect, second.also, second.intent) == (first.expect, first.also, first.intent)
    assert n == 2 and any("沿用" in line for line in log)


def test_append_is_one_line_per_entry_and_survives_a_torn_remove(tmp_path):
    n, store, _ = drive(tmp_path, RECORDS, ["y", "", "n", "", "n", ""])
    lines = store.path.read_text().splitlines()
    assert len(lines) == 3 and all(json.loads(x)["source_ts"] for x in lines)
    store.remove(store.entries()[1].id)
    assert [e.source_ts for e in store.entries()] == ["t1", "t3"] and not store.path.with_name("real.jsonl.tmp").exists()
    assert oct(store.path.stat().st_mode & 0o777) == "0o600"


def test_eof_mid_record_keeps_what_was_saved(tmp_path):
    n, store, log = drive(tmp_path, RECORDS, ["y", "", "n"])
    assert n == 1 and len(store.entries()) == 1 and any("輸入結束" in line for line in log)


def test_cli_end_to_end_then_check_and_route(tmp_path, monkeypatch, capsys):
    import os

    private = Path(os.environ["POD_PRIVATE_DATA"])
    (private / "history").mkdir(parents=True)
    (private / "history" / "routing.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in RECORDS[:1]) + "壞掉的一行\n")
    script = iter(["/", "demo-convert", "y", "d"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(script))
    assert main(["eval", "label"]) == 0
    real = private / "eval" / "real.jsonl"
    assert check_file(real).errors == []
    assert main(["eval", "check", str(real)]) == 0
    assert "共 1 筆" in capsys.readouterr().out


def test_also_accepts_alternatives_in_eval_route_and_rejects_nonsense(tmp_path):
    from pod_assistant import evalset, route_eval

    base = {"id": "u1", "query": "q", "intent": "do", "expect": "demo-convert", "also": ["demo-fact"]}
    entry = evalset.EvalEntry.model_validate(base)
    known = {"demo-convert", "demo-fact"}
    assert route_eval.answers_of(entry, known, None) == frozenset({"demo-convert"})
    assert route_eval.answers_of(entry, known, evalset.also_accept([entry])) == frozenset({"demo-convert", "demo-fact"})
    for bad in ({"expect": "none"}, {"also": ["demo-convert"]}, {"also": ["none"]}):
        with pytest.raises(Exception):
            evalset.EvalEntry.model_validate({**base, **bad})


def test_check_files_rejects_ids_shared_across_files(tmp_path):
    from pod_assistant import evalset

    line = json.dumps({"id": "r1", "query": "q", "intent": "do", "expect": "none"}) + "\n"
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text(line)
    b.write_text(line)
    assert evalset.check_files([a]).errors == []
    assert "重複" in evalset.check_files([a, b]).errors[0].message
