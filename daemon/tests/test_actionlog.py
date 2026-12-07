def test_dry_run_routing_goes_to_stderr_not_a_file(capsys):
    import json as _json
    from pod_assistant.actionlog import RoutingRecord, StderrLog
    StderrLog().append(RoutingRecord(ts="t", query="誰在用 8080", fts=[], sem=None, stage1={}, judge=None, outcome={"kind": "nomatch"}))
    line = capsys.readouterr().err.strip()
    assert line.startswith("route ") and _json.loads(line[6:])["query"] == "誰在用 8080"
