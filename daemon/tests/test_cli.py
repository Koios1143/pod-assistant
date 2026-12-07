import json
import os
import subprocess
import sys
from pathlib import Path

from conftest import COMMAND, mutate
from pod_assistant.cli import main

REPO = Path(__file__).resolve().parents[2]


def test_lint_exit_code_and_output_format(write, capsys):
    good = write("good.toml", COMMAND)
    assert main(["recipe", "lint", str(good)]) == 0
    assert "共檢查 1 個檔案：0 個錯誤、0 個警告" in capsys.readouterr().out

    bad = write("bad.toml", mutate(COMMAND, "{output}", "{oops}"))
    assert main(["recipe", "lint", str(bad)]) == 1
    out = capsys.readouterr().out
    assert f"{bad}:run.argv.3: 錯誤 [template-ref]" in out
    assert "1 個錯誤" in out


def test_lint_warnings_alone_do_not_fail(write, capsys):
    path = write("w.toml", mutate(COMMAND, '[risk]\nlevel = "write"\n', ""))
    assert main(["recipe", "lint", str(path)]) == 0
    assert "警告 [missing-risk]" in capsys.readouterr().out


def test_lint_missing_path_is_a_usage_error(tmp_path, capsys):
    assert main(["recipe", "lint", str(tmp_path / "nope")]) == 2


def test_default_roots_do_not_depend_on_cwd():
    outputs = []
    for cwd in (REPO, REPO / "daemon"):
        proc = subprocess.run(
            [sys.executable, "-m", "pod_assistant", "recipe", "lint"],
            cwd=cwd, capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(REPO / "daemon" / "src")},
        )
        outputs.append(proc.stdout)
    assert outputs[0] == outputs[1]
    assert "共檢查" in outputs[0]
    assert str(REPO) not in outputs[0]


def test_schema_command_prints_json(capsys):
    assert main(["recipe", "schema"]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "Pod recipe"


def test_eval_recall_reports_every_tokenizer_and_the_context_caveat(capsys):
    assert main(["eval", "recall", "--tokenizer", "all"]) == 0
    out = capsys.readouterr().out
    for name in ("trigram", "bigram", "char"):
        assert f"== tokenizer: {name} ==" in out
    assert "context 欄位尚未使用" in out
    assert "recall@1" in out and "MRR" in out


def test_eval_recall_rejects_malformed_weights(capsys):
    assert main(["eval", "recall", "--weights", "1,2"]) == 2


def test_lint_summary_counts_recipes_awaiting_examples(write, capsys):
    text = mutate(mutate(COMMAND, '["轉檔", "幫我轉檔", "convert it"]', '["轉檔"]'), 'trust   = "curated"', 'trust   = "draft"')
    assert main(["recipe", "lint", str(write("d.toml", text))]) == 0
    assert "1 份 recipe 待 LLM 增補 examples" in capsys.readouterr().out


def test_eval_recall_reads_only_the_given_roots(tmp_path, capsys):
    (tmp_path / "recipes").mkdir()
    assert main(["eval", "recall", "--root", str(tmp_path / "recipes")]) == 0
    assert "語料 0 份 recipe" in capsys.readouterr().out


def test_eval_route_scores_every_entry_and_treats_unwritten_like_none(capsys):
    assert main(["eval", "route", "--mode", "fts", "--t-min", "0"]) == 0
    out = capsys.readouterr().out
    assert "[預期的 recipe 尚未寫]" in out and "[none ＋ 尚未寫，一起算]" in out
    assert out.count("\n  r0") == 60


def test_import_finds_commands_on_the_daemons_path_not_the_terminals(tmp_path, monkeypatch):
    import argparse
    from pod_assistant import cli
    (tmp_path / "config" / "systemd").mkdir(parents=True)
    daemon_bin, term_bin = tmp_path / "dbin", tmp_path / "tbin"
    for d, name in ((daemon_bin, "on-daemon"), (term_bin, "terminal-only")):
        d.mkdir()
        (d / name).write_text("#!/bin/sh\n")
        (d / name).chmod(0o755)
    (tmp_path / "config" / "systemd" / "pod-daemon.service").write_text(f"[Service]\nEnvironment=PATH={daemon_bin}\n")
    monkeypatch.setenv("PATH", f"{term_bin}:{daemon_bin}")
    which = cli._daemon_which(tmp_path, argparse.Namespace(terminal_path=False))
    assert which("on-daemon") and which("terminal-only") is None
    assert cli._daemon_which(tmp_path, argparse.Namespace(terminal_path=True))("terminal-only")
