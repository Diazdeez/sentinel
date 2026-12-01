import json
import re

from computer.clipboard_input import ClipboardInput, ClipboardInputError

clipboard_input = ClipboardInput()


def _handle_clipboard_command(command):
    match = re.fullmatch(r"/clipboard(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "Clipboard commands:\n"
            "/clipboard get\n"
            "/clipboard set <text>\n"
            "/clipboard clear\n"
            "/macro record [seconds]\n"
            "/macro play <file> [iterations]\n"
            "/macro stop\n"
            "/hotkey register <name> <modifiers> <key>\n"
            "/hotkey unregister <name>\n"
            "/hotkey list\n"
            "/hotkey listen\n"
            "/hotkey stop\n"
            "/input block <on|off>\n"
        )

    from security.permissions import permissions

    parts = argument.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "get":
            return clipboard_input.clipboard_get_text()

        if operation == "set":
            if not remainder:
                return "Use /clipboard set <text>."
            return clipboard_input.clipboard_set_text(remainder)

        if operation == "clear":
            return clipboard_input.clipboard_clear()

        if operation == "macro":
            sub = remainder.split(None, 2)
            if not sub:
                return "Use /macro record [seconds], /macro play <file> [iterations], or /macro stop."
            macro_op = sub[0].casefold()
            if macro_op == "record":
                seconds = 10
                if len(sub) > 1:
                    try:
                        seconds = int(sub[1])
                    except ValueError:
                        return "Seconds must be a number."
                return clipboard_input.macro_record(seconds)
            if macro_op == "play":
                if len(sub) < 2:
                    return "Use /macro play <file> [iterations]."
                iterations = 1
                if len(sub) > 2:
                    try:
                        iterations = int(sub[2])
                    except ValueError:
                        return "Iterations must be a number."
                return clipboard_input.macro_play(sub[1], iterations)
            if macro_op == "stop":
                return clipboard_input.macro_stop()
            return "Invalid macro command. Use record, play, or stop."

        if operation == "hotkey":
            sub = remainder.split(None, 3)
            if not sub:
                return "Use /hotkey register <name> <modifiers> <key>, /hotkey unregister <name>, /hotkey list, /hotkey listen, or /hotkey stop."
            hk_op = sub[0].casefold()
            if hk_op == "register":
                if len(sub) < 4:
                    return "Use /hotkey register <name> <modifiers> <key>."
                name, modifiers, key = sub[1], sub[2], sub[3]
                mod_list = modifiers.split("+")
                return clipboard_input.register_hotkey(name, mod_list, key)
            if hk_op == "unregister":
                if len(sub) < 2:
                    return "Use /hotkey unregister <name>."
                return clipboard_input.unregister_hotkey(sub[1])
            if hk_op == "list":
                return clipboard_input.list_hotkeys()
            if hk_op == "listen":
                return clipboard_input.start_hotkey_listener()
            if hk_op == "stop":
                return clipboard_input.stop_hotkey_listener()
            return "Invalid hotkey command."

        if operation == "input":
            sub = remainder.split(None, 1)
            if not sub or sub[0].casefold() not in {"on", "off"}:
                return "Use /input block <on|off>."
            block = sub[0].casefold() == "on"
            plan = {"steps": [{"action": "clipboard_input_block", "target": json.dumps({"block": block})}]}
            if not permissions.confirm_plan(plan):
                return f"Input {'block' if block else 'unblock'} cancelled."
            return clipboard_input.block_input(block)

        return "Invalid clipboard command. Use /clipboard help."
    except ClipboardInputError as error:
        return f"Clipboard action failed: {error}"
    except Exception as error:
        return f"Clipboard error: {error}"
