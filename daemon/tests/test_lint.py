from pathlib import Path

import pytest

from conftest import ANSWER, COMMAND, PLAYBOOK, mutate
from pod_assistant import lint
from pod_assistant.recipe import RECIPE_ADAPTER, recipe_json_schema

REPO = Path(__file__).resolve().parents[2]


def codes(result: lint.LintResult, severity: str | None = None) -> list[str]:
    return [f.code for f in result.findings if severity in (None, f.severity)]


@pytest.mark.parametrize("text", [COMMAND, PLAYBOOK, ANSWER])
def test_valid_fixtures_are_clean(write, text):
    assert lint.lint_paths([write("ok.toml", text)]).findings == []


def test_shipped_recipes_have_no_errors():
    result = lint.lint_paths([REPO / "recipes"], reference_roots=[REPO / "recipes"])
    assert result.errors == []
    assert result.files == len(list((REPO / "recipes").rglob("*.toml")))


def test_toml_syntax_error_is_a_finding(write):
    result = lint.lint_paths([write("bad.toml", "id = ")])
    assert codes(result) == ["toml-syntax"]


@pytest.mark.parametrize(
    ("text", "loc"),
    [
        (mutate(COMMAND, 'keywords = ["convert"]', ""), "match.keywords"),
        (mutate(COMMAND, '"convert it"]', '"convert it", "x"]\nexamples2 = 1'), "match.examples2"),
        (mutate(COMMAND, '["轉檔", "幫我轉檔", "convert it"]', '["轉檔", "幫我轉檔"]'), "match.examples"),
        (mutate(COMMAND, "trust   = ", "trusted = "), "trusted"),
        (mutate(COMMAND, 'id      = "demo-convert"', 'id      = "Demo Convert"'), "id"),
        (mutate(COMMAND, 'argv = ["tool",', 'shell = "x"\nargv = ["tool",'), "run"),
        (mutate(COMMAND, "[run]\n", "[run]\nshell = \"a\"\n").replace('argv = ["tool", {', 'xargv = ["tool", {'), "run.xargv"),
        (mutate(COMMAND, 'type    = "path"\ndefault', 'type    = "int"\ndefault'), "slots.output.default"),
    ],
)
def test_shape_errors_carry_a_location(write, text, loc):
    result = lint.lint_paths([write("bad.toml", text)])
    assert codes(result, "error")
    assert loc in [f.loc for f in result.findings], [(f.loc, f.message) for f in result.findings]


def test_examples_limit_is_ten(write):
    many = ", ".join(f'"句子{i}"' for i in range(11))
    text = mutate(COMMAND, '["轉檔", "幫我轉檔", "convert it"]', f"[{many}]")
    assert "match.examples" in [f.loc for f in lint.lint_paths([write("a.toml", text)]).findings]


def test_neither_argv_nor_shell_is_rejected(write):
    text = mutate(COMMAND, 'argv = ["tool", { if = "width", argv = ["-w", "{width}"] }, "-o", "{output}", "{input}"]', "")
    assert codes(lint.lint_paths([write("a.toml", text)]), "error")


def test_enum_needs_exactly_one_choice_source(write):
    base = mutate(COMMAND, "[slots.width]\ntype = \"int\"", '[slots.width]\ntype = "enum"')
    assert "schema" in codes(lint.lint_paths([write("none.toml", base)]))
    both = base + 'choices = ["a"]\nchoices_cmd = ["ls"]\n'
    both = mutate(both, '[slots.width]\ntype = "enum"', '[slots.width]\ntype = "enum"\nchoices = ["a"]\nchoices_cmd = ["ls"]')
    assert "schema" in codes(lint.lint_paths([write("both.toml", both)]))
    ok = mutate(base, 'type = "enum"', 'type = "enum"\nchoices_cmd = ["ls"]')
    assert lint.lint_paths([write("ok.toml", ok)]).findings == []


@pytest.mark.parametrize(
    ("text", "code", "loc"),
    [
        (mutate(COMMAND, '"-o", "{output}"', '"-o", "{outptu}"'), "template-ref", "run.argv.3"),
        (mutate(COMMAND, "{input|dir}", "{input|parent}"), "template-filter", "slots.output.default"),
        (mutate(COMMAND, '{ if = "width"', '{ if = "height"'), "if-slot", "run.argv.1.if"),
        (mutate(PLAYBOOK, "找到 {name}", "找到 {nmae}"), "template-ref", "conclusions.found.say.0.text"),
        (mutate(PLAYBOOK, "看看 {name}", "看看 {statuz}"), "template-ref", "steps.3.focus"),
        (mutate(ANSWER, "按 {keys}", "按 {key}"), "template-ref", "answer.say.0.text"),
        (mutate(PLAYBOOK, 'goto = "found" },\n  { all', 'goto = "gone" },\n  { all'), "goto", "steps.2.cases.0.goto"),
        (mutate(PLAYBOOK, 'inputs = ["status"]', 'inputs = ["later"]'), "var-order", "steps.3.inputs.0"),
        (mutate(PLAYBOOK, 'slot = "name"', 'slot = "nobody"'), "ask-slot", "steps.1.slot"),
        (mutate(PLAYBOOK, '{ var = "status", match = "^{name}', '{ var = "nope", match = "^{name}'), "var-order", "steps.2.cases.0.var"),
        (mutate(PLAYBOOK, 'match = "^{name}', 'match = "(^{name}'), "regex", "steps.2.cases.0.match"),
        (mutate(COMMAND, 'level = "write"', 'level = "sudo"\nconfirm = "never"'), "sudo-never", "risk.confirm"),
        (mutate(COMMAND, 'trust   = "curated"', 'trust   = "imported"').replace('level = "write"', 'level = "write"\nconfirm = "never"'), "untrusted-never", "risk.confirm"),
        (mutate(COMMAND, 'type = "manual"', 'type = "tldr"'), "generated-at", "source"),
        (mutate(COMMAND, '"-w" = "寬度"', '"--bogus" = "寬度"'), "explain-arg", "explain.args.--bogus"),
        (mutate(PLAYBOOK, 'fix = { argv = ["tool", "fix", "{name}"], risk = "system" }', 'fix = { recipe = "ghost" }'), "fix-recipe", "conclusions.found.fix.recipe"),
        (mutate(COMMAND, '[risk]\nlevel = "write"\n', ""), "missing-risk", ""),
        (mutate(COMMAND, 'ask      = "要轉哪個檔？"\n', ""), "slot-unfillable", "slots.input"),
        (mutate(COMMAND, 'ask      = "要轉哪個檔？"', 'from = ["window.cwd_pick"]'), "cwd-pick-glob", "slots.input.from"),
        (mutate(PLAYBOOK, "[conclusions.found]", "[conclusions.orphan]\nsay = [{ tag = \"report\", text = \"x\" }]\n\n[conclusions.found]"), "unused-conclusion", "conclusions.orphan"),
        (mutate(PLAYBOOK, "[[steps]]\ndo = \"ask\"", "[[steps]]\ndo = \"collect\"\nvar = \"status\"\nargv = [\"x\"]\n\n[[steps]]\ndo = \"ask\""), "var-redefined", "steps.1.var"),
    ],
)
def test_each_check_fires(write, text, code, loc):
    result = lint.lint_paths([write("bad.toml", text)])
    assert (code, loc) in [(f.code, f.loc) for f in result.findings], [(f.code, f.loc) for f in result.findings]


def test_regex_quantifiers_and_shell_vars_are_not_refs(write):
    text = mutate(PLAYBOOK, "[[steps]]\ndo = \"ask\"", '[[steps]]\ndo = "run"\nshell = "echo ${HOME} {not_a_ref_digit}"\nrisk = "read"\n\n[[steps]]\ndo = "ask"')
    findings = [f for f in lint.lint_paths([write("a.toml", text)]).findings if f.code == "template-ref"]
    assert [f.message for f in findings] == ["模板引用了不存在的名稱 {not_a_ref_digit}"]


def test_slot_ref_inside_regex_resolves_against_slots(write):
    text = mutate(PLAYBOOK, "^{name}", "^{ghost}")
    result = lint.lint_paths([write("a.toml", text)])
    assert "template-ref" in codes(result)
    assert "regex" not in codes(result)


def test_same_layer_duplicate_ids_are_errors(write):
    a, b = write("a/one.toml", COMMAND), write("b/two.toml", COMMAND)
    findings = lint.lint_paths([a, b]).findings
    assert [(f.code, f.path) for f in findings] == [("duplicate-id", b)]


def test_private_recipe_overrides_shared_without_error(write):
    shared = write("recipes/one.toml", COMMAND)
    private = write("private_data/recipes/learned/one.toml", COMMAND)
    assert lint.lint_paths([shared, private]).findings == []


def test_two_private_duplicates_still_error(write):
    a = write("private_data/recipes/a.toml", COMMAND)
    b = write("private_data/recipes/b.toml", COMMAND)
    assert codes(lint.lint_paths([a, b])) == ["duplicate-id"]


def test_fix_recipe_resolves_against_reference_roots(write):
    fix = mutate(PLAYBOOK, 'fix = { argv = ["tool", "fix", "{name}"], risk = "system" }', 'fix = { recipe = "demo-convert" }')
    target = write("t/play.toml", fix)
    other = write("ref/convert.toml", COMMAND)
    assert "fix-recipe" in codes(lint.lint_paths([target]))
    assert lint.lint_paths([target], reference_roots=[other.parent]).findings == []


def test_json_schema_matches_the_models():
    schema = recipe_json_schema()
    assert schema["$schema"].startswith("https://json-schema.org/")
    committed = (REPO / "schema" / "recipe.schema.json").read_text(encoding="utf-8")
    import json

    assert json.loads(committed) == schema, "schema/recipe.schema.json 過期了，請重新執行 pod-dev recipe schema"


def test_models_round_trip_aliases():
    import tomllib

    recipe = RECIPE_ADAPTER.validate_python(tomllib.loads(COMMAND))
    dumped = recipe.model_dump(by_alias=True, exclude_none=True)
    assert dumped["run"]["argv"][1] == {"if": "width", "argv": ["-w", "{width}"]}
    assert dumped["schema"] == 1


def test_imported_recipe_may_have_one_example_but_curated_may_not(write):
    one = '["轉檔"]'
    imported = mutate(mutate(COMMAND, '["轉檔", "幫我轉檔", "convert it"]', one), 'trust   = "curated"', 'trust   = "imported"')
    imported = mutate(imported, 'type = "manual"', 'type = "tldr"\ngenerated_at = 2026-01-01T00:00:00+08:00')
    result = lint.lint_paths([write("imp.toml", imported)])
    assert result.errors == []
    assert result.awaiting_examples == 1
    curated = mutate(COMMAND, '["轉檔", "幫我轉檔", "convert it"]', one)
    assert "examples-count" in codes(lint.lint_paths([write("cur.toml", curated)]), "error")
