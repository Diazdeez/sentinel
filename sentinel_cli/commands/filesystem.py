import json
import re

from computer.file_shell import FileShellError, filesystem


def _handle_filesystem_command(command):
    match = re.fullmatch(r"/filesystem(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "File system commands:\n"
            "/filesystem recycle-list [limit]\n"
            "/filesystem recycle-empty\n"
            "/filesystem recycle-restore <name>\n"
            "/filesystem attributes <path>\n"
            "/filesystem attributes-set <path> <hidden|readonly|system> <on|off>\n"
            "/filesystem known-folder <name>\n"
            "/filesystem zip-create <source> <destination>\n"
            "/filesystem zip-extract <archive> <destination>\n"
            "/filesystem watch <path> [seconds]\n"
        )

    from security.permissions import permissions

    parts = argument.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "recycle-list":
            limit = 50
            if remainder:
                try:
                    limit = int(remainder)
                except ValueError:
                    return "Limit must be a number."
            return filesystem.recycle_bin_list(limit)

        if operation == "recycle-empty":
            plan = {"steps": [{"action": "filesystem_recycle_empty", "target": "empty Recycle Bin"}]}
            if not permissions.confirm_plan(plan):
                return "Recycle Bin empty cancelled."
            return filesystem.recycle_bin_empty(confirmed=True)

        if operation == "recycle-restore":
            if not remainder:
                return "Use /filesystem recycle-restore <name>."
            plan = {"steps": [{"action": "filesystem_recycle_restore", "target": json.dumps({"name": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Recycle Bin restore cancelled."
            return filesystem.recycle_bin_restore(remainder, confirmed=True)

        if operation == "attributes":
            if not remainder:
                return "Use /filesystem attributes <path>."
            return filesystem.file_attributes(remainder)

        if operation == "attributes-set":
            sub = remainder.split(None, 2)
            if len(sub) < 3:
                return "Use /filesystem attributes-set <path> <hidden|readonly|system> <on|off>."
            path, attr, state = sub
            if attr.casefold() not in {"hidden", "readonly", "system"}:
                return "Attribute must be hidden, readonly, or system."
            if state.casefold() not in {"on", "off"}:
                return "State must be on or off."
            kwargs = {attr.casefold(): state.casefold() == "on"}
            plan = {"steps": [{"action": "filesystem_attributes_set", "target": json.dumps({"path": path, **kwargs})}]}
            if not permissions.confirm_plan(plan):
                return "Attribute change cancelled."
            return filesystem.file_attributes_set(path, confirmed=True, **kwargs)

        if operation == "known-folder":
            if not remainder:
                return "Use /filesystem known-folder <desktop|documents|downloads|pictures|music|videos>."
            return filesystem.known_folder_path(remainder)

        if operation == "zip-create":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /filesystem zip-create <source> <destination>."
            source, dest = sub
            plan = {"steps": [{"action": "filesystem_zip", "target": json.dumps({"source": source, "destination": dest})}]}
            if not permissions.confirm_plan(plan):
                return "Zip create cancelled."
            return filesystem.zip_create(source, dest)

        if operation == "zip-extract":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /filesystem zip-extract <archive> <destination>."
            archive, dest = sub
            plan = {"steps": [{"action": "filesystem_zip", "target": json.dumps({"source": archive, "destination": dest})}]}
            if not permissions.confirm_plan(plan):
                return "Zip extract cancelled."
            return filesystem.zip_extract(archive, dest)

        if operation == "watch":
            sub = remainder.split(None, 1)
            if not sub:
                return "Use /filesystem watch <path> [seconds]."
            path = sub[0]
            seconds = 10
            if len(sub) > 1:
                try:
                    seconds = int(sub[1])
                except ValueError:
                    return "Seconds must be a number."
            return filesystem.watch_folder(path, seconds)

        return "Invalid file system command. Use /filesystem help."
    except FileShellError as error:
        return f"File system action failed: {error}"
    except Exception as error:
        return f"File system error: {error}"
