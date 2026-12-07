import json
from pathlib import Path

import pytest
from test_brain import FakeExecutor

from pod_assistant import agent, lint, plugins, tools
from pod_assistant.executor import Result
from pod_assistant.protocol import Indicator, parse_line, serialize

MANIFEST = """
schema  = 1
name    = "{name}"
title   = "測試"
summary = "測試用"
capabilities = {caps}

[[tools]]
name              = "{tool}"
description       = "查東西"
param             = "query"
param_description = "要查什麼"
argv              = ["python3", "-I", "{{plugin}}/run.py", "{{query}}"]
"""


def write(base: Path, name: str, caps: str = '["network"]', tool: str = "web_lookup", text: str | None = None) -> Path:
    d = base / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "plugin.toml").write_text(text or MANIFEST.format(name=name, caps=caps, tool=tool), encoding="utf-8")
    return d


def toolbox(tmp_path: Path, executor: FakeExecutor, extra) -> tools.Toolbox:
    async def search(q, k):
        return []
    return tools.Toolbox(search, executor, home=tmp_path, extra=extra)


def test_repo_plugins_load_without_problems():
    root = lint.find_repo_root()
    found, problems = plugins.discover([root / "plugins"])
    assert problems == []
    web = {p.name: p for p in found}["web-search"]
    assert web.indicator == "network"
    assert {t.name for t in web.manifest.tools} == {"web_search", "read_webpage"}


def test_all_plugins_are_enabled_unless_the_config_disables_them(tmp_path):
    root, private = tmp_path / "repo", tmp_path / "private"
    write(root / "plugins", "a", tool="tool_a")
    write(root / "plugins", "b", tool="tool_b")
    assert {p.name for p in plugins.enabled(root, private)} == {"a", "b"}
    private.mkdir()
    (private / "config.toml").write_text('[plugins]\ndisabled = ["b"]\n', encoding="utf-8")
    assert {p.name for p in plugins.enabled(root, private)} == {"a"}


def test_private_plugin_overrides_the_repo_one(tmp_path):
    write(tmp_path / "repo", "a", tool="from_repo")
    write(tmp_path / "private", "a", tool="from_private")
    [p], _ = plugins.discover([tmp_path / "repo", tmp_path / "private"])
    assert p.manifest.tools[0].name == "from_private"


def test_bad_manifests_are_reported_not_loaded(tmp_path):
    write(tmp_path, "spliced", text=MANIFEST.format(name="spliced", caps="[]", tool="t_one").replace('"{query}"', '"--q={query}"'))
    write(tmp_path, "unknown", text=MANIFEST.format(name="unknown", caps="[]", tool="t_two").replace('"{query}"', '"{other}"'))
    write(tmp_path, "renamed", text=MANIFEST.format(name="not-the-dir", caps="[]", tool="t_three"))
    write(tmp_path, "cap", caps='["telepathy"]')
    found, problems = plugins.discover([tmp_path])
    assert found == []
    assert {p.path.parent.name for p in problems} == {"spliced", "unknown", "renamed", "cap"}


def test_the_value_is_one_argv_element_never_spliced_or_shelled(tmp_path):
    d = write(tmp_path, "a")
    [p], _ = plugins.discover([tmp_path])
    value = "x; rm -rf ~ $(id) --flag"
    assert plugins.render_argv(p.manifest.tools[0], d, value) == ("python3", "-I", f"{d}/run.py", value)


@pytest.mark.asyncio
async def test_network_tool_shows_the_indicator_around_the_run(tmp_path):
    write(tmp_path, "a")
    [p], _ = plugins.discover([tmp_path])
    ex = FakeExecutor({"python3": "結果一\n"})
    box = toolbox(tmp_path, ex, plugins.plugin_tools([p]))
    seen = []

    async def indicate(kind, on):
        seen.append((kind, on, len(ex.calls)))
    box.indicate = indicate
    result = await box.call("web_lookup", json.dumps({"query": "kernel"}), tools.Asked("kernel", {}))
    assert result == tools.ToolResult("結果一", True)
    assert seen == [("network", True, 0), ("network", False, 1)]


@pytest.mark.asyncio
async def test_failures_turn_off_the_indicator_and_report_stderr(tmp_path):
    write(tmp_path, "a")
    [p], _ = plugins.discover([tmp_path])
    box = toolbox(tmp_path, FakeExecutor({"python3": Result(5, "", "被拒絕\n")}), plugins.plugin_tools([p]))
    seen = []

    async def indicate(kind, on):
        seen.append(on)
    box.indicate = indicate
    result = await box.call("web_lookup", json.dumps({"query": "x"}), tools.Asked("x", {}))
    assert not result.ok and "exit 5" in result.text and "被拒絕" in result.text
    assert seen == [True, False]


def test_plugin_tools_cannot_take_a_builtin_name(tmp_path):
    write(tmp_path, "a", tool="tldr")
    [p], _ = plugins.discover([tmp_path])
    assert plugins.plugin_tools([p]) == []


def test_web_rules_only_when_web_search_is_there(tmp_path):
    root = lint.find_repo_root()
    web = plugins.plugin_tools(plugins.discover([root / "plugins"])[0])
    with_web = agent.Agent(toolbox(tmp_path, FakeExecutor(), web))
    without = agent.Agent(toolbox(tmp_path, FakeExecutor(), []))
    assert "web_search" in with_web.system and "web_search" in with_web.final
    assert "web_search" not in without.system and without.final == agent.FINAL
    assert "Pod 查不到最新版" in without.system


def test_indicator_round_trips_on_the_wire():
    msg = Indicator(kind="network", on=True)
    assert parse_line(serialize(msg)) == msg


def test_failed_web_lookups_are_spelled_out_for_the_final_step():
    from pod_assistant.fallback import ToolCall
    ok = ToolCall("web_search", "{}", 100, 1.0, True)
    failed = ToolCall("web_search", "{}", 40, 1.0, False)
    other = ToolCall("tldr", "{}", 40, 1.0, True)
    assert agent._only_failed_web([failed, other])
    assert not agent._only_failed_web([failed, ok])
    assert not agent._only_failed_web([other])
