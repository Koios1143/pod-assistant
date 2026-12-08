def test_x11_only_tools_are_flagged_on_wayland():
    from pod_assistant.brain import _x11_only_warning
    from pod_assistant.executor import Argv
    xr = [Argv(("xrandr", "--output", "LVDS1", "--brightness", "0.5"))]
    assert _x11_only_warning(xr, lambda: True) == "xrandr 是 X11 的工具，這台用的是 Wayland，多半沒有作用。"
    assert _x11_only_warning(xr, lambda: False) is None
    assert _x11_only_warning([Argv(("brightnessctl", "set", "50%"))], lambda: True) is None


def test_an_imported_ask_says_the_value_is_an_example():
    from pod_assistant.brain import _ask_text
    from pod_assistant.recipe import StringSlot
    assert _ask_text("hello", StringSlot(type="string", ask="請提供 Hello world")) == "要填什麼？（範例是「Hello world」）"
    assert _ask_text("p", StringSlot(type="string", ask="要查哪個套件？")) == "要查哪個套件？"


def test_an_imported_ask_names_what_to_fill_in():
    """2026-12-08 #188：「要填什麼？（範例是 path/to/source）」看不出要填哪個。"""
    from pod_assistant.brain import _ask_text
    from pod_assistant.recipe import PathSlot, StringSlot
    assert _ask_text("source", PathSlot(type="path", ask="請提供 path/to/source")) == "來源是哪個？（範例寫的是「path/to/source」）"
    assert _ask_text("existing_directory", PathSlot(type="path", ask="請提供 path/to/dir")) == "已存在的資料夾是哪個？（範例寫的是「path/to/dir」）"
    assert _ask_text("package_name", StringSlot(type="string", ask="請提供 vim")) == "套件名稱是哪個？（範例寫的是「vim」）"
    assert _ask_text("sdxy", StringSlot(type="string", ask="請提供 /dev/sdXY")).startswith("要填什麼？")  # 認不得的名稱照舊
