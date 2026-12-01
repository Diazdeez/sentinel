import json
import re

from computer.admin_control import AdminControlError, admin
from computer.unlock_control import UnlockControlError, unlock


def _handle_admin_command(command):
    match = re.fullmatch(r"/admin(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    arguments = (match.group(1) or "").strip()
    if not arguments or arguments.casefold() == "help":
        return (
            "Administration commands (each destructive action requires YES):\n"
            "/admin status\n"
            "/admin processes\n"
            "/admin elevate <command>\n"
            "/admin kill <pid|name>\n"
            "/admin registry read <hive>\\<subkey> [value name]\n"
            "/admin registry write <hive>\\<subkey> <value name> <value> [string|dword|qword|expand|multi|binary]\n"
            "/admin delete <path>\n"
            "Use /system services and /system service for service management.\n"
        )

    from security.permissions import permissions

    parts = arguments.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "status":
            info = admin.system_info()
            lines = [
                f"Administrator: {info['admin']}",
                f"CPU usage: {info['cpu_percent']}%",
                f"RAM usage: {info['ram_percent']}% (available {info['ram_available_gb']} GB)",
                f"Disk C: usage: {info['disk_percent']}% (free {info['disk_free_gb']} GB)",
                f"Running processes: {info['process_count']}",
            ]
            security = info.get("security", {})
            if isinstance(security, dict):
                lines.append("Windows security:")
                for key, value in security.items():
                    lines.append(f"  {key}: {value}")
            return "\n".join(lines)

        if operation == "processes":
            processes = admin.list_processes()
            if isinstance(processes, str):
                return processes
            lines = ["PID  NAME                          CPU%  MEM%"]
            for proc in processes[:30]:
                lines.append(
                    f"{proc['pid']:<5} {proc['name']:<30} "
                    f"{proc['cpu_percent']:<5} {proc['memory_percent']}"
                )
            return "RUNNING PROCESSES:\n" + "\n".join(lines)

        if operation == "elevate":
            if not remainder:
                return "Use /admin elevate <command>."
            plan = {
                "steps": [
                    {
                        "action": "admin_elevate",
                        "target": json.dumps({"command": remainder}),
                    }
                ]
            }
            if not permissions.confirm_plan(plan):
                return "Elevated command cancelled."
            return admin.run_as_admin(remainder, confirmed=True)

        if operation == "kill":
            if not remainder:
                return "Use /admin kill <pid|name>."
            plan = {
                "steps": [
                    {
                        "action": "admin_kill_process",
                        "target": json.dumps({"identifier": remainder}),
                    }
                ]
            }
            if not permissions.confirm_plan(plan):
                return "Process termination cancelled."
            return admin.kill_process(remainder, confirmed=True)

        if operation == "registry":
            subparts = remainder.split(None, 1)
            if not subparts:
                return "Use /admin registry read <path> [value] or /admin registry write <path> <name> <value> [type]."
            reg_op = subparts[0].casefold()
            if reg_op == "read":
                reg_parts = (subparts[1] if len(subparts) > 1 else "").split(None, 1)
                if not reg_parts:
                    return "Use /admin registry read <hive>\\<subkey> [value name]."
                reg_path = reg_parts[0]
                value_name = reg_parts[1] if len(reg_parts) > 1 else None
                return admin.registry_read(reg_path, value_name)
            if reg_op == "write":
                reg_parts = remainder.split(None, 3)
                if len(reg_parts) < 4:
                    return (
                        "Use /admin registry write <hive>\\<subkey> "
                        "<value name> <value> [type]."
                    )
                _, reg_path, value_name, value = reg_parts[:4]
                value_type = reg_parts[4] if len(reg_parts) > 4 else "string"
                plan = {
                    "steps": [
                        {
                            "action": "admin_registry_write",
                            "target": json.dumps(
                                {
                                    "path": reg_path,
                                    "value_name": value_name,
                                    "value": value,
                                    "type": value_type,
                                }
                            ),
                        }
                    ]
                }
                if not permissions.confirm_plan(plan):
                    return "Registry write cancelled."
                return admin.registry_write(
                    reg_path, value_name, value, value_type, confirmed=True
                )
            return "Invalid registry operation. Use read or write."

        if operation == "delete":
            if not remainder:
                return "Use /admin delete <path>."
            plan = {
                "steps": [
                    {
                        "action": "admin_delete_protected",
                        "target": json.dumps({"path": remainder}),
                    }
                ]
            }
            if not permissions.confirm_plan(plan):
                return "Deletion cancelled."
            return admin.delete_protected(remainder, confirmed=True)

        return "Invalid administration command. Use /admin help."
    except AdminControlError as error:
        return f"Administration action failed: {error}"
    except Exception as error:
        return f"Administration error: {error}"


def _handle_unlock_command(command):
    match = re.fullmatch(r"/unlock(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip().casefold()
    if argument in {"help", ""}:
        return (
            "Unlock commands:\n"
            "/unlock\n"
            "/unlock status\n"
            "/unlock keep-awake\n"
            "/unlock wake\n"
            "/unlock now\n"
        )

    from security.permissions import permissions

    try:
        if argument == "status":
            info = unlock.status()
            return (
                f"Workstation locked: {info['locked']}\n"
                f"Keep-awake active: {info['keep_awake_active']}"
            )

        if argument == "keep-awake":
            unlock.keep_awake(True)
            return "System will stay awake while the workstation is locked."

        if argument == "wake":
            return unlock.wake_display()

        if argument == "now":
            plan = {
                "steps": [
                    {
                        "action": "unlock_workstation",
                        "target": "unlock workstation by typing the user password",
                    }
                ]
            }
            if not permissions.confirm_plan(plan):
                return "Unlock cancelled."
            return unlock.unlock_with_password()

        return "Invalid unlock command. Use /unlock help."
    except UnlockControlError as error:
        return f"Unlock action failed: {error}"
    except Exception as error:
        return f"Unlock error: {error}"
