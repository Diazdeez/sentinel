import json
import re

from computer.system_admin import SystemAdminError, system_admin
from computer.power_hardware import PowerHardwareError, power


def _handle_system_command(command):
    match = re.fullmatch(r"/system(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "System commands:\n"
            "/system services\n"
            "/system service <start|stop|restart> <name>\n"
            "/system env list [user|machine]\n"
            "/system env set <user|machine> <name> <value>\n"
            "/system firewall status\n"
            "/system firewall <domain|private|public|allprofiles> <on|off>\n"
            "/system defender status\n"
            "/system defender scan <quick|full>\n"
            "/system users\n"
            "/system user create <username> <password>\n"
            "/system user delete <username>\n"
            "/system user password <username> <password>\n"
            "/system events [log] [limit]\n"
            "/system features\n"
            "/system feature <enable|disable> <name>\n"
        )

    from security.permissions import permissions

    parts = argument.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "services":
            services = system_admin.list_services()
            if isinstance(services, str):
                return services
            lines = ["NAME                           DISPLAY NAME                           STATE"]
            for s in services[:40]:
                lines.append(
                    f"{s.get('name', '')[:30]:<32} {s.get('display_name', '')[:30]:<32} {s.get('state', '')}"
                )
            return "SERVICES:\n" + "\n".join(lines)

        if operation == "service":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /system service <start|stop|restart> <name>."
            action, name = sub
            if action.casefold() not in {"start", "stop", "restart"}:
                return "Action must be start, stop, or restart."
            plan = {"steps": [{"action": "system_service", "target": json.dumps({"action": action, "service_name": name})}]}
            if not permissions.confirm_plan(plan):
                return f"Service {action} cancelled."
            return system_admin.service_action(name, action, confirmed=True)

        if operation == "env":
            sub = remainder.split(None, 2)
            if not sub:
                return "Use /system env list [user|machine] or /system env set <user|machine> <name> <value>."
            env_op = sub[0].casefold()
            if env_op == "list":
                scope = sub[1] if len(sub) > 1 else "user"
                if scope not in {"user", "machine"}:
                    return "Scope must be user or machine."
                return system_admin.list_env_vars(scope)
            if env_op == "set":
                if len(sub) < 3:
                    return "Use /system env set <user|machine> <name> <value>."
                scope, name, value = sub[0], sub[1], sub[2]
                if scope.casefold() not in {"user", "machine"}:
                    return "Scope must be user or machine."
                plan = {"steps": [{"action": "system_env_var", "target": json.dumps({"scope": scope, "name": name, "value": value})}]}
                if not permissions.confirm_plan(plan):
                    return "Environment variable set cancelled."
                return system_admin.set_env_var(name, value, scope, confirmed=True)
            return "Invalid env command. Use list or set."

        if operation == "firewall":
            sub = remainder.split(None, 1)
            if not sub:
                return "Use /system firewall status or /system firewall <profile> <on|off>."
            fw_op = sub[0].casefold()
            if fw_op == "status":
                return system_admin.firewall_status()
            if len(sub) < 2:
                return "Use /system firewall <domain|private|public|allprofiles> <on|off>."
            profile, state = fw_op, sub[1].casefold()
            if profile not in {"domain", "private", "public", "allprofiles"}:
                return "Profile must be domain, private, public, or allprofiles."
            if state not in {"on", "off"}:
                return "State must be on or off."
            plan = {"steps": [{"action": "system_firewall", "target": json.dumps({"profile": profile, "state": state})}]}
            if not permissions.confirm_plan(plan):
                return "Firewall change cancelled."
            return system_admin.firewall_set_profile(profile, state, confirmed=True)

        if operation == "defender":
            sub = remainder.split(None, 1)
            if not sub:
                return "Use /system defender status or /system defender scan <quick|full>."
            def_op = sub[0].casefold()
            if def_op == "status":
                return system_admin.defender_status()
            if def_op == "scan":
                scan_type = sub[1] if len(sub) > 1 else "quick"
                if scan_type not in {"quick", "full"}:
                    return "Scan type must be quick or full."
                plan = {"steps": [{"action": "system_defender_scan", "target": json.dumps({"scan_type": scan_type})}]}
                if not permissions.confirm_plan(plan):
                    return "Defender scan cancelled."
                return system_admin.defender_scan(scan_type, confirmed=True)
            return "Invalid defender command. Use status or scan."

        if operation == "users":
            return system_admin.list_users()

        if operation == "user":
            sub = remainder.split(None, 2)
            if not sub:
                return "Use /system user create <username> <password>, /system user delete <username>, or /system user password <username> <password>."
            user_op = sub[0].casefold()
            if user_op == "create":
                if len(sub) < 3:
                    return "Use /system user create <username> <password>."
                username, password = sub[1], sub[2]
                plan = {"steps": [{"action": "system_create_user", "target": json.dumps({"username": username})}]}
                if not permissions.confirm_plan(plan):
                    return "User creation cancelled."
                return system_admin.create_user(username, password, confirmed=True)
            if user_op == "delete":
                if len(sub) < 2:
                    return "Use /system user delete <username>."
                username = sub[1]
                plan = {"steps": [{"action": "system_delete_user", "target": json.dumps({"username": username})}]}
                if not permissions.confirm_plan(plan):
                    return "User deletion cancelled."
                return system_admin.delete_user(username, confirmed=True)
            if user_op == "password":
                if len(sub) < 3:
                    return "Use /system user password <username> <password>."
                username, password = sub[1], sub[2]
                plan = {"steps": [{"action": "system_set_password", "target": json.dumps({"username": username})}]}
                if not permissions.confirm_plan(plan):
                    return "Password change cancelled."
                return system_admin.set_user_password(username, password, confirmed=True)
            return "Invalid user command. Use create, delete, or password."

        if operation == "events":
            sub = remainder.split(None, 1)
            log_name = "System"
            limit = 20
            if sub:
                parts2 = sub[0].split()
                log_name = parts2[0]
                if len(parts2) > 1:
                    try:
                        limit = int(parts2[1])
                    except ValueError:
                        return "Limit must be a number."
            return system_admin.event_logs(log_name, limit)

        if operation == "features":
            return system_admin.windows_features()

        if operation == "feature":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /system feature <enable|disable> <name>."
            action, name = sub
            if action.casefold() not in {"enable", "disable"}:
                return "Action must be enable or disable."
            plan = {"steps": [{"action": "system_feature", "target": json.dumps({"action": action, "feature_name": name})}]}
            if not permissions.confirm_plan(plan):
                return f"Feature {action} cancelled."
            return system_admin.windows_feature(name, action, confirmed=True)

        return "Invalid system command. Use /system help."
    except SystemAdminError as error:
        return f"System action failed: {error}"
    except Exception as error:
        return f"System error: {error}"


def _handle_power_command(command):
    match = re.fullmatch(r"/power(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "Power commands:\n"
            "/power sleep\n"
            "/power hibernate\n"
            "/power restart\n"
            "/power shutdown\n"
            "/power abort\n"
            "/power keep-awake <on|off>\n"
            "/power battery\n"
            "/power plan\n"
            "/power set-plan <guid>\n"
            "/power volume [get|set <0-100>|mute|unmute]\n"
            "/power brightness [get|set <0-100>]\n"
            "/power display-off\n"
        )

    from security.permissions import permissions

    parts = argument.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "sleep":
            plan = {"steps": [{"action": "power_sleep", "target": "put PC to sleep"}]}
            if not permissions.confirm_plan(plan):
                return "Sleep cancelled."
            return power.sleep(confirmed=True)

        if operation == "hibernate":
            plan = {"steps": [{"action": "power_hibernate", "target": "hibernate PC"}]}
            if not permissions.confirm_plan(plan):
                return "Hibernate cancelled."
            return power.hibernate(confirmed=True)

        if operation == "restart":
            plan = {"steps": [{"action": "power_restart", "target": "restart PC"}]}
            if not permissions.confirm_plan(plan):
                return "Restart cancelled."
            return power.restart(confirmed=True)

        if operation == "shutdown":
            plan = {"steps": [{"action": "power_shutdown", "target": "shut down PC"}]}
            if not permissions.confirm_plan(plan):
                return "Shutdown cancelled."
            return power.shutdown(confirmed=True)

        if operation == "abort":
            return power.abort_shutdown()

        if operation == "keep-awake" or operation == "keepawake":
            if remainder.casefold() not in {"on", "off"}:
                return "Use /power keep-awake <on|off>."
            power.keep_awake(remainder.casefold() == "on")
            return f"Keep-awake {remainder}."

        if operation == "battery":
            return power.battery_status()

        if operation == "plan":
            return power.power_plan()

        if operation == "set-plan":
            if not remainder:
                return "Use /power set-plan <guid>."
            plan = {"steps": [{"action": "power_plan", "target": json.dumps({"plan_guid": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Power plan change cancelled."
            return power.set_power_plan(remainder, confirmed=True)

        if operation == "volume":
            sub = remainder.split(None, 1)
            if not sub or sub[0].casefold() == "get":
                return power.volume_get()
            vol_op = sub[0].casefold()
            if vol_op == "set":
                if len(sub) < 2:
                    return "Use /power volume set <0-100>."
                try:
                    level = int(sub[1])
                except ValueError:
                    return "Volume level must be a number 0-100."
                plan = {"steps": [{"action": "power_volume_set", "target": json.dumps({"level": level})}]}
                if not permissions.confirm_plan(plan):
                    return "Volume set cancelled."
                return power.volume_set(level)
            if vol_op == "mute":
                plan = {"steps": [{"action": "power_volume_mute", "target": json.dumps({"muted": True})}]}
                if not permissions.confirm_plan(plan):
                    return "Volume mute cancelled."
                return power.volume_mute(True)
            if vol_op == "unmute":
                plan = {"steps": [{"action": "power_volume_mute", "target": json.dumps({"muted": False})}]}
                if not permissions.confirm_plan(plan):
                    return "Volume unmute cancelled."
                return power.volume_mute(False)
            return "Invalid volume command. Use get, set, mute, or unmute."

        if operation == "brightness":
            sub = remainder.split(None, 1)
            if not sub or sub[0].casefold() == "get":
                return power.brightness_get()
            bright_op = sub[0].casefold()
            if bright_op == "set":
                if len(sub) < 2:
                    return "Use /power brightness set <0-100>."
                try:
                    level = int(sub[1])
                except ValueError:
                    return "Brightness must be a number 0-100."
                plan = {"steps": [{"action": "power_brightness", "target": json.dumps({"level": level})}]}
                if not permissions.confirm_plan(plan):
                    return "Brightness set cancelled."
                return power.brightness_set(level, confirmed=True)
            return "Invalid brightness command. Use get or set."

        if operation == "display-off":
            return power.turn_off_display()

        return "Invalid power command. Use /power help."
    except PowerHardwareError as error:
        return f"Power action failed: {error}"
    except Exception as error:
        return f"Power error: {error}"
