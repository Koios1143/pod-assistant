from pod_assistant.contextroute import drop_mismatched, mismatched, selected_mime
from pod_assistant.recipe import RECIPE_ADAPTER


def recipe(rid, mime=None):
    d = {"schema": 1, "id": rid, "kind": "answer", "title": rid, "summary": "s", "trust": "curated", "source": {"type": "manual"},
         "match": {"examples": ["a"], "keywords": ["a"]}, "answer": {"say": [{"tag": "report", "text": "x"}]}}
    if mime:
        d["match"]["context"] = {"mime": mime}
    return RECIPE_ADAPTER.validate_python(d)


def test_a_recipe_for_another_file_type_is_dropped():
    # #147：「解壓縮這個」選的是 .tar.gz 時，unzip 不該被召回（r011／r012 同一句話）
    rs = {"unzip": recipe("unzip", ["application/zip"]), "any": recipe("any"), "img": recipe("img", ["image/*"])}
    ranked = [("unzip", 30.0), ("any", 20.0), ("img", 10.0)]
    assert [r for r, _ in drop_mismatched(ranked, rs, {"selection.file": "/x/data.tar.gz"})] == ["any"]
    assert [r for r, _ in drop_mismatched(ranked, rs, {"selection.file": "/x/hw3.zip"})] == ["unzip", "any"]
    assert [r for r, _ in drop_mismatched(ranked, rs, {"clipboard.file": "/x/a.png"})] == ["any", "img"]
    assert drop_mismatched(ranked, rs, {}) == ranked  # 沒選檔案：不過濾
    assert not mismatched(rs["unzip"], {"selection.file": "/x/noext"})  # 看不出格式：不過濾
    assert selected_mime({"selection.file": "/x/a.zip"}) == "application/zip"
