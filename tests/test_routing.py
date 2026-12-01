import json

import core.brain as brain


class _Message:
    content = '{"route":"coding","confidence":0.95}'


class _Response:
    message = _Message()


def test_semantic_route_accepts_valid_json(monkeypatch):
    monkeypatch.setattr(brain, "ollama_chat", lambda **kwargs: _Response())

    assert brain._semantic_route("refactor this parser") == "coding"


def test_semantic_route_handles_invalid_model_json(monkeypatch):
    class InvalidResponse:
        message = type("Message", (), {"content": "not json"})()

    monkeypatch.setattr(brain, "ollama_chat", lambda **kwargs: InvalidResponse())

    assert brain._semantic_route("anything") == "reasoning"


def test_semantic_route_rejects_low_confidence(monkeypatch):
    class LowConfidence:
        message = type(
            "Message",
            (),
            {"content": json.dumps({"route": "computer", "confidence": 0.2})},
        )()

    monkeypatch.setattr(brain, "ollama_chat", lambda **kwargs: LowConfidence())

    assert brain._semantic_route("open a window") == "reasoning"


def test_normalize_command_handles_polite_and_indirect_requests():
    assert brain.normalize_command("Would you mind opening Downloads?") == (
        "open Downloads?"
    )
    assert brain.normalize_command("I'd like you to find report.pdf, please") == (
        "find report.pdf"
    )
    assert brain.normalize_command("Can I ask you to check system status?") == (
        "check system status?"
    )
