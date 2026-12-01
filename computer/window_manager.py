import ctypes
import ctypes.wintypes as wintypes
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pyautogui
import pygetwindow as gw


class WindowManagerError(Exception):
    pass


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

HWND_BROADCAST = 0xFFFF
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
MONITOR_ON = -1
MONITOR_OFF = 2
MONITOR_STANDBY = 1

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_RESTORE = 9

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_VISIBLE = 0x10000000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000


class WindowManager:

    def __init__(self):
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.05

    # ======================================
    # WINDOW ENUMERATION
    # ======================================

    def list_windows(self, include_hidden=False):
        windows = []
        for window in gw.getAllWindows():
            title = window.title.strip()
            if not title:
                continue
            if not include_hidden and not window.visible:
                continue
            try:
                handle = getattr(window, "_hWnd", 0)
                process_id = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(handle, ctypes.byref(process_id))
                try:
                    import psutil
                    process_name = psutil.Process(process_id.value).name()
                except Exception:
                    process_name = ""
            except Exception:
                handle = 0
                process_name = ""
            windows.append({
                "title": title,
                "handle": handle,
                "process": process_name,
                "visible": bool(window.visible),
                "minimized": bool(window.isMinimized),
                "maximized": bool(window.isMaximized),
                "left": window.left,
                "top": window.top,
                "width": window.width,
                "height": window.height,
            })
        windows.sort(key=lambda w: w["title"].casefold())
        return windows

    def find_window(self, title, partial=True):
        target = title.strip().strip('"')
        windows = self.list_windows(include_hidden=True)
        exact = [w for w in windows if w["title"].casefold() == target.casefold()]
        if exact:
            return exact[0]
        if partial:
            matches = [w for w in windows if target.casefold() in w["title"].casefold()]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                return {"multiple": matches}
        return None

    # ======================================
    # WINDOW STATE
    # ======================================

    def focus_window(self, title):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            matches = "\n".join(w["title"] for w in result["multiple"][:10])
            return f"Several windows match '{title}':\n{matches}\nSpecify which one."

        handle = result["handle"]
        try:
            if result["minimized"]:
                user32.ShowWindow(handle, SW_RESTORE)
            user32.SetForegroundWindow(handle)
            return f"Focused window: {result['title']}"
        except Exception as error:
            return f"Could not focus window: {error}"

    def minimize_window(self, title):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        try:
            user32.ShowWindow(result["handle"], SW_SHOWMINIMIZED)
            return f"Minimized window: {result['title']}"
        except Exception as error:
            return f"Could not minimize window: {error}"

    def maximize_window(self, title):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        try:
            user32.ShowWindow(result["handle"], SW_SHOWMAXIMIZED)
            return f"Maximized window: {result['title']}"
        except Exception as error:
            return f"Could not maximize window: {error}"

    def restore_window(self, title):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        try:
            user32.ShowWindow(result["handle"], SW_RESTORE)
            return f"Restored window: {result['title']}"
        except Exception as error:
            return f"Could not restore window: {error}"

    def close_window(self, title):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        try:
            user32.PostMessageW(result["handle"], 0x0010, 0, 0)  # WM_CLOSE
            return f"Sent close request to: {result['title']}"
        except Exception as error:
            return f"Could not close window: {error}"

    def always_on_top(self, title, enable=True):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        try:
            handle = result["handle"]
            ex_style = user32.GetWindowLongW(handle, GWL_EXSTYLE)
            if enable:
                ex_style |= WS_EX_TOPMOST if hasattr(wintypes, "WS_EX_TOPMOST") else 0x00000008
            else:
                ex_style &= ~0x00000008
            user32.SetWindowLongW(handle, GWL_EXSTYLE, ex_style)
            user32.SetWindowPos(handle, -1 if enable else -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004)
            state = "on" if enable else "off"
            return f"Always-on-top {state} for: {result['title']}"
        except Exception as error:
            return f"Could not set always-on-top: {error}"

    # ======================================
    # WINDOW SNAP / POSITION
    # ======================================

    def _rect_for_monitor(self, handle):
        monitor = user32.MonitorFromWindow(handle, 2)  # MONITOR_DEFAULTTONEAREST
        info = ctypes.create_string_buffer(40)
        ctypes.memmove(info, ctypes.byref(ctypes.c_int(40)), 4)
        if not user32.GetMonitorInfoW(monitor, info):
            return None
        rc = ctypes.cast(info, ctypes.POINTER(ctypes.c_int * 4)).contents
        return rc[0], rc[1], rc[2], rc[3]  # left, top, right, bottom

    def snap_window(self, title, side):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        side = side.casefold()
        if side not in {"left", "right", "top", "bottom", "center", "full"}:
            return "Side must be left, right, top, bottom, center, or full."
        rect = self._rect_for_monitor(result["handle"])
        if rect is None:
            return "Could not determine monitor bounds."
        left, top, right, bottom = rect
        width = right - left
        height = bottom - top
        try:
            if side == "left":
                new_rect = (left, top, left + width // 2, bottom)
            elif side == "right":
                new_rect = (left + width // 2, top, right, bottom)
            elif side == "top":
                new_rect = (left, top, right, top + height // 2)
            elif side == "bottom":
                new_rect = (left, top + height // 2, right, bottom)
            elif side == "center":
                new_rect = (
                    left + width // 4,
                    top + height // 4,
                    left + 3 * width // 4,
                    top + 3 * height // 4,
                )
            else:  # full
                new_rect = (left, top, right, bottom)
            user32.MoveWindow(result["handle"], *new_rect, True)
            return f"Snapped window '{result['title']}' to {side}."
        except Exception as error:
            return f"Could not snap window: {error}"

    def move_window(self, title, x, y, width=None, height=None):
        result = self.find_window(title)
        if result is None:
            return f"Window '{title}' not found."
        if isinstance(result, dict) and "multiple" in result:
            return f"Several windows match '{title}'. Specify which one."
        try:
            w = width if width is not None else result["width"]
            h = height if height is not None else result["height"]
            user32.MoveWindow(result["handle"], int(x), int(y), int(w), int(h), True)
            return f"Moved window '{result['title']}' to ({x}, {y})."
        except Exception as error:
            return f"Could not move window: {error}"

    # ======================================
    # DESKTOP / SHOW DESKTOP
    # ======================================

    def show_desktop(self):
        try:
            user32.keybd_event(0x5B, 0, 0, 0)   # LWIN down
            user32.keybd_event(0x44, 0, 0, 0)   # D down
            user32.keybd_event(0x44, 0, 0x0002, 0)  # D up
            user32.keybd_event(0x5B, 0, 0x0002, 0)  # LWIN up
            return "Show desktop toggled."
        except Exception as error:
            return f"Could not toggle show desktop: {error}"

    def minimize_all(self):
        try:
            user32.keybd_event(0x5B, 0, 0, 0)   # LWIN down
            user32.keybd_event(0x4D, 0, 0, 0)   # M down
            user32.keybd_event(0x4D, 0, 0x0002, 0)  # M up
            user32.keybd_event(0x5B, 0, 0x0002, 0)  # LWIN up
            return "All windows minimized."
        except Exception as error:
            return f"Could not minimize all windows: {error}"

    # ======================================
    # HOTKEYS
    # ======================================

    def press_hotkey(self, keys):
        try:
            pyautogui.hotkey(*keys)
            return f"Pressed hotkey: {' + '.join(keys)}"
        except Exception as error:
            return f"Could not press hotkey: {error}"

    def lock_workstation(self):
        try:
            user32.LockWorkStation()
            return "Workstation locked."
        except Exception as error:
            return f"Could not lock workstation: {error}"

    # ======================================
    # PRINTER
    # ======================================

    def default_printer(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows NT\CurrentVersion\Windows") as key:
                printer, _ = winreg.QueryValueEx(key, "Device")
            return f"Default printer: {printer}"
        except Exception as error:
            return f"Could not read default printer: {error}"

    def print_file(self, path):
        try:
            target = Path(path).expanduser().resolve()
            if not target.exists():
                return f"File does not exist: {target}"
            os.startfile(str(target), "print")
            return f"Sent to print: {target.name}"
        except Exception as error:
            return f"Could not print file: {error}"


windows = WindowManager()
