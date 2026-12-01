import ctypes
import getpass
import json
import os
import subprocess
import time
import winreg
from pathlib import Path


class SystemAdminError(Exception):
    pass


class SystemAdmin:
    # ======================================
    # SERVICES
    # ======================================

    def list_services(self):
        try:
            result = subprocess.run(
                ["sc.exe", "query", "type=", "service", "state=", "all"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not list services: {result.stderr.strip()}"
            services = []
            current = {}
            for line in result.stdout.splitlines():
                line = line.strip()
                if not line:
                    if current:
                        services.append(current)
                        current = {}
                    continue
                if ":" in line:
                    key, value = line.split(":", 1)
                    current[key.strip().lower()] = value.strip()
            if current:
                services.append(current)
            return [
                {
                    "name": s.get("service_name", ""),
                    "display_name": s.get("display_name", ""),
                    "state": s.get("state", ""),
                }
                for s in services
            ]
        except Exception as error:
            raise SystemAdminError(f"Could not list services: {error}")

    def service_action(self, service_name, action, confirmed=False):
        if action not in {"start", "stop", "restart"}:
            return "Action must be start, stop, or restart."
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to {action} the service: {service_name}"
        try:
            if action == "restart":
                stop_result = subprocess.run(
                    ["sc.exe", "stop", service_name],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if stop_result.returncode != 0:
                    state = self._service_state(service_name)
                    if state != "STOPPED":
                        return (
                            "Service restart failed while stopping it: "
                            f"{stop_result.stderr.strip() or stop_result.stdout.strip()}"
                        )

                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    if self._service_state(service_name) == "STOPPED":
                        break
                    time.sleep(0.25)
                else:
                    return f"Service {service_name} did not stop before timeout."

                result = subprocess.run(
                    ["sc.exe", "start", service_name],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            else:
                result = subprocess.run(
                    ["sc.exe", action, service_name],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            if result.returncode == 0:
                verb = {
                    "start": "started",
                    "stop": "stopped",
                    "restart": "restarted",
                }[action]
                return f"Service {service_name} {verb}."
            return f"Service {action} failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"Service action failed: {error}")

    @staticmethod
    def _service_state(service_name):
        result = subprocess.run(
            ["sc.exe", "query", service_name],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return ""
        for line in result.stdout.splitlines():
            if "STATE" in line.upper() and ":" in line:
                return line.rsplit(None, 1)[-1].upper()
        return ""

    # ======================================
    # ENVIRONMENT VARIABLES
    # ==================================____

    def _env_hive(self, scope):
        if scope == "user":
            return winreg.HKEY_CURRENT_USER, r"Environment"
        if scope == "machine":
            return winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
        return None, None

    def list_env_vars(self, scope="user"):
        hive, subkey = self._env_hive(scope)
        if hive is None:
            return "Scope must be user or machine."
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                vars_ = {}
                index = 0
                while True:
                    try:
                        name, value, val_type = winreg.EnumValue(key, index)
                        vars_[name] = {"value": value, "type": val_type}
                        index += 1
                    except OSError:
                        break
            return vars_
        except Exception as error:
            raise SystemAdminError(f"Could not list environment variables: {error}")

    def set_env_var(self, name, value, scope="user", confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to set {scope} environment variable {name}={value}"
        hive, subkey = self._env_hive(scope)
        if hive is None:
            return "Scope must be user or machine."
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_EXPAND_SZ, value)
            # Broadcast change to all windows
            ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, None
            )
            return f"Set {scope} environment variable {name}={value}"
        except Exception as error:
            raise SystemAdminError(f"Could not set environment variable: {error}")

    # ======================================
    # WINDOWS FIREWALL
    # ======================================

    def firewall_status(self):
        try:
            result = subprocess.run(
                ["netsh", "advfirewall", "show", "allprofiles", "state"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read firewall status: {result.stderr.strip()}"
            return result.stdout.strip() or "Firewall status unavailable."
        except Exception as error:
            raise SystemAdminError(f"Could not read firewall status: {error}")

    def firewall_set_profile(self, profile, state, confirmed=False):
        if profile not in {"domain", "private", "public", "allprofiles"}:
            return "Profile must be domain, private, public, or allprofiles."
        if state not in {"on", "off"}:
            return "State must be on or off."
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to turn firewall {state} for {profile}."
        try:
            result = subprocess.run(
                ["netsh", "advfirewall", "set", profile, "state", state],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Firewall {profile} set to {state}."
            return f"Firewall change failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"Firewall change failed: {error}")

    # ======================================
    # WINDOWS DEFENDER
    # ==================================____

    def defender_status(self):
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-MpComputerStatus | Select-Object AMServiceEnabled, AntispywareEnabled, AntivirusEnabled, RealTimeProtectionEnabled | ConvertTo-Json"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read Defender status: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise SystemAdminError(f"Could not read Defender status: {error}")

    def defender_scan(self, scan_type="quick", confirmed=False):
        if scan_type not in {"quick", "full"}:
            return "Scan type must be quick or full."
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to start a Defender {scan_type} scan."
        try:
            cmd = f"Start-MpScan -ScanType {'QuickScan' if scan_type == 'quick' else 'FullScan'}"
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", cmd],
                capture_output=True, text=True, timeout=60,
            )
            if result.returncode == 0:
                return f"Defender {scan_type} scan started."
            return f"Defender scan failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"Defender scan failed: {error}")

    # ======================================
    # LOCAL USERS
    # ==================================____

    def list_users(self):
        try:
            result = subprocess.run(
                ["net", "user"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not list users: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise SystemAdminError(f"Could not list users: {error}")

    def create_user(self, username, password, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to create local user {username}."
        try:
            result = subprocess.run(
                ["net", "user", username, password, "/add"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Local user {username} created."
            return f"User creation failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"User creation failed: {error}")

    def delete_user(self, username, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to delete local user {username}."
        try:
            result = subprocess.run(
                ["net", "user", username, "/delete"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Local user {username} deleted."
            return f"User deletion failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"User deletion failed: {error}")

    def set_user_password(self, username, password, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to change password for {username}."
        try:
            result = subprocess.run(
                ["net", "user", username, password],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Password changed for {username}."
            return f"Password change failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"Password change failed: {error}")

    # ======================================
    # EVENT LOGS
    # ==================================____

    def event_logs(self, log_name="System", limit=20):
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"Get-EventLog -LogName '{log_name}' -Newest {limit} | Select-Object TimeGenerated, EntryType, Source, Message | ConvertTo-Json -Depth 2"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read event log: {result.stderr.strip()}"
            return result.stdout.strip() or "No events found."
        except Exception as error:
            raise SystemAdminError(f"Could not read event log: {error}")

    # ======================================
    # WINDOWS FEATURES
    # ==================================____

    def windows_features(self):
        try:
            result = subprocess.run(
                ["dism.exe", "/online", "/get-features"],
                capture_output=True, text=True, timeout=60,
            )
            if result.returncode != 0:
                return f"Could not list Windows features: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise SystemAdminError(f"Could not list Windows features: {error}")

    def windows_feature(self, feature_name, action, confirmed=False):
        if action not in {"enable", "disable"}:
            return "Action must be enable or disable."
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to {action} Windows feature {feature_name}."
        try:
            result = subprocess.run(
                ["dism.exe", "/online", f"/{action}-feature", f"/featurename:{feature_name}", "/norestart"],
                capture_output=True, text=True, timeout=120,
            )
            if result.returncode == 0:
                return f"Windows feature {feature_name} {action}d."
            return f"Feature {action} failed: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise SystemAdminError(f"Feature {action} failed: {error}")


system_admin = SystemAdmin()
