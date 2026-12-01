from computer.project_workspace import (
    ProjectWorkspace,
    ProjectWorkspaceError,
)


def test_project_workspace_rejects_missing_folder(tmp_path):
    missing = tmp_path / "missing"
    try:
        ProjectWorkspace(missing)
        assert False, "missing folder should be rejected"
    except ProjectWorkspaceError:
        pass


def test_lists_and_reads_nested_hidden_and_unknown_files(tmp_path):
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / ".hidden.txt").write_text("hidden contents", encoding="utf-8")
    (nested / "large.bin").write_bytes(b"\x00\x01binary-data")
    (nested / "notes.unknown").write_text("unknown text contents", encoding="utf-8")

    workspace = ProjectWorkspace(tmp_path)
    files = workspace.list_readable_files()
    relative_paths = {entry["path"] for entry in files}

    assert "nested/.hidden.txt" in relative_paths
    assert "nested/large.bin" in relative_paths
    assert "nested/notes.unknown" in relative_paths
    assert "hidden contents" in workspace.read_file("nested/.hidden.txt")
    assert "unknown text contents" in workspace.read_file("nested/notes.unknown")
    assert "Binary file content encoded in Base64" in workspace.read_file("nested/large.bin")


def test_searches_nested_file_contents(tmp_path):
    nested = tmp_path / "one" / "two"
    nested.mkdir(parents=True)
    (nested / "find-me.conf").write_text(
        "Sentinel nested content marker",
        encoding="utf-8",
    )

    workspace = ProjectWorkspace(tmp_path)
    matches, scanned, incomplete = workspace.search_readable_files("nested content")

    assert incomplete is False
    assert scanned >= 1
    assert any(match["path"] == "one/two/find-me.conf" for match in matches)


def test_search_reuses_cached_inventory(tmp_path, monkeypatch):
    target = tmp_path / "cached.txt"
    target.write_text("cached searchable content", encoding="utf-8")
    workspace = ProjectWorkspace(tmp_path)
    entries = workspace.list_readable_files()
    monkeypatch.setattr(
        workspace,
        "list_readable_files",
        lambda: (_ for _ in ()).throw(AssertionError("unexpected rescan")),
    )

    matches, scanned, incomplete = workspace.search_readable_files(
        "searchable",
        entries=entries,
    )

    assert scanned == 1
    assert incomplete is False
    assert [match["path"] for match in matches] == ["cached.txt"]


def test_content_search_stops_when_cancelled(tmp_path):
    (tmp_path / "one.txt").write_text("first contents", encoding="utf-8")
    workspace = ProjectWorkspace(tmp_path)

    matches, scanned, incomplete = workspace.search_readable_files(
        "not found",
        should_cancel=lambda: True,
    )

    assert matches == []
    assert scanned == 0
    assert incomplete is False


def test_folder_context_is_bounded_but_files_remain_searchable(tmp_path):
    for index in range(12):
        (tmp_path / f"document-{index:02}.txt").write_text(
            f"document {index} " + ("content " * 1200),
            encoding="utf-8",
        )

    workspace = ProjectWorkspace(tmp_path)
    context = workspace.project_context(
        "explain the documents",
        include_readable_inventory=True,
    )

    assert len(context["files"]) == 12
    assert 0 < len(context["source"]) <= 10
    assert sum(len(item["content"]) for item in context["source"]) <= 40_000


def test_folder_context_prioritizes_project_sources_over_test_artifacts(tmp_path):
    (tmp_path / "README.md").write_text(
        "Project overview contents",
        encoding="utf-8",
    )
    (tmp_path / "main.py").write_text(
        "def application_entry_point():\n    return 'project source'\n",
        encoding="utf-8",
    )
    noise = tmp_path / ".pytest_tmp" / "generated"
    noise.mkdir(parents=True)
    (noise / "main.py").write_text(
        "generated test fixture",
        encoding="utf-8",
    )

    context = ProjectWorkspace(tmp_path).project_context(
        "give me a deep analysis of this folder and its contents",
        include_readable_inventory=True,
    )
    source_paths = {item["path"] for item in context["source"]}

    assert "main.py" in source_paths
    assert "README.md" in source_paths
    assert all(".pytest_tmp" not in path for path in source_paths)
    assert ".pytest_tmp/generated/main.py" in context["files"]
