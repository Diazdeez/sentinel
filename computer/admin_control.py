import ctypes
import os
import shutil
import subprocess
import winreg
from pathlib import Path

import psutil

from security.windows_health import get_windows_security_status
from computer.windows_control import pc


class AdminControlError(Exception):
    pass


class AdminControl:

    def __init__(self):
        self.protected_paths = [
            Path(os.environ.get("WINDIR", "C:/Windows")).resolve(),
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files")).resolve(),
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")).resolve(),
            Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")).resolve(),
        ]

    # ======================================
    # ELEVATION
    # ======================================

    def is_admin(self):
        try:
            return ctypes.windll.shell32.IsUserAnAdmin()
        except Exception:
            return False

    def run_as_admin(self, command, confirmed=False):
        if not confirmed:
            return (
                "APPROVAL REQUIRED: Type YES to run the following command with "
                f"administrator privileges:\n{command}"
            )
        try:
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", "cmd.exe", f'/c "{command}"', None, 1
            )
            return f"Launched elevated command: {command}"
        except Exception as error:
            raise AdminControlError(f"Failed to elevate command: {error}")

    # ======================================
    # SYSTEM INFORMATION
    # ======================================

    def system_info(self):
        status = pc.system_status()
        return {
            "admin": self.is_admin(),
            "cpu_percent": status["cpu_usage"],
            "ram_percent": status["ram_usage"],
            "ram_available_gb": status["ram_available_gb"],
            "disk_percent": status["disk_usage"],
            "disk_free_gb": status["disk_free_gb"],
            "process_count": status["running_processes"],
            "boot_time": status["boot_time"],
            "security": get_windows_security_status(),
        }

    # ======================================
    # PROCESS MANAGEMENT
    # ======================================

    def kill_process(self, identifier, confirmed=False):
        if not confirmed:
            return (
                "APPROVAL REQUIRED: Type YES to terminate the process: "
                f"{identifier}"
            )
        try:
            if str(identifier).isdigit():
                process = psutil.Process(int(identifier))
            else:
                matches = [
                    p for p in psutil.process_iter(["name"])
                    if p.info["name"] and identifier.casefold() in p.info["name"].casefold()
                ]
                if not matches:
                    return f"No running process matched '{identifier}'."
                if len(matches) > 1:
                    return (
                        f"Several processes match '{identifier}': "
                        f"{', '.join(p.info['name'] for p in matches[:10])}. "
                        "Specify a process ID instead."
                    )
                process = matches[0]

            name = process.name()
            pid = process.pid
            process.terminate()
            try:
                process.wait(timeout=5)
            except psutil.TimeoutExpired:
                process.kill()
            return f"Terminated process {name} (PID {pid})."
        except psutil.NoSuchProcess:
            return f"Process '{identifier}' no longer exists."
        except psutil.AccessDenied:
            return f"Access denied terminating '{identifier}'. Try running as administrator."
        except Exception as error:
            raise AdminControlError(f"Could not terminate process: {error}")

    def list_processes(self, limit=50):
        processes = []
        for process in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                info = process.info
                processes.append({
                    "pid": info["pid"],
                    "name": info["name"],
                    "cpu_percent": info["cpu_percent"],
                    "memory_percent": round(info["memory_percent"], 2),
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        processes.sort(key=lambda p: p["memory_percent"], reverse=True)
        return processes[:limit]

    # ======================================
    # REGISTRY (READ SAFE / WRITE GUARDED)
    # ======================================

    _HIVES = {
        "hkcu": winreg.HKEY_CURRENT_USER,
        "hklm": winreg.HKEY_LOCAL_MACHINE,
        "hkcr": winreg.HKEY_CLASSES_ROOT,
        "hkusers": winreg.HKEY_USERS,
        "hkcc": winreg.HKEY_CURRENT_CONFIG,
    }

    def _parse_registry_path(self, path):
        parts = path.strip("\\").split("\\", 1)
        hive_name = parts[0].casefold()
        if hive_name not in self._HIVES:
            raise AdminControlError(f"Unknown registry hive: {parts[0]}")
        subkey = parts[1] if len(parts) > 1 else ""
        return self._HIVES[hive_name], subkey

    def registry_read(self, path, value_name=None):
        try:
            hive, subkey = self._parse_registry_path(path)
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                if value_name is None:
                    values = []
                    index = 0
                    while True:
                        try:
                            name, val, val_type = winreg.EnumValue(key, index)
                            values.append({"name": name, "value": val, "type": val_type})
                            index += 1
                        except OSError:
                            break
                    return {"subkey": subkey, "values": values}
                value, val_type = winreg.QueryValueEx(key, value_name)
                return {"subkey": subkey, "name": value_name, "value": value, "type": val_type}
        except AdminControlError:
            raise
        except Exception as error:
            raise AdminControlError(f"Registry read failed: {error}")

    def registry_write(self, path, value_name, value, value_type="string", confirmed=False):
        if not confirmed:
            return (
                f"APPROVAL REQUIRED: Type YES to write registry value "
                f"'{value_name}' at {path}."
            )
        type_map = {
            "string": winreg.REG_SZ,
            "dword": winreg.REG_DWORD,
            "qword": winreg.REG_QWORD,
            "expand": winreg.REG_EXPAND_SZ,
            "multi": winreg.REG_MULTI_SZ,
            "binary": winreg.REG_BINARY,
        }
        if value_type not in type_map:
            return f"Unsupported registry type: {value_type}"
        try:
            hive, subkey = self._parse_registry_path(path)
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, value_name, 0, type_map[value_type], value)
            return f"Wrote registry value '{value_name}' at {path}."
        except AdminControlError:
            raise
        except Exception as error:
            raise AdminControlError(f"Registry write failed: {error}")

    # ======================================
    # PROTECTED PATH HELPERS
    # ======================================

    def is_protected(self, path):
        target = Path(path).resolve()
        for protected in self.protected_paths:
            if target == protected or protected in target.parents:
                return True
        return False

    def delete_protected(self, path, confirmed=False):
        if not confirmed:
            return (
                "APPROVAL REQUIRED: Type YES to delete the file or folder: "
                f"{path}"
            )
        try:
            target = Path(path).expanduser().resolve()
            if not target.exists():
                return f"Path does not exist: {target}"
            if self.is_protected(target):
                return "Deleting protected system files is not permitted."
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            return f"Deleted: {target}"
        except Exception as error:
            raise AdminControlError(f"Deletion failed: {error}")


admin = AdminControl()
