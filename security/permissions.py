import json
from datetime import datetime, timezone
from pathlib import Path


class PermissionManager:
    CONFIRMATION_ACTIONS = {
        "create_file", "create_folder", "copy_path",
        "create_project", "edit_project", "run_project_tests",
        "run_project_file",
        "mt5_place_order", "mt5_modify_position", "mt5_cancel_order",
        "ui_click", "ui_set_text", "web_click",
        "admin_elevate", "admin_kill_process",
        "admin_registry_write", "admin_delete_protected",
        "unlock_workstation",
        "window_focus", "window_minimize", "window_maximize", "window_restore",
        "window_close", "window_snap", "window_move", "window_always_on_top",
        "window_show_desktop", "window_minimize_all", "window_lock",
        "window_print",
        "system_service", "system_env_var", "system_firewall",
        "system_defender_scan", "system_create_user", "system_delete_user",
        "system_set_password", "system_feature",
        "power_sleep", "power_hibernate", "power_restart", "power_shutdown",
        "power_volume_set", "power_volume_mute", "power_brightness",
        "power_plan",
        "filesystem_recycle_empty", "filesystem_recycle_restore",
        "filesystem_attributes_set", "filesystem_zip",
        "network_dhcp", "network_dns_flush", "network_wifi_connect",
        "network_drive_map", "network_drive_disconnect",
        "clipboard_input_block",
        "notify_toast",
    }

    def __init__(self, log_path=None):
        project_root = Path(__file__).resolve().parent.parent
        self.log_path = Path(
            log_path or project_root / "data" / "permissions_log.jsonl"
        )
        self.confirmation_handler = None

    def confirm_plan(self, plan, input_fn=None, output_fn=None):
        steps = [
            step for step in plan.get("steps", [])
            if isinstance(step, dict)
            and isinstance(step.get("action"), str)
            and step.get("action") in self.CONFIRMATION_ACTIONS
        ]
        if not steps:
            return True

        input_fn = input if input_fn is None else input_fn
        output_fn = print if output_fn is None else output_fn

        trading_steps = [
            step for step in steps
            if step["action"].startswith("mt5_")
        ]
        if trading_steps:
            output_fn(
                "\n[FINANCIAL ACTION] This sends a trade request to the active "
                "MT5 account and may cause financial loss."
            )
        elif any(
            step["action"] in {"run_project_tests", "run_project_file"}
            for step in steps
        ):
            output_fn(
                "\n[UNSANDBOXED CODE] This will run project code directly on "
                "Windows with Sentinel's permissions. It can read or change "
                "accessible files, use the network, and cause other side "
                "effects. No OS sandbox is used."
            )
        elif any(
            step["action"].startswith("ui_") or step["action"] == "web_click"
            for step in steps
        ):
            output_fn(
                "\n[CONFIRMATION REQUIRED] This will interact with another "
                "application. Review the exact window and control."
            )
        else:
            output_fn(
                "\n[CONFIRMATION REQUIRED] The plan will change local files:"
            )
        for step in steps:
            output_fn(
                f"- {step['action']}: {self._describe_target(step)}"
            )
        required_phrase = "CONFIRM TRADE" if trading_steps else "YES"
        if self.confirmation_handler is not None:
            response = self.confirmation_handler(steps, required_phrase)
            allowed = response == required_phrase
        else:
            try:
                allowed = input_fn(
                    f"Type {required_phrase} to continue: "
                ).strip() == required_phrase
            except EOFError:
                allowed = False

        self._log(steps, allowed)
        return allowed

    def record_explicit_action(self, action, target):
        if action != "delete_folder_to_recycle_bin":
            raise ValueError("This action cannot bypass confirmation.")
        if not isinstance(target, (str, Path)) or not str(target).strip():
            raise ValueError("An explicit action target is required.")
        self._log([{"action": action, "target": str(target)}], True)

    @staticmethod
    def _describe_target(step):
        action = step["action"]
        target = step.get("target", "")

        if action in {"create_file", "copy_path"}:
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)

            if action == "create_file":
                content_length = len(details.get("content", ""))
                return f"{details.get('path', '')} ({content_length} characters)"
            return (
                f"{details.get('source', '')} -> "
                f"{details.get('destination', '')}"
            )

        if action in {"edit_project", "run_project_tests", "run_project_file"}:
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            root = details.get("root", "")
            if action == "edit_project":
                files = details.get("files", [])
                if not isinstance(files, list):
                    files = []
                return f"{root}: {', '.join(str(path) for path in files)}"
            if action == "run_project_file":
                return f"{root}: run {details.get('file', '')}"
            command = details.get("command", [])
            if not isinstance(command, list):
                command = []
            return f"{root}: {' '.join(str(part) for part in command)}"

        if action == "create_project":
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return "Invalid project creation details."
            if not isinstance(details, dict):
                return "Invalid project creation details."
            files = details.get("files", [])
            if not isinstance(files, list):
                return "Invalid project file list."
            summary = details.get("summary", "Create the requested project.")
            return (
                f"{summary}; {details.get('path', '')}: "
                f"{', '.join(str(path) for path in files)}"
            )

        if action in {"ui_click", "ui_set_text"}:
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return "Invalid app control details."
            if not isinstance(details, dict):
                return "Invalid app control details."
            window = details.get("window", "Unknown window")
            process = details.get("process", "Unknown app")
            control = details.get("control", "Unknown control")
            if action == "ui_click":
                return f"{window} ({process}): click button '{control}'"
            return (
                f"{window} ({process}): enter {len(details.get('text', ''))} "
                f"characters in '{control}'"
            )

        if action == "web_click":
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return "Invalid website control details."
            if not isinstance(details, dict):
                return "Invalid website control details."
            return (
                f"{details.get('mode', 'regular')} browser at "
                f"{details.get('url', '')}: click '{details.get('label', '')}'"
            )

        if action.startswith("mt5_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return "Invalid MT5 action details."
            if not isinstance(details, dict):
                return "Invalid MT5 action details."
            if action == "mt5_place_order":
                return (
                    f"{details.get('side', '')} {details.get('volume', '')} "
                    f"{details.get('symbol', '')} at {details.get('price', '')}; "
                    f"SL {details.get('stop_loss', '')}; "
                    f"TP {details.get('take_profit', '')}; "
                    f"estimated loss at SL "
                    f"{details.get('estimated_loss_at_stop', 'unavailable')} "
                    f"{details.get('currency', '')}; estimated margin "
                    f"{details.get('estimated_margin', 'unavailable')} "
                    f"{details.get('currency', '')}; "
                    f"same-side volume "
                    f"{details.get('existing_same_side_volume', 'unknown')} -> "
                    f"{details.get('projected_same_side_volume', 'unknown')}; "
                    f"account mode {details.get('account_mode', 'Unknown')}"
                )
            if action == "mt5_modify_position":
                return (
                    f"position {details.get('ticket', '')} "
                    f"{details.get('symbol', '')}: "
                    f"SL {details.get('old_stop_loss', '')} -> "
                    f"{details.get('new_stop_loss', '')}; "
                    f"TP {details.get('old_take_profit', '')} -> "
                    f"{details.get('new_take_profit', '')}"
                )
            return (
                f"pending order {details.get('ticket', '')} "
                f"{details.get('symbol', '')}, "
                f"{details.get('volume', '')} lots at "
                f"{details.get('price', '')}"
            )

        if action.startswith("admin_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            if action == "admin_elevate":
                return f"elevated command: {details.get('command', '')}"
            if action == "admin_kill_process":
                return f"terminate process: {details.get('identifier', '')}"
            if action == "admin_registry_write":
                return f"registry write {details.get('path', '')}::{details.get('value_name', '')}"
            if action == "admin_delete_protected":
                return f"delete: {details.get('path', '')}"
            return str(target)

        if action == "unlock_workstation":
            return "unlock workstation by typing the user password"

        if action.startswith("window_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            if action == "window_focus":
                return f"focus window: {details.get('title', '')}"
            if action == "window_minimize":
                return f"minimize window: {details.get('title', '')}"
            if action == "window_maximize":
                return f"maximize window: {details.get('title', '')}"
            if action == "window_restore":
                return f"restore window: {details.get('title', '')}"
            if action == "window_close":
                return f"close window: {details.get('title', '')}"
            if action == "window_snap":
                return f"snap window {details.get('title', '')} to {details.get('side', '')}"
            if action == "window_move":
                return f"move window {details.get('title', '')} to ({details.get('x', '')}, {details.get('y', '')})"
            if action == "window_always_on_top":
                return f"always-on-top {details.get('enable', '')} for {details.get('title', '')}"
            if action == "window_show_desktop":
                return "toggle show desktop"
            if action == "window_minimize_all":
                return "minimize all windows"
            if action == "window_lock":
                return "lock workstation"
            if action == "window_print":
                return f"print file: {details.get('path', '')}"
            return str(target)

        if action.startswith("system_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            if action == "system_service":
                return f"service {details.get('action', '')}: {details.get('service_name', '')}"
            if action == "system_env_var":
                return f"env var {details.get('scope', '')}::{details.get('name', '')}={details.get('value', '')}"
            if action == "system_firewall":
                return f"firewall {details.get('profile', '')} -> {details.get('state', '')}"
            if action == "system_defender_scan":
                return f"Defender {details.get('scan_type', '')} scan"
            if action == "system_create_user":
                return f"create user: {details.get('username', '')}"
            if action == "system_delete_user":
                return f"delete user: {details.get('username', '')}"
            if action == "system_set_password":
                return f"set password for: {details.get('username', '')}"
            if action == "system_feature":
                return f"feature {details.get('action', '')}: {details.get('feature_name', '')}"
            return str(target)

        if action.startswith("power_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            if action == "power_sleep":
                return "put PC to sleep"
            if action == "power_hibernate":
                return "hibernate PC"
            if action == "power_restart":
                return "restart PC"
            if action == "power_shutdown":
                return "shut down PC"
            if action == "power_volume_set":
                return f"set volume to {details.get('level', '')}%"
            if action == "power_volume_mute":
                return f"volume mute: {details.get('muted', '')}"
            if action == "power_brightness":
                return f"set brightness to {details.get('level', '')}%"
            if action == "power_plan":
                return f"set power plan: {details.get('plan_guid', '')}"
            return str(target)

        if action.startswith("filesystem_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            if action == "filesystem_recycle_empty":
                return "empty Recycle Bin"
            if action == "filesystem_recycle_restore":
                return f"restore from Recycle Bin: {details.get('name', '')}"
            if action == "filesystem_attributes_set":
                return f"attributes: {details.get('path', '')}"
            if action == "filesystem_zip":
                return f"zip: {details.get('source', '')} -> {details.get('destination', '')}"
            return str(target)

        if action.startswith("network_"):
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            if action == "network_dhcp":
                return "release and renew DHCP lease"
            if action == "network_dns_flush":
                return "flush DNS cache"
            if action == "network_wifi_connect":
                return f"connect to Wi-Fi: {details.get('ssid', '')}"
            if action == "network_drive_map":
                return f"map {details.get('drive', '')} to {details.get('path', '')}"
            if action == "network_drive_disconnect":
                return f"disconnect {details.get('drive', '')}"
            return str(target)

        if action == "clipboard_input_block":
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            return f"input block: {details.get('block', '')}"

        if action == "notify_toast":
            try:
                details = json.loads(target)
            except (TypeError, json.JSONDecodeError):
                return str(target)
            if not isinstance(details, dict):
                return str(target)
            return f"toast: {details.get('title', '')}"

        return str(target)

    def _log(self, steps, allowed):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actions": [step["action"] for step in steps],
            "targets": [
                {
                    "action": step["action"],
                    "target": self._describe_target(step),
                }
                for step in steps
            ],
            "allowed": allowed,
        }
        with self.log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(record) + "\n")


permissions = PermissionManager()
