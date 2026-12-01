import re
from pathlib import Path

from core.brain import stream_ai
from memory.memory_manager import memory
from computer.project_workspace import ProjectWorkspace, ProjectWorkspaceError


def _handle_memory_command(command):
    match = re.fullmatch(r"/memory(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    if re.match(r"^/project\b", command.strip(), re.IGNORECASE):
        return None

    arguments = (match.group(1) or "").strip()
    if not arguments or arguments.casefold() in {"list", "review"}:
        items = memory.get_all_memories(limit=500)
        if not items:
            return "No saved long-term memories."
        return "Saved memories:\n" + "\n".join(
            f"{item['id']}. [{item['category']}] {item['content']}"
            for item in items
        )

    forget_match = re.fullmatch(r"forget\s+(\d+)", arguments, re.IGNORECASE)
    if forget_match:
        memory_id = int(forget_match.group(1))
        if memory.forget_memory(memory_id):
            return f"Forgot memory {memory_id}."
        return f"No memory found with ID {memory_id}."

    edit_match = re.fullmatch(
        r"edit\s+(\d+)\s+(.+)",
        arguments,
        re.IGNORECASE,
    )
    if edit_match:
        memory_id = int(edit_match.group(1))
        content = edit_match.group(2).strip()
        if memory.update_memory(memory_id, content=content):
            return f"Updated memory {memory_id}."
        return f"No memory found with ID {memory_id}."

    return (
        "Memory commands: /memory, /memory edit <id> <new text>, "
        "/memory forget <id>."
    )


def _handle_feedback_command(command):
    match = re.fullmatch(
        r"/feedback\s+(helpful|incorrect)(?:\s+(.+))?",
        command.strip(),
        re.IGNORECASE,
    )
    if not match:
        if command.strip().casefold().startswith("/feedback"):
            return "Use /feedback helpful [note] or /feedback incorrect <correction>."
        return None

    rating = match.group(1).casefold()
    note = (match.group(2) or "").strip()
    if rating == "incorrect" and not note:
        return "Add a short correction: /feedback incorrect <correction>."

    session_id = getattr(stream_ai, "_session_id", None)
    if not session_id:
        return "There is no current conversation response to rate."

    messages = memory.get_recent_messages(limit=2, session_id=session_id)
    if (
        len(messages) != 2
        or messages[0]["role"] != "user"
        or messages[1]["role"] != "assistant"
    ):
        return "There is no complete recent response to attach feedback to."

    task = messages[0]["content"].strip()[:300]
    detail = note[:500]
    feedback = (
        f"User marked the response to '{task}' as helpful."
        + (f" Note: {detail}" if rating == "helpful" and detail else "")
        if rating == "helpful"
        else f"Correction for '{task}': {detail}"
    )
    memory.remember(feedback, category="feedback", importance=5)

    return (
        "Saved feedback locally. It may be retrieved for similar future tasks; "
        "it does not train or modify the model. Review or remove it with /memory."
    )


def _handle_project_command(command):
    match = re.fullmatch(r"/project(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    current = getattr(stream_ai, "_project_root", "")
    if not argument:
        if current:
            return f"Selected project: {current}"
        return (
            "No project selected. Use /project <folder path> to select a project, "
            "or /project home for safe files in your user profile."
        )

    if argument.casefold() in {"clear", "off", "none"}:
        if hasattr(stream_ai, "_project_root"):
            delattr(stream_ai, "_project_root")
        return "Project selection cleared."

    read_match = re.fullmatch(r"read\s+(.+)", argument, re.IGNORECASE | re.DOTALL)
    if read_match:
        if not current:
            return "Select a workspace first with /project home or /project <folder path>."
        relative_path = read_match.group(1).strip().strip("\"'")
        try:
            workspace = ProjectWorkspace(current)
            content = workspace.read_file(relative_path)
        except ProjectWorkspaceError as error:
            return f"Could not read workspace file: {error}"
        return f"Contents of {relative_path}:\n{content}"

    path = (
        Path.home()
        if argument.casefold() == "home"
        else argument.strip("\"'")
    )
    try:
        workspace = ProjectWorkspace(path)
    except ProjectWorkspaceError as error:
        return f"Could not select project: {error}"

    stream_ai._project_root = str(workspace.root)
    if workspace.user_profile_workspace:
        return (
            f"Selected your user profile: {workspace.root}\n"
            "You can ask me to read supported text, source, PDF, Office, and "
            "image files by name. App-data, hidden, credential, secret, and "
            "generated folders are excluded. Edits remain limited to ordinary "
            ".txt, .md, .csv, and .rst documents and require YES."
        )
    return (
        f"Selected project: {workspace.root}\n"
        "Project edits are previewed first and require typing YES to apply."
    )


def _handle_file_read_command(command):
    explicit = re.fullmatch(
        r"/file\s+read(?:\s+(.+))?",
        command.strip(),
        re.IGNORECASE | re.DOTALL,
    )
    if explicit:
        relative_path = (explicit.group(1) or "").strip().strip("\"'`")
        if not relative_path:
            return "Use /file read <path inside the selected workspace>."
    else:
        if re.search(
            r"\b(?:run|execute|launch)\b|"
            r"\bopen\s+(?:(?:a|the|my)\s+)?folder\b",
            command,
            re.IGNORECASE,
        ):
            return None

        if not re.search(
            r"\b(?:read|open|show|summari[sz]e|inspect|analy[sz]e|look at|"
            r"explain|describe|tell me about|what(?:'s| is) in|what does)\b",
            command,
            re.IGNORECASE,
        ):
            return None

        quoted_path = re.search(r"""["'`](.+?)["'`]""", command)
        if quoted_path:
            relative_path = quoted_path.group(1).strip()
        else:
            relative_path = next(
                (
                    token.strip(".,!?():;[]{}")
                    for token in command.split()
                    if re.search(r"\.[A-Za-z0-9]{1,8}$", token.strip(".,!?():;[]{}"))
                ),
                "",
            )
        if not relative_path:
            if re.search(
                r"\b(?:all|every|each|any)\s+(?:the\s+)?"
                r"(?:files?|documents?|pictures?|images?|pdfs?|spreadsheets?)\b",
                command,
                re.IGNORECASE,
            ):
                if getattr(stream_ai, "_project_root", ""):
                    return (
                        "I can read supported files inside the selected workspace. "
                        "Name one file to read, for example /file read Documents/report.pdf."
                    )
                return "Select a folder with /project home or /project <folder path> first."
            if re.search(
                r"\b(?:the|my|this|that)\s+(?:file|document|picture|image|pdf|spreadsheet)\b",
                command,
                re.IGNORECASE,
            ):
                if getattr(stream_ai, "_project_root", ""):
                    return (
                        "Which file should I read? Give its path relative to the "
                        "selected workspace, for example /file read Documents/report.pdf."
                    )
                return "Select a folder with /project home or /project <folder path> first."
            return None

    root = getattr(stream_ai, "_project_root", "")
    if not root:
        return "Select a folder with /project home or /project <folder path> before I read files."
    try:
        workspace = ProjectWorkspace(root)
        content = workspace.read_file(relative_path)
    except ProjectWorkspaceError as error:
        return f"Could not read {relative_path}: {error}"
    return f"Contents of {relative_path}:\n{content}"


def _handle_new_project_command(command, stream_callback=None):
    if not re.match(r"^/new-project(?:\s|$)", command.strip(), re.IGNORECASE):
        return None

    from agents.project_creation_agent import create_project
    from agents.project_creation_agent import ProjectCreationError
    from core.brain import _current_research_context

    try:
        callback = stream_callback or print
        current_research = _current_research_context(
            command,
            status_callback=stream_callback,
        )
        return create_project(
            command,
            stream_callback=callback,
            current_research=current_research,
        )
    except ProjectCreationError as error:
        return f"Could not create project: {error}"
