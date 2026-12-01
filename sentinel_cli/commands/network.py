import json
import re

from computer.network_control import NetworkError, network


def _handle_network_command(command):
    match = re.fullmatch(r"/network(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    argument = (match.group(1) or "").strip()
    if not argument or argument.casefold() == "help":
        return (
            "Network commands:\n"
            "/network ipconfig\n"
            "/network dhcp\n"
            "/network dns-flush\n"
            "/network ping <host> [count]\n"
            "/network trace <host>\n"
            "/network connections\n"
            "/network port <port>\n"
            "/network wifi-list\n"
            "/network wifi-connect <ssid>\n"
            "/network wifi-profiles\n"
            "/network wifi-password <ssid>\n"
            "/network drives\n"
            "/network drive-map <letter> <path>\n"
            "/network drive-disconnect <letter>\n"
            "/network hostname\n"
            "/network dns <host>\n"
        )

    from security.permissions import permissions

    parts = argument.split(None, 1)
    operation = parts[0].casefold() if parts else ""
    remainder = parts[1] if len(parts) > 1 else ""

    try:
        if operation == "ipconfig":
            return network.ip_config()

        if operation == "dhcp":
            plan = {"steps": [{"action": "network_dhcp", "target": "release and renew DHCP lease"}]}
            if not permissions.confirm_plan(plan):
                return "DHCP renew cancelled."
            return network.release_renew(confirmed=True)

        if operation == "dns-flush":
            plan = {"steps": [{"action": "network_dns_flush", "target": "flush DNS cache"}]}
            if not permissions.confirm_plan(plan):
                return "DNS flush cancelled."
            return network.dns_flush(confirmed=True)

        if operation == "ping":
            sub = remainder.split(None, 1)
            if not sub:
                return "Use /network ping <host> [count]."
            host = sub[0]
            count = 4
            if len(sub) > 1:
                try:
                    count = int(sub[1])
                except ValueError:
                    return "Count must be a number."
            return network.ping(host, count)

        if operation == "trace":
            if not remainder:
                return "Use /network trace <host>."
            return network.trace_route(remainder)

        if operation == "connections":
            return network.connections()

        if operation == "port":
            if not remainder:
                return "Use /network port <port>."
            return network.port_scan(remainder)

        if operation == "wifi-list":
            return network.wifi_list()

        if operation == "wifi-connect":
            if not remainder:
                return "Use /network wifi-connect <ssid>."
            plan = {"steps": [{"action": "network_wifi_connect", "target": json.dumps({"ssid": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Wi-Fi connect cancelled."
            return network.wifi_connect(remainder, confirmed=True)

        if operation == "wifi-profiles":
            return network.wifi_profiles()

        if operation == "wifi-password":
            if not remainder:
                return "Use /network wifi-password <ssid>."
            return network.wifi_password(remainder)

        if operation == "drives":
            return network.network_drives()

        if operation == "drive-map":
            sub = remainder.split(None, 1)
            if len(sub) != 2:
                return "Use /network drive-map <letter> <path>."
            drive, path = sub
            plan = {"steps": [{"action": "network_drive_map", "target": json.dumps({"drive": drive, "path": path})}]}
            if not permissions.confirm_plan(plan):
                return "Drive map cancelled."
            return network.network_drive_map(drive, path, confirmed=True)

        if operation == "drive-disconnect":
            if not remainder:
                return "Use /network drive-disconnect <letter>."
            plan = {"steps": [{"action": "network_drive_disconnect", "target": json.dumps({"drive": remainder})}]}
            if not permissions.confirm_plan(plan):
                return "Drive disconnect cancelled."
            return network.network_drive_disconnect(remainder, confirmed=True)

        if operation == "hostname":
            return network.hostname()

        if operation == "dns":
            if not remainder:
                return "Use /network dns <host>."
            return network.dns_lookup(remainder)

        return "Invalid network command. Use /network help."
    except NetworkError as error:
        return f"Network action failed: {error}"
    except Exception as error:
        return f"Network error: {error}"
