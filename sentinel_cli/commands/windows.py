import json
import re

from computer.window_manager import WindowManagerError, windows

windows_mgr = windows


def _handle_window_command(command):
    match = re.fullmatch(r"/window(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "Window commands:\n"
            "/window list\n"
            "/window focus <title>\n"
            "/window minimize <title>\n"
            "/window maximize <title>\n"
            "/window restore <title>\n"
            "/window close <title>\n"
            "/window snap <title> <left|right|top|bottom|center|full>\n"
            "/window move <title> <x> <y> [width] [height]\n"
            "/window always-on-top <title> <on|off>\n"
            "/window show-desktop\n"
            "/window minimize-all\n"
            "/window lock\n"
            "/window print <path>\n"
        )

    from security.permissions import permissions

    parts = argument.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "list":
            win_list = windows_mgr.list_windows()
            lines = ["TITLE                              PROCESS                  STATE"]
            for w in win_list[:40]:
                state = []
                if w["minimized"]:
                    state.append("min")
                if w["maximized"]:
                    state.append("max")
                lines.append(
                    f"{w['title'][:32]:<34} {w['process']:<24} {','.join(state)}"
                )
            return "WINDOWS:\n" + "\n".join(lines)

        if operation == "focus":
            if not remainder:
                return "Use /window focus <title>."
            return windows_mgr.focus_window(remainder)

        if operation == "minimize":
            if not remainder:
                return "Use /window minimize <title>."
            plan = {"steps": [{"action": "window_minimize", "target": json.dumps({"title": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Window minimize cancelled."
            return windows_mgr.minimize_window(remainder)

        if operation == "maximize":
            if not remainder:
                return "Use /window maximize <title>."
            plan = {"steps": [{"action": "window_maximize", "target": json.dumps({"title": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Window maximize cancelled."
            return windows_mgr.maximize_window(remainder)

        if operation == "restore":
            if not remainder:
                return "Use /window restore <title>."
            plan = {"steps": [{"action": "window_restore", "target": json.dumps({"title": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Window restore cancelled."
            return windows_mgr.restore_window(remainder)

        if operation == "close":
            if not remainder:
                return "Use /window close <title>."
            plan = {"steps": [{"action": "window_close", "target": json.dumps({"title": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Window close cancelled."
            return windows_mgr.close_window(remainder)

        if operation == "snap":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /window snap <title> <left|right|top|bottom|center|full>."
            title, side = sub
            plan = {"steps": [{"action": "window_snap", "target": json.dumps({"title": title, "side": side})}]}
            if not permissions.confirm_plan(plan):
                return "Window snap cancelled."
            return windows_mgr.snap_window(title, side)

        if operation == "move":
            sub = remainder.split(None, 3)
            if len(sub) < 3:
                return "Use /window move <title> <x> <y> [width] [height]."
            title = sub[0]
            try:
                x = int(sub[1])
                y = int(sub[2])
            except ValueError:
                return "X and Y must be numbers."
            width = int(sub[3]) if len(sub) > 3 else None
            height = int(sub[4]) if len(sub) > 4 else None
            plan = {"steps": [{"action": "window_move", "target": json.dumps({"title": title, "x": x, "y": y, "width": width, "height": height})}]}
            if not permissions.confirm_plan(plan):
                return "Window move cancelled."
            return windows_mgr.move_window(title, x, y, width, height)

        if operation == "always-on-top" or operation == "alwaysontop":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /window always-on-top <title> <on|off>."
            title, enable = sub
            if enable.casefold() not in {"on", "off"}:
                return "State must be on or off."
            plan = {"steps": [{"action": "window_always_on_top", "target": json.dumps({"title": title, "enable": enable == "on"})}]}
            if not permissions.confirm_plan(plan):
                return "Always-on-top cancelled."
            return windows_mgr.always_on_top(title, enable == "on")

        if operation == "show-desktop" or operation == "showdesktop":
            return windows_mgr.show_desktop()

        if operation == "minimize-all":
            plan = {"steps": [{"action": "window_minimize_all", "target": "minimize all windows"}]}
            if not permissions.confirm_plan(plan):
                return "Minimize all cancelled."
            return windows_mgr.minimize_all()

        if operation == "lock":
            plan = {"steps": [{"action": "window_lock", "target": "lock workstation"}]}
            if not permissions.confirm_plan(plan):
                return "Workstation lock cancelled."
            return windows_mgr.lock_workstation()

        if operation == "print":
            if not remainder:
                return "Use /window print <path>."
            plan = {"steps": [{"action": "window_print", "target": json.dumps({"path": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Print cancelled."
            return windows_mgr.print_file(remainder)

        return "Invalid window command. Use /window help."
    except WindowManagerError as error:
        return f"Window action failed: {error}"
    except Exception as error:
        return f"Window error: {error}"
