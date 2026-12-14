from app import engine


def test_same_origin_safety():
    root = "http://127.0.0.1:8010/"
    assert engine.normalized("/orders", root) == "http://127.0.0.1:8010/orders"
    assert engine.normalized("https://attacker.example/", root) is None
    assert engine.normalized("/logout", root) is None


def test_action_allowlist():
    root = "http://127.0.0.1:8010/"
    engine.validate_steps([{"action": "navigate", "url": root},
                           {"action": "assert_http_status", "max": 399}], root)
    for steps in [
        [{"action": "python_exec", "source": "print('unsafe')"}],
        [{"action": "navigate", "url": "https://another-host.example"}],
        [{"action": "click", "selector": ""}],
    ]:
        try:
            engine.validate_steps(steps, root)
        except ValueError:
            continue
        raise AssertionError("Dangerous or invalid action must be rejected")


def test_case_templates():
    page = {"url": "http://127.0.0.1:8010/orders", "title": "Orders",
            "headings": ["My orders"],
            "controls": [{"tag": "input", "id": "filter", "name": "", "testid": ""}]}
    cases = engine.case_templates(page)
    assert len(cases) == 3
    assert cases[0]["steps"][0]["action"] == "navigate"
    assert cases[2]["steps"][1]["selector"] == "#filter"


def test_numeric_metric_validation():
    root = "http://127.0.0.1:8010/"
    engine.validate_steps([{"action": "navigate", "url": root},
        {"action": "assert_metric_numeric", "key": "orders", "min": 0, "max": 100}], root)
    try:
        engine.validate_steps([{"action": "assert_metric_numeric", "key": "orders"}], root)
    except ValueError:
        pass
    else:
        raise AssertionError("Numeric metric must have limits")
