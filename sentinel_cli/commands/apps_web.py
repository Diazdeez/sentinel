import re


def _handle_app_command(command):
    match = re.fullmatch(r"/app(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    arguments = (match.group(1) or "").strip()
    if not arguments or arguments.casefold() == "help":
        return (
            "App control commands:\n"
            "/app windows\n"
            "/app describe <window title or app name>\n"
            "/app controls <window title or app name>\n"
            "/app click <window title> :: <exact control name>\n"
            "/app type <window title> :: <exact field name> :: <text>\n"
            "App actions require in-app confirmation. Broker windows, password "
            "forms, and high-impact buttons are blocked."
        )

    from computer.ui_automation import UIAutomationError, ui_automation

    try:
        if arguments.casefold() == "windows":
            windows = ui_automation.list_windows()
            if not windows:
                return "No accessible app windows were found."
            lines = []
            for details in windows[:80]:
                lines.append(f"{details['title']} - {details['process']}")
            return "OPEN APP WINDOWS:\n" + "\n".join(lines)

        action, _, remainder = arguments.partition(" ")
        action = action.casefold()
        if action in {"describe", "inspect"} and remainder.strip():
            return ui_automation.describe_window(remainder.strip().strip("\"'"))
        if action == "controls" and remainder.strip():
            snapshot = ui_automation.inspect_window(
                remainder.strip().strip("\"'")
            )
            header = (
                f"Window: {snapshot['title']}\n"
                f"Process: {snapshot['process']}\n"
                "Accessible controls:\n"
            )
            lines = [f"- {control['label']}" for control in snapshot["controls"]]
            if snapshot["inaccessible_controls"]:
                lines.append(
                    f"- {snapshot['inaccessible_controls']} control(s) could not be read"
                )
            return header + ("\n".join(lines) or "- No accessible controls found.")
        if action == "click" and " :: " in remainder:
            window_title, control_name = remainder.split(" :: ", 1)
            return ui_automation.click_control(
                window_title.strip().strip("\"'"),
                control_name.strip().strip("\"'"),
            )
        if action == "type":
            parts = remainder.split(" :: ", 2)
            if len(parts) == 3:
                return ui_automation.set_text(
                    parts[0].strip().strip("\"'"),
                    parts[1].strip().strip("\"'"),
                    parts[2],
                )
        return "Invalid app control command. Use /app help."
    except UIAutomationError as error:
        return f"App control failed: {error}"


def _handle_web_command(command):
    match = re.fullmatch(r"/web(?:\s+(.*))?", command.strip(), re.IGNORECASE | re.DOTALL)
    if not match:
        return None

    arguments = (match.group(1) or "").strip()
    if not arguments or arguments.casefold() == "help":
        return (
            "Website commands (fresh isolated browser; no login/session reuse):\n"
            "/web inspect <url> [--tor]\n"
            "/web click <url> [--tor] :: <exact visible button/tab label>\n"
            "Website button clicks require typing YES. Form controls, downloads, "
            "and consequential buttons are blocked. For a website already open "
            "in your browser, use /app controls <window title>."
        )

    from tools.browser_session import BrowserError, BrowserSession

    operation, _, remainder = arguments.partition(" ")
    operation = operation.casefold()
    if operation == "click":
        if " :: " not in remainder:
            return "Use /web click <url> [--tor] :: <exact visible control label>."
        url_and_mode, label = remainder.split(" :: ", 1)
    elif operation == "inspect":
        url_and_mode, label = remainder, ""
    else:
        return "Invalid website command. Use /web help."

    parts = url_and_mode.split()
    mode = "tor" if parts and parts[-1].casefold() == "--tor" else "regular"
    if mode == "tor":
        parts = parts[:-1]
    if len(parts) != 1:
        return "Specify one complete HTTP or HTTPS URL."
    url = parts[0]

    try:
        browser = BrowserSession()
        if operation == "inspect":
            page = browser.inspect_controls(url, mode=mode)
            lines = [
                f"Page: {page['url']} ({page['mode']} mode)",
                "Visible buttons and tabs:",
            ]
            lines.extend(
                f"- {item['label']} ({item['role']})"
                for item in page["controls"]
            )
            if not page["controls"]:
                lines.append("- No visible button or tab controls were found.")
            return "\n".join(lines)

        result = browser.click_control(
            url,
            label.strip().strip("\"'"),
            mode=mode,
        )
        if result["text"].startswith("Cancelled."):
            return result["text"]
        return (
            f"Clicked the requested control. Current page: {result['url']}\n"
            f"{result['text']}"
        )
    except (BrowserError, ValueError) as error:
        return f"Website action failed: {error}"


def _handle_image_command(command):
    try:
        from tools.image_search import (
            ImageSearchError,
            image_query_from_request,
            search_image,
        )
    except ModuleNotFoundError as error:
        if error.name == "tools.image_search":
            return None
        raise

    mode = (
        "tor"
        if re.search(r"\b(?:through|via|on)\s+tor\b", command, re.IGNORECASE)
        else "regular"
    )
    request = re.sub(
        r"\s+(?:through|via|on)\s+tor\b",
        "",
        command,
        flags=re.IGNORECASE,
    )
    query = image_query_from_request(request)
    if query is None:
        return None
    try:
        result = search_image(query, mode=mode)
    except ImageSearchError as error:
        return f"Image search failed: {error}"
    return (
        f"Showing {result.title}\n"
        f"Attribution: {result.attribution}\n"
        f"Source: {result.source_url}\n"
        f"Saved preview: {result.image_path}"
    )
