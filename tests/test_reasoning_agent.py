from types import SimpleNamespace

from agents import reasoning_agent


def test_deep_analysis_uses_larger_output_budget(monkeypatch):
    observed = {}

    def fake_chat(**kwargs):
        observed.update(kwargs)
        return iter([
            SimpleNamespace(message=SimpleNamespace(content="Detailed ")),
            SimpleNamespace(message=SimpleNamespace(content="analysis.")),
        ])

    monkeypatch.setattr(reasoning_agent, "chat", fake_chat)

    answer = reasoning_agent.run("Analyze this project", max_tokens=1800)

    assert answer == "Detailed analysis."
    assert observed["options"]["num_predict"] == 1800


def test_ordinary_reasoning_keeps_default_output_budget(monkeypatch):
    observed = {}

    def fake_chat(**kwargs):
        observed.update(kwargs)
        return iter([SimpleNamespace(message=SimpleNamespace(content="Answer."))])

    monkeypatch.setattr(reasoning_agent, "chat", fake_chat)

    reasoning_agent.run("What is a project?", max_tokens=250)

    assert observed["options"]["num_predict"] == 250
