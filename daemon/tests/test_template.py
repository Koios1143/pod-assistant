import re
import shlex

import pytest

from pod_assistant.recipe import ConditionalArgv
from pod_assistant.template import Unbound, refs, render_argv, render_regex, render_shell, render_text


def test_filters_on_paths():
    scope = {"input": "/home/k/proj/logo.svg", "bare": "logo", "dotfile": "/home/k/.bashrc", "rel": "a.tar.gz"}
    assert render_text("{input|dir}/{input|stem}.png", scope) == "/home/k/proj/logo.png"
    assert render_text("{input|name} {input|ext}", scope) == "logo.svg svg"
    assert render_text("{bare|ext}|{bare|stem}|{bare|dir}", scope) == "|logo|."
    assert render_text("{dotfile|stem} {dotfile|ext}", scope) == ".bashrc "
    assert render_text("{rel|stem} {rel|ext}", scope) == "a.tar gz"


def test_unbound_ref_names_the_slot():
    with pytest.raises(Unbound) as exc:
        render_text("{missing}", {})
    assert exc.value.name == "missing"


def test_shell_vars_and_regex_quantifiers_are_not_refs():
    assert [r.name for r in refs("echo ${HOME} a{2,3} {x|dir}")] == ["x"]
    assert render_text("echo ${HOME} a{2,3}", {}) == "echo ${HOME} a{2,3}"


def test_argv_keeps_each_value_one_element_and_drops_unfilled_conditionals():
    items = ["tool", ConditionalArgv.model_validate({"if": "width", "argv": ["-w", "{width}"]}), "-o", "{out}"]
    assert render_argv(items, {"out": "my file; rm -rf ~.png"}) == ["tool", "-o", "my file; rm -rf ~.png"]
    assert render_argv(items, {"out": "o.png", "width": 512}) == ["tool", "-w", "512", "-o", "o.png"]
    assert render_argv(items, {"out": "o.png", "width": ""}) == ["tool", "-o", "o.png"]


def test_shell_values_are_quoted():
    cmd = render_shell("nmcli connection delete id {ssid} && echo {n}", {"ssid": "Lab WiFi'; reboot", "n": 3})
    assert shlex.split(cmd) == ["nmcli", "connection", "delete", "id", "Lab WiFi'; reboot", "&&", "echo", "3"]


def test_regex_values_are_escaped():
    pattern = render_regex(r"(?m)^{ssid}\s", {"ssid": "a.b(c)"})
    assert re.search(pattern, "a.b(c)  80")
    assert not re.search(pattern, "aXb(c)  80")


def test_bool_renders_lowercase():
    assert render_text("{flag}", {"flag": True}) == "true"
