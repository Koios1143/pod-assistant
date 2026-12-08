import os
import tempfile
from pathlib import Path

import numpy as np
import pytest

from pod_assistant import embed, index, lint
from pod_assistant.cli import main
from pod_assistant.importers import emit, hyprland, navi, tldr
from pod_assistant.importers.shellcmd import infer_risk, needs_shell, to_form
from pod_assistant.router import Decision, Direct, Recall, Thresholds, decide

LUA = '''\
local mainMod = "SUPER"
local terminal = "kitty"
local home = os.getenv("HOME")

-- Example binds, see https://wiki.hypr.land/Configuring/Basics/Binds/
hl.bind(mainMod .. " + Q", hl.dsp.exec_cmd(terminal))
--[[hl.bind(mainMod .. " + Z", hl.dsp.window.close())]]--
local closeBind = hl.bind(mainMod .. " + C", hl.dsp.window.close())
-- hl.bind("ALT + Tab", hl.dsp.window.cycle_next())
hl.bind(mainMod .. " + J", hl.dsp.layout("togglesplit"))    -- dwindle only

-- Screenshot selected area, copy and save
hl.bind("Print", hl.dsp.exec_cmd("grimblast --freeze copysave area " .. home .. "/shots/$(date +%s).png"))
hl.bind("ALT + SHIFT + S", hl.dsp.exec_cmd("grimblast --freeze copysave area " .. home .. "/shots/$(date +%s).png"))
-- Screenshot whole screen
hl.bind(mainMod .. " + Print", hl.dsp.exec_cmd("grimblast --freeze copysave screen " .. home .. "/shots/$(date +%s).png"))

hl.bind("switch:on:Lid Switch", hl.dsp.exec_cmd('hyprctl keyword monitor "eDP-1,disable"'), { locked = true })
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind(mainMod .. " + G", function()
    local w = hl.get_active_window()
    if not w then return end
end)
hl.bind(mainMod .. " + X", hl.dsp.window.center({}))
-- summon Pod assistant
hl.bind(mainMod .. " + slash", hl.dsp.exec_cmd("qs -p " .. home .. "/pod-assistant/ui ipc call pod summon"))
-- open my notes
hl.bind(mainMod .. " + N", hl.dsp.exec_cmd("obsidian --new-window"))

-- Switch workspaces with mainMod + [0-9]
-- Move active window to a workspace with mainMod + SHIFT + [0-9]
for i = 1, 3 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end
'''


def getenv(name: str) -> str | None:
    return {"HOME": "/home/t"}.get(name)


@pytest.fixture
def config(tmp_path: Path) -> Path:
    path = tmp_path / "hyprland.lua"
    path.write_text(LUA, encoding="utf-8")
    os.utime(path, (1_700_000_000, 1_700_000_000))
    return path


def by_id(result):
    return {r.id: r for r in result.recipes}


LEGACY_POD_TEXTS = ("summon Pod assistant", "按 Super + slash 會怎樣", "執行 qs（Super + slash）")  # before the registry entry
POD_QUERIES = ("嗨 Pod", "Pod 你在嗎", "謝啦 Pod", "辛苦了 Pod", "Pod", "怎麼叫出 Pod", "叫出 Pod 要按什麼")


def pod_recipe():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "hyprland.lua"
        path.write_text(LUA, encoding="utf-8")
        recipes = hyprland.import_hyprland(path, getenv).recipes
    return next(r for r in recipes if r.answer.offer and "ipc call pod summon" in r.answer.offer.run.argv[2])


class RealVectors:
    """Qwen3-Embedding vectors recorded in data/pod_vectors.npz (data/make_pod_vectors.py writes them)."""

    model = "qwen3-embedding"

    def __init__(self) -> None:
        data = np.load(Path(__file__).parent / "data" / "pod_vectors.npz")
        self.table = dict(zip(data["texts"].tolist(), data["vectors"].astype(np.float32)))

    def embed(self, texts):
        missing = [t for t in texts if t not in self.table]
        assert not missing, f"no recorded vector for {missing}: rerun tests/data/make_pod_vectors.py"
        return embed.normalize(np.vstack([self.table[t] for t in texts]))


def route(texts: tuple[str, ...], query: str) -> Decision:
    """Stage one with the daemon's thresholds over the Pod-summon recipe alone, so nothing else narrows its margin.
    texts replaces the recipe's examples, title and summary (to replay the legacy importer's output)."""
    recipe = pod_recipe()
    if texts:
        recipe = recipe.model_copy(update={"title": texts[-1], "summary": texts[-1], "match": recipe.match.model_copy(update={"examples": list(texts[:-1])})})
    emb = RealVectors()
    own = embed.recipe_texts(recipe)
    sem, _ = embed.SemanticIndex.build([recipe], dict(zip(own, emb.embed(own))))
    th = Thresholds()
    rc = Recall(index.RecipeIndex([recipe]).search(query, th.recall_k, th.prior), sem.search(emb.embed([query])[0], th.recall_k))
    return decide(rc, th)


def test_hyprland_parses_every_bind_shape(config):
    parsed = hyprland.parse_binds(LUA, getenv)
    keys = [b.keys for b in parsed.binds]
    assert "SUPER + Z" not in keys and "ALT + Tab" not in keys
    assert keys.count("SUPER + 1") == 1 and "SUPER + SHIFT + 3" in keys
    assert len(parsed.binds) == 18
    assert parsed.skipped == []


def test_hyprland_groups_identical_actions_into_one_recipe(config):
    recipes = by_id(hyprland.import_hyprland(config, getenv))
    shot = recipes["hyprland-bind/screenshot-area"]
    assert shot.answer.data["keys"] == "Print 或 Alt + Shift + S"
    assert "設定檔裡的註解：Screenshot selected area, copy and save" in shot.explain.concept
    assert [x.text for x in shot.answer.say] == ["「區域截圖」的快捷鍵是 {keys}。"]
    assert "Screenshot selected area, copy and save" not in shot.match.examples
    assert "hyprland-bind/screenshot-screen" in recipes


def test_hyprland_offer_reproduces_the_bind_exactly(config):
    recipes = by_id(hyprland.import_hyprland(config, getenv))
    close = recipes["hyprland-bind/window-close"].answer.offer.run
    assert close.argv == ["hyprctl", "dispatch", "hl.dsp.window.close()"]
    assert close.risk == "write"
    shot = recipes["hyprland-bind/screenshot-area"].answer.offer.run
    assert shot.argv[2] == 'hl.dsp.exec_cmd("grimblast --freeze copysave area /home/t/shots/$(date +%s).png")'
    assert recipes["hyprland-bind/open-terminal"].answer.offer.run.argv[2] == 'hl.dsp.exec_cmd("kitty")'


def test_hyprland_closures_mouse_binds_and_mixed_groups_have_no_offer(config):
    recipes = by_id(hyprland.import_hyprland(config, getenv))
    closure = recipes["hyprland-bind/custom-super-g"]
    assert closure.answer.offer is None
    assert "get_active_window" in closure.explain.concept
    assert recipes["hyprland-bind/window-drag"].answer.offer is None
    assert recipes["hyprland-bind/move-to-workspace"].answer.offer is None


def test_hyprland_loop_binds_become_one_recipe_per_pattern(config):
    recipes = by_id(hyprland.import_hyprland(config, getenv))
    switch = recipes["hyprland-bind/switch-workspace"]
    assert switch.answer.data["keys"] == "Super + 1、Super + 2 或 Super + 3"
    assert "Super + SHIFT + 3" not in switch.answer.data["keys"]
    move = recipes["hyprland-bind/move-to-workspace"]
    assert move.answer.data["keys"] == "Super + Shift + 1、Super + Shift + 2 或 Super + Shift + 3"
    assert "workspace = 3" in move.explain.concept


def test_hyprland_unknown_dispatcher_is_system_risk(config):
    recipe = by_id(hyprland.import_hyprland(config, getenv))["hyprland-bind/window-center"]
    assert recipe.answer.offer.run.risk == "system"


def test_hyprland_trailing_comment_is_a_description_but_urls_and_code_are_not(config):
    recipes = by_id(hyprland.import_hyprland(config, getenv))
    assert "設定檔裡的註解：dwindle only" in recipes["hyprland-bind/layout-togglesplit"].explain.concept
    assert "comment" not in recipes["hyprland-bind/open-terminal"].answer.data
    assert "comment" not in recipes["hyprland-bind/window-close"].answer.data


def test_hyprland_registry_actions_take_examples_from_the_registry_not_the_config_comment(config):
    recipes = by_id(hyprland.import_hyprland(config, getenv))
    pod = recipes["hyprland-bind/pod-summon"]
    assert pod.title == "叫出 Pod 對話框"
    assert {"怎麼叫出 Pod", "叫出 Pod 對話框的快捷鍵是什麼"} <= set(pod.match.examples)
    assert "summon Pod assistant" not in pod.match.examples
    assert "設定檔裡的註解：summon Pod assistant" in pod.explain.concept
    assert pod.answer.offer.run.argv[2] == 'hl.dsp.exec_cmd("qs -p /home/t/pod-assistant/ui ipc call pod summon")'


def test_hyprland_unknown_exec_keeps_its_comment_as_the_only_description(config):
    notes = by_id(hyprland.import_hyprland(config, getenv))["hyprland-bind/obsidian"]
    assert notes.title == "執行 obsidian（Super + N）"
    assert notes.match.examples[0] == "open my notes"


@pytest.mark.parametrize("query", POD_QUERIES[:5])
def test_a_greeting_that_names_pod_is_not_the_summon_shortcut(query):
    assert not isinstance(route((), query), Direct)


def test_the_legacy_comment_example_sent_a_greeting_to_the_summon_shortcut():
    """The fixture still reproduces the bug: with the old texts 「嗨 Pod」 is Direct (cosine 0.789 to the comment)."""
    assert isinstance(route(LEGACY_POD_TEXTS, "嗨 Pod"), Direct)


@pytest.mark.parametrize("query", POD_QUERIES[5:])
def test_questions_about_summoning_pod_find_the_shortcut(query):
    assert route((), query) == Direct("hyprland-bind/pod-summon")


def test_hyprland_generated_at_is_the_source_mtime_not_now(config):
    recipes = hyprland.import_hyprland(config, getenv).recipes
    assert {int(r.source.generated_at.timestamp()) for r in recipes} == {1_700_000_000}


def test_hyprland_cross_check_reports_what_the_parser_missed(config):
    hypr = [{"modmask": 64, "key": "Q"}, {"modmask": 64, "key": "F11"}]
    notes = hyprland.import_hyprland(config, getenv, hyprctl=hypr).notes
    assert any("hyprctl 回報 2 個" in n for n in notes)
    assert any("hyprctl 有、來源沒解析到：mask=64 key=f11" in n for n in notes)


def test_hyprland_unresolvable_loop_is_reported_not_silently_dropped():
    src = 'for k, v in pairs(t) do\n  hl.bind("SUPER + " .. k, hl.dsp.window.close())\nend\n'
    parsed = hyprland.parse_binds(src, getenv)
    assert parsed.binds == [] and "迴圈" in parsed.skipped[0]


def lint_dir(path: Path):
    return lint.lint_paths([path])


def test_all_importers_produce_lint_clean_recipes(config, tmp_path):
    emit.write_tree(tmp_path / "out" / "hyprland", hyprland.import_hyprland(config, getenv).recipes)
    result = lint_dir(tmp_path / "out")
    assert result.files == len(list((tmp_path / "out").rglob("*.toml"))) > 10
    assert result.errors == [] and result.warnings == []


# ---------------------------------------------------------------- tldr

PAGE = '''\
# tar

> Archiving utility.
> More information: <https://example.org>.

- [c]reate an archive and write it to a [f]ile:

`tar cf {{path/to/target.tar}} {{path/to/file1 path/to/file2 ...}}`

- Show the first {{5}} lines, with a long option:

`head {{[-n|--lines]}} {{5}} {{path/to/file}}`

- Count matching lines in a file:

`grep {{pattern}} {{path/to/file}} | wc -l`

- Print an awk field:

`awk '{print}' {{path/to/file}}`

- Update the system:

`sudo apt update`
'''


@pytest.fixture
def pages(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    (root / "common").mkdir(parents=True)
    (root / "linux").mkdir()
    (root / "common" / "tar.md").write_text(PAGE, encoding="utf-8")
    (root / "common" / "ls.md").write_text("# ls\n\n- List files:\n\n`ls {{path/to/dir}}`\n", encoding="utf-8")
    (root / "linux" / "ls.md").write_text("# ls\n\n- List files, the linux way:\n\n`ls --color {{path/to/dir}}`\n", encoding="utf-8")
    (root / "common" / "nothere.md").write_text("# nothere\n\n- Do it:\n\n`nothere --now`\n", encoding="utf-8")
    (root / "common" / "git-log.md").write_text("# git-log\n\n- Show history:\n\n`git log --oneline`\n", encoding="utf-8")
    return root


def which(name: str) -> str | None:
    return f"/usr/bin/{name}" if name in {"tar", "ls", "head", "grep", "awk", "apt", "git", "sudo"} else None


def test_tldr_only_imports_pages_whose_command_is_installed(pages):
    ids = set(by_id(tldr.import_tldr(pages, which)))
    assert not any(i.startswith("tldr/nothere/") for i in ids)
    assert any(i.startswith("tldr/git-log/") for i in ids), "子指令頁以範例的第一個字（git）判斷"


def test_tldr_linux_page_wins_over_common(pages):
    recipes = tldr.import_tldr(pages, which).recipes
    ls = [r for r in recipes if r.id.startswith("tldr/ls/")]
    assert len(ls) == 1 and ls[0].source.ref == "tldr:linux/ls.md#1"
    assert ls[0].run.argv == ["ls", "--color", "{dir}"]


def test_tldr_placeholders_become_typed_slots(pages):
    recipes = by_id(tldr.import_tldr(pages, which))
    head = recipes["tldr/tar/show-the-first-5-lines-with"]
    assert head.run.argv == ["head", "--lines", "{arg_5}", "{file}"]
    assert head.slots["arg_5"].type == "int" and head.slots["arg_5"].default == 5
    assert head.slots["file"].type == "path" and head.slots["file"].required


def test_tldr_variadic_placeholder_is_one_string_slot_and_says_so(pages):
    tar = by_id(tldr.import_tldr(pages, which))["tldr/tar/create-an-archive-and-write-it"]
    assert tar.run.argv == ["tar", "cf", "{target_tar}", "{file1}"]
    assert tar.slots["file1"].type == "string"
    assert "多個值" in tar.explain.concept
    assert tar.slots["target_tar"].type == "path"
    assert tar.match.examples == ["create an archive and write it to a file"]


def test_tldr_pipe_uses_shell_and_plain_command_uses_argv(pages):
    recipes = by_id(tldr.import_tldr(pages, which))
    pipe = recipes["tldr/tar/count-matching-lines-in-a-file"]
    assert pipe.run.shell == "grep {pattern} {file} | wc -l" and pipe.run.argv is None
    assert recipes["tldr/tar/update-the-system"].run.argv == ["sudo", "apt", "update"]


def test_tldr_risk_is_conservative(pages):
    recipes = by_id(tldr.import_tldr(pages, which))
    assert recipes["tldr/tar/update-the-system"].risk.level == "sudo"
    assert recipes["tldr/tar/create-an-archive-and-write-it"].risk.level == "write"
    assert recipes["tldr/ls/list-files-the-linux-way"].risk.level == "read"


def test_tldr_literal_braces_that_look_like_slots_are_skipped_and_reported(pages):
    result = tldr.import_tldr(pages, which)
    assert not any(r.id.startswith("tldr/tar/print-an-awk") for r in result.recipes)
    assert any("{print}" in n for n in result.notes)


def test_tldr_source_ref_and_keywords(pages):
    r = by_id(tldr.import_tldr(pages, which))["tldr/tar/show-the-first-5-lines-with"]
    assert r.source.ref == "tldr:common/tar.md#2"
    assert r.source.type == "tldr" and r.trust == "imported" and r.requires.cmd == ["tar"]
    assert r.match.keywords[0] == "tar" and "--lines" in r.match.keywords


@pytest.fixture
def zh_pages(tmp_path: Path) -> Path:
    root = tmp_path / "pages_zh"
    (root / "common").mkdir(parents=True)
    (root / "common" / "tar.md").write_text(
        "# tar\n\n> 封存工具。\n\n"
        "- 建立封存檔並寫入檔案：\n\n`tar cf {{目標.tar}} {{檔案1 檔案2 ...}}`\n\n"
        "- 顯示前 {{5}} 行：\n\n`head {{[-n|--lines]}} {{5}} {{檔案}}`\n\n"
        "- 多出來的新範例：\n\n`tar --brand-new`\n\n"
        "- 計算符合的行數：\n\n`grep -c {{pattern}} {{path/to/file}}`\n",
        encoding="utf-8",
    )
    (root / "linux").mkdir()
    (root / "linux" / "ls.md").write_text("# ls\n\n- 列出檔案：\n\n`ls --other {{path/to/dir}}`\n", encoding="utf-8")
    return root


def test_tldr_paired_example_gets_chinese_title_summary_and_examples(pages, zh_pages):
    r = by_id(tldr.import_tldr(pages, which, zh_pages))["tldr/tar/create-an-archive-and-write-it"]
    assert r.title == "tar：建立封存檔並寫入檔案" and r.summary == "建立封存檔並寫入檔案"
    assert r.match.examples == ["建立封存檔並寫入檔案", "create an archive and write it to a file"]
    english = by_id(tldr.import_tldr(pages, which))["tldr/tar/create-an-archive-and-write-it"]
    assert (r.run, r.slots) == (english.run, english.slots), "run 與 slot 以英文頁為準"


def test_tldr_translated_placeholder_still_pairs(pages, zh_pages):
    r = by_id(tldr.import_tldr(pages, which, zh_pages))["tldr/tar/show-the-first-5-lines-with"]
    assert r.summary.startswith("顯示前") and r.run.argv[0] == "head"


def test_tldr_lagging_translation_does_not_pair(pages, zh_pages):
    recipes = by_id(tldr.import_tldr(pages, which, zh_pages))
    mismatched = recipes["tldr/tar/count-matching-lines-in-a-file"]
    assert mismatched.summary == "Count matching lines in a file"
    assert mismatched.match.examples == ["Count matching lines in a file"]


def test_tldr_without_zh_dir_is_english_only_and_says_so(pages, tmp_path):
    for zh in (None, tmp_path / "missing"):
        result = tldr.import_tldr(pages, which, zh)
        assert all(len(r.match.examples) == 1 for r in result.recipes)
        assert any("沒有 zh_TW" in n for n in result.notes)


def test_tldr_note_counts_pairings_and_unpairable_pages(pages, zh_pages):
    note = next(n for n in tldr.import_tldr(pages, which, zh_pages).notes if "zh_TW" in n)
    assert "2 頁有 zh_TW 版" in note and "2 份 recipe 配對" in note and "1 頁一個範例都配不上" in note


# ---------------------------------------------------------------- navi

CHEAT = '''\
% git, code

# Switch branch
git checkout <branch>

# Say hello (long command)
echo hello \\
  <name>

; a comment
$ branch: git branch | awk '{print $NF}' --- --column 1
'''


def test_navi_variable_lines_become_enum_slots_with_choices_cmd(tmp_path):
    (tmp_path / "git.cheat").write_text(CHEAT, encoding="utf-8")
    recipes = by_id(navi.import_navi([tmp_path]))
    switch = recipes["navi/git/switch-branch"]
    slot = switch.slots["branch"]
    assert slot.type == "enum" and slot.choices_cmd == ["sh", "-c", "git branch | awk '{print $NF}'"]
    assert switch.run.argv == ["git", "checkout", "{branch}"]
    assert switch.match.keywords[:2] == ["git", "code"]
    hello = recipes["navi/git/say-hello-long-command"]
    assert hello.run.argv == ["echo", "hello", "{name}"] and hello.slots["name"].type == "string"


def test_navi_skips_cheats_whose_command_is_not_installed_and_counts_them(tmp_path):
    (tmp_path / "pkg.cheat").write_text(
        "% pkg\n\n# Install with eopkg\neopkg install <pkg>\n\n# Install with zypper\nzypper in <pkg>\n\n"
        "# Update zypper\nzypper up\n\n# Say hi\necho hi\n",
        encoding="utf-8",
    )
    result = navi.import_navi([tmp_path], which=lambda c: "/usr/bin/echo" if c == "echo" else None)
    assert [r.id for r in result.recipes] == ["navi/pkg/say-hi"]
    note = next(n for n in result.notes if "沒有安裝" in n)
    assert "略過 3 個" in note and "zypper×2" in note and "eopkg×1" in note


def test_navi_with_no_cheats_says_so_plainly(tmp_path, capsys):
    result = navi.import_navi([tmp_path / "missing"])
    assert result.recipes == []
    assert "找不到任何 .cheat 檔" in result.notes[0] and str(tmp_path / "missing") in result.notes[0]


# ---------------------------------------------------------------- 寫出

def test_second_run_is_byte_identical(pages, tmp_path):
    out = tmp_path / "out"

    def snapshot():
        return {p.relative_to(out): p.read_bytes() for p in sorted(out.rglob("*.toml"))}

    emit.write_tree(out, tldr.import_tldr(pages, which).recipes)
    first = snapshot()
    emit.write_tree(out, tldr.import_tldr(pages, which).recipes)
    assert snapshot() == first and first


def test_rerun_removes_recipes_whose_source_disappeared(pages, tmp_path):
    out = tmp_path / "out"
    emit.write_tree(out, tldr.import_tldr(pages, which).recipes)
    (pages / "common" / "git-log.md").unlink()
    emit.write_tree(out, tldr.import_tldr(pages, which).recipes)
    assert not (out / "git-log").exists()


def test_failed_write_leaves_the_previous_output_and_no_temp_dir(pages, tmp_path):
    out = tmp_path / "out"
    recipes = tldr.import_tldr(pages, which).recipes
    emit.write_tree(out, recipes)
    before = sorted(p.name for p in out.rglob("*.toml"))
    with pytest.raises(ValueError):
        emit.write_tree(out, [*recipes, recipes[0]])
    assert sorted(p.name for p in out.rglob("*.toml")) == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out", "pages"]


def test_stale_temp_dirs_from_a_crash_are_cleaned_on_the_next_run(pages, tmp_path):
    out = tmp_path / "out"
    (tmp_path / ".out.new").mkdir()
    (tmp_path / ".out.new" / "junk.toml").write_text("x")
    emit.write_tree(out, tldr.import_tldr(pages, which).recipes)
    assert not (tmp_path / ".out.new").exists()


def test_refuses_to_replace_a_directory_that_holds_other_files(pages, tmp_path):
    out = tmp_path / "notes"
    out.mkdir()
    (out / "diary.txt").write_text("keep me")
    with pytest.raises(SystemExit):
        emit.write_tree(out, tldr.import_tldr(pages, which).recipes)
    assert (out / "diary.txt").read_text() == "keep me"


def test_written_files_load_back_as_the_same_recipes(pages, tmp_path):
    result = tldr.import_tldr(pages, which)
    emit.write_tree(tmp_path / "out", result.recipes)
    loaded = {i.recipe.id: i.recipe for i in lint.load_files(lint.toml_files([tmp_path / "out"])).loaded}
    assert loaded == by_id(result)


def test_cli_import_hyprland_writes_lint_clean_output(config, tmp_path, capsys):
    out = tmp_path / "hypr"
    assert main(["import", "hyprland", "--config", str(config), "--out", str(out)]) == 0
    assert "已寫入" in capsys.readouterr().out
    assert main(["recipe", "lint", str(out)]) == 0


def test_cli_import_missing_source_is_a_usage_error(tmp_path, capsys):
    assert main(["import", "tldr", "--pages", str(tmp_path), "--out", str(tmp_path / "o")]) == 2


# ---------------------------------------------------------------- shell 判斷

@pytest.mark.parametrize(
    ("command", "shell"),
    [
        ("tar xf {file}", False),
        (r"find . -name '*.pyc' -exec rm {} \;", False),
        ("echo 'a | b'", False),
        ("cat a | wc -l", True),
        ("echo hi > out.txt", True),
        ("echo $(date)", True),
        ('echo "$HOME"', True),
        ("ls *.txt", True),
        ("cd ~/src", True),
        ("FOO=1 make", True),
        ("make --jobs=4", False),
        ("cp file.{a,b}", True),
    ],
)
def test_needs_shell(command, shell):
    assert needs_shell(command) is shell


@pytest.mark.parametrize(
    ("command", "risk"),
    [
        ("ls -la {dir}", "read"),
        ("grep foo {file} | wc -l", "read"),
        ("cat {file} > copy", "write"),
        ("find . -delete", "write"),
        ("sudo ls", "sudo"),
        ("docker run --help", "read"),
        ("rm {file}", "write"),
    ],
)
def test_infer_risk(command, risk):
    assert infer_risk(command) == risk


def test_to_form_falls_back_to_shell_when_argv_would_lose_information():
    assert to_form("echo ''").shell == "echo ''"
    assert to_form("ls {dir}").argv == ["ls", "{dir}"]


def test_the_config_answer_points_at_the_bind_lines_with_a_real_example(tmp_path):
    """2026-12-07 #57：「那怎麼改快捷鍵」→ 模型把 hyprland.conf 的 bind = … echo >> 進 Lua 設定檔。"""
    from datetime import datetime
    from pod_assistant.importers import hyprland as hy
    src = 'local mainMod = "SUPER"\n\nhl.bind(mainMod .. " + Q", hl.dsp.exec_cmd("kitty"))\nhl.bind(mainMod .. " + E", hl.dsp.exec_cmd("dolphin"))\n'
    cfg = tmp_path / "hyprland.lua"
    cfg.write_text(src, encoding="utf-8")
    r = hy.config_recipe(cfg, src, hy.parse_binds(src).binds, datetime(2026, 12, 7))
    assert r is not None and r.id == "hyprland-bind/config"
    assert (r.answer.data["first"], r.answer.data["last"], r.answer.data["example_line"]) == (3, 4, 3)
    assert r.answer.data["example"] == 'hl.bind(mainMod .. " + Q", hl.dsp.exec_cmd("kitty"))'
    assert "Lua" in r.answer.say[-1].text and r.answer.offer.run.risk == "read"


def test_tldr_key_examples_become_answers_not_commands(tmp_path):
    common = tmp_path / "common"
    common.mkdir()
    (common / "vim.md").write_text("# vim\n\n> Editor.\n\n- Save and quit the current buffer:\n\n`{{<Esc><:>wq<Enter>|<Esc><Z><Z>}}`\n\n- Open a file:\n\n`vim {{path/to/file}}`\n")
    recipes = by_id(tldr.import_tldr(tmp_path, lambda c: "/usr/bin/" + c))
    keys = recipes["tldr/vim/save-and-quit-the-current-buffer"]
    assert keys.kind == "answer" and "<Esc><:>wq<Enter> 或 <Esc><Z><Z>" in keys.answer.say[0].text
    assert recipes["tldr/vim/open-a-file"].kind == "command"


def test_a_git_subcommand_page_needs_that_subcommand():
    """#322：tldr 的 git-undo 是 git-extras 的；這台的 git 沒有 undo，原本照樣匯入、提案 git undo。"""
    from pathlib import Path
    from pod_assistant.importers import tldr
    def page(name, cmd):
        return tldr.Page("common", name, Path(name), (tldr.Example(1, "d", cmd),))
    which = lambda c: "/usr/bin/git" if c == "git" else None
    subs = lambda: frozenset({"commit", "reset"})
    assert tldr.page_command(page("git-undo", "git undo"), which, subs) is None
    assert tldr.page_command(page("git-commit", "git commit -m {{message}}"), which, subs) == "git"
    assert tldr.page_command(page("git-commit", "git commit"), which, lambda: None) == "git"   # 查不到就照舊
