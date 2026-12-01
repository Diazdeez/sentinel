import json
import re

from computer.notifications import Notifications, NotificationError

notify = Notifications()


def _handle_notify_command(command):
    match = re.fullmatch(r"/notify(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "Notification commands:\n"
            "/notify toast <title> :: <body>\n"
            "/notify burnttoast <title> :: <body> [icon]\n"
            "/notify balloon <title> :: <body> [seconds]\n"
            "/notify history [limit]\n"
        )

    from security.permissions import permissions

    try:
        if argument.casefold() == "history":
            sub = argument.split(None, 1)
            limit = int(sub[1]) if len(sub) > 1 else 50
            return notify.history(limit)

        if " :: " not in argument:
            return "Use /notify toast <title> :: <body>."

        title, body = argument.split(" :: ", 1)
        title = title.strip()
        body = body.strip()

        if argument.startswith("toast ") or argument.startswith("toast\t"):
            plan = {"steps": [{"action": "notify_toast", "target": json.dumps({"title": title})}]}
            if not permissions.confirm_plan(plan):
                return "Toast cancelled."
            return notify.toast(title, body)

        if argument.startswith("burnttoast "):
            icon = None
            if " [icon] " in body:
                body, icon = body.rsplit(" [icon] ", 1)
                icon = icon.strip()
            return notify.toast_burnttoast(title, body, icon)

        if argument.startswith("balloon "):
            seconds = 10
            if " [seconds] " in body:
                body, sec_str = body.rsplit(" [seconds] ", 1)
                try:
                    seconds = int(sec_str.strip())
                except ValueError:
                    return "Seconds must be a number."
            return notify.balloon_tip(title, body, seconds)

        return "Invalid notification command. Use /notify help."
    except NotificationError as error:
        return f"Notification action failed: {error}"
    except Exception as error:
        return f"Notification error: {error}"
