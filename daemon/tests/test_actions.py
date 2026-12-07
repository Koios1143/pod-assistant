

def test_a_how_question_confirms_a_write_that_would_run_without_asking():
    from pod_assistant.actions import ASKS_HOW, Gate, gate
    assert gate("curated", "write", "never") is Gate.AUTO
    assert gate("curated", "write", "never", asked_how=True) is Gate.CONFIRM
    assert gate("curated", "read", "never", asked_how=True) is Gate.AUTO  # 唯讀照樣直接查
    assert ASKS_HOW.search("怎麼改預設瀏覽器") and not ASKS_HOW.search("打開瀏覽器")
