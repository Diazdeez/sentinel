from agents import project_analysis_agent


class _Message:
    content = "Batch analysis summary."


class _Response:
    message = _Message()


def test_analyzes_all_project_text_files_in_bounded_batches(tmp_path, monkeypatch):
    observed_prompts = []

    def fake_chat(**kwargs):
        observed_prompts.append(kwargs["messages"][1]["content"])
        return _Response()

    monkeypatch.setattr(project_analysis_agent, "chat", fake_chat)
    for index in range(7):
        (tmp_path / f"module_{index}.py").write_text(
            f"def module_{index}(): return 'unique-content-{index}'",
            encoding="utf-8",
        )
    (tmp_path / "credentials.txt").write_text(
        "never include this secret",
        encoding="utf-8",
    )
    private = tmp_path / ".ssh"
    private.mkdir()
    (private / "config").write_text(
        "never include this private config",
        encoding="utf-8",
    )
    generated = tmp_path / ".pytest_tmp"
    generated.mkdir()
    (generated / "fixture.py").write_text(
        "generated fixture",
        encoding="utf-8",
    )

    result = project_analysis_agent.analyze_workspace(
        tmp_path,
        "Deeply analyze this project",
    )

    assert len(observed_prompts) == 2
    for index in range(7):
        assert f"unique-content-{index}" in "\n".join(observed_prompts)
    assert "never include this secret" not in "\n".join(observed_prompts)
    assert "never include this private config" not in "\n".join(observed_prompts)
    assert "generated fixture" not in "\n".join(observed_prompts)
    assert "Source/text files analyzed: 7" in result
    assert "Deeply analyze this project" in result


def test_analysis_refuses_protected_system_roots(tmp_path, monkeypatch):
    monkeypatch.setattr(
        project_analysis_agent.ProjectWorkspace,
        "_is_protected",
        staticmethod(lambda path: True),
    )

    try:
        project_analysis_agent.analyze_workspace(tmp_path, "analyze")
        assert False, "protected root should not be analyzed"
    except project_analysis_agent.ProjectWorkspaceError:
        pass
