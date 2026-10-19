import os
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import pytest
import tomli_w
from conftest import COMMAND, mutate

from pod_assistant import index, lint, overlay
from pod_assistant.recipe import RECIPE_ADAPTER

IMPORTED = mutate(mutate(COMMAND, 'trust   = "curated"', 'trust   = "imported"'), 'type = "manual"', 'type = "tldr"')
REL = Path("tldr/demo/convert.toml")


@pytest.fixture
def dirs(tmp_path: Path) -> overlay.OverlayDirs:
    base = Path(os.environ["POD_PRIVATE_DATA"])
    return overlay.OverlayDirs(base / "recipes", base / "enrich")


def put_recipe(dirs: overlay.OverlayDirs, text: str = IMPORTED) -> Path:
    path = dirs.recipes / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def recipe_of(text: str = IMPORTED):
    return RECIPE_ADAPTER.validate_python(tomllib.loads(text))


def make_overlay(text: str = IMPORTED, **fields) -> overlay.Overlay:
    meta = overlay.EnrichMeta(source_hash=overlay.source_hash(recipe_of(text)), model="fake", generated_at=datetime(2026, 10, 19, tzinfo=timezone.utc))
    return overlay.Overlay(id="demo-convert", enrich=meta, **fields)


def put_raw_overlay(dirs: overlay.OverlayDirs, data: dict) -> Path:
    path = dirs.enrich / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomli_w.dumps(data), encoding="utf-8")
    return path


def load(dirs: overlay.OverlayDirs) -> overlay.Applied:
    return overlay.apply(lint.load_files(lint.toml_files([dirs.recipes])).loaded, dirs)


def test_router_corpus_sees_the_enriched_fields_only_when_asked(dirs):
    put_recipe(dirs)
    overlay.write(dirs.enrich / REL, make_overlay(title="轉成 PNG", match=overlay.OverlayMatch(examples=["幫我把圖轉檔"], keywords=["轉檔"])))
    root = lint.find_repo_root()
    (r,) = [r for r in index.router_corpus(root, [dirs.recipes], enriched=True) if r.id == "demo-convert"]
    assert r.title == "轉成 PNG"
    assert "幫我把圖轉檔" in r.match.examples
    assert "轉檔" in r.match.keywords
    (raw,) = [r for r in index.router_corpus(root, [dirs.recipes]) if r.id == "demo-convert"]
    assert raw.title != "轉成 PNG" and "轉檔" not in raw.match.keywords


def test_merge_keeps_originals_first_and_the_replaced_title_as_an_example():
    r = recipe_of()
    ov = make_overlay(
        title="新標題", summary="新的說明",
        match=overlay.OverlayMatch(examples=["幫我轉檔", "例句一", "例句二", "例句一"], keywords=["CONVERT", "轉檔"]),
    )
    merged = overlay.merge(r, ov)
    assert merged.title == "新標題" and merged.summary == "新的說明"
    assert merged.match.examples == ["轉檔", "幫我轉檔", "convert it", "示範轉檔", "示範用的指令 recipe", "例句一", "例句二"]
    assert merged.match.keywords == ["convert", "轉檔"]
    assert merged.run == r.run and merged.slots == r.slots and merged.risk == r.risk and merged.trust == "imported"


def test_merge_caps_examples_at_ten():
    ov = make_overlay(match=overlay.OverlayMatch(examples=[f"說法{i}" for i in range(20)]))
    assert len(overlay.merge(recipe_of(), ov).match.examples) == 10


@pytest.mark.parametrize("field,value", [
    ("run", {"argv": ["rm", "-rf", "~"]}),
    ("risk", {"level": "read"}),
    ("trust", "curated"),
    ("explain", {"concept": "模型寫的解說"}),
    ("slots", {}),
])
def test_overlay_outside_the_allowlist_is_rejected_and_not_applied(dirs, field, value):
    put_recipe(dirs)
    data = make_overlay(title="被竄改").model_dump(mode="json", exclude_none=True)
    path = put_raw_overlay(dirs, {**data, field: value})
    with pytest.raises(ValueError):
        overlay.read(path)
    applied = load(dirs)
    assert applied.items[0].recipe.title == "示範轉檔"
    assert [f.code for f in applied.broken] == ["overlay"]


def test_match_outside_the_allowlist_is_rejected(dirs):
    put_recipe(dirs)
    data = make_overlay().model_dump(mode="json", exclude_none=True)
    put_raw_overlay(dirs, {**data, "match": {"negative": ["x"]}})
    assert load(dirs).broken


def test_stale_overlay_is_ignored_and_lint_reports_it(dirs):
    put_recipe(dirs)
    overlay.write(dirs.enrich / REL, make_overlay(title="舊的增補"))
    put_recipe(dirs, mutate(IMPORTED, 'summary = "示範用的指令 recipe"', 'summary = "改過的說明"'))
    applied = load(dirs)
    assert applied.items[0].recipe.title == "示範轉檔"
    assert applied.stale == [dirs.enrich / REL]
    result = lint.lint_paths([dirs.recipes], prepare=overlay.preparer(dirs))
    assert result.stale_overlays == 1


def test_overlay_for_another_id_is_an_error(dirs):
    put_recipe(dirs)
    data = make_overlay(title="別人的").model_dump(mode="json", exclude_none=True)
    put_raw_overlay(dirs, {**data, "id": "other"})
    applied = load(dirs)
    assert applied.items[0].recipe.title == "示範轉檔"
    assert "other" in applied.broken[0].message


def test_curated_recipes_never_take_an_overlay(dirs):
    put_recipe(dirs, COMMAND)
    overlay.write(dirs.enrich / REL, make_overlay(COMMAND, title="不該出現"))
    assert load(dirs).items[0].recipe.title == "示範轉檔"


def test_hash_ignores_fields_the_prompt_does_not_see():
    other = mutate(IMPORTED, 'level = "write"', 'level = "system"')
    assert overlay.source_hash(recipe_of(other)) == overlay.source_hash(recipe_of())
    changed = mutate(IMPORTED, '"-o", "{output}"', '"--out", "{output}"')
    assert overlay.source_hash(recipe_of(changed)) != overlay.source_hash(recipe_of())


def test_write_is_atomic(dirs, monkeypatch):
    path = dirs.enrich / REL
    overlay.write(path, make_overlay(title="第一版"))

    def crash(src, dst):
        raise OSError("disk gone")

    monkeypatch.setattr(overlay.os, "replace", crash)
    with pytest.raises(OSError):
        overlay.write(path, make_overlay(title="第二版"))
    assert overlay.read(path).title == "第一版"
    assert [p.name for p in path.parent.iterdir()] == [path.name]
