import ctypes
import pyautogui
import pygetwindow as gw
import re
import time
import psutil
from pathlib import Path

from computer.ocr import OcrError, extract_text


SCREENSHOT_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "desktop_preview.png"
)


class DesktopControl:

    def __init__(self):
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.5

    # SCREEN INFORMATION
    def screen_info(self):
        return {
            "width": pyautogui.size().width,
            "height": pyautogui.size().height
        }

    # CURRENT MOUSE POSITION
    def mouse_position(self):
        position = pyautogui.position()

        return {
            "x": position.x,
            "y": position.y
        }

    # TAKE SCREENSHOT
    def screenshot(self):
        image = pyautogui.screenshot()

        SCREENSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(SCREENSHOT_PATH))

        result = f"Screenshot saved to {SCREENSHOT_PATH}"
        try:
            text = extract_text(image)
        except OcrError as error:
            return f"{result}\nOCR unavailable: {error}"

        if text:
            return f"{result}\nRecognized text:\n{text}"
        return f"{result}\nNo text detected by OCR."

    # LIST OPEN WINDOWS
    def windows(self):
        return [
            window.title
            for window in gw.getAllWindows()
            if window.title.strip()
        ]

    def window_details(self):
        if not hasattr(ctypes, "windll"):
            raise OSError("Window process details are only available on Windows.")

        user32 = ctypes.windll.user32
        details = []
        for window in gw.getAllWindows():
            title = window.title.strip()
            if not title:
                continue

            handle = getattr(window, "_hWnd", None)
            process_name = ""
            if handle:
                process_id = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(
                    handle,
                    ctypes.byref(process_id),
                )
                try:
                    process_name = psutil.Process(process_id.value).name()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

            details.append({
                "title": title,
                "process": process_name,
            })
        return details

    def active_window(self):
        if not hasattr(ctypes, "windll"):
            raise OSError("Active-window details are only available on Windows.")

        user32 = ctypes.windll.user32
        handle = user32.GetForegroundWindow()
        if not handle:
            return {"title": "", "process": ""}

        title_length = user32.GetWindowTextLengthW(handle)
        title_buffer = ctypes.create_unicode_buffer(title_length + 1)
        user32.GetWindowTextW(handle, title_buffer, len(title_buffer))

        process_id = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(
            handle,
            ctypes.byref(process_id),
        )

        try:
            process_name = psutil.Process(process_id.value).name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            process_name = ""

        return {
            "title": title_buffer.value,
            "process": process_name,
        }

    def close_window(self, target):
        if not isinstance(target, str) or not target.strip():
            return "Please specify the app, file, or folder window to close."

        target = target.strip().strip('"').rstrip("?!").strip()
        target = re.sub(
            r"^(?:the\s+)?(?:file|folder|app|application|program|window)\s+",
            "",
            target,
            flags=re.IGNORECASE,
        )
        if not target:
            return "Please specify the app, file, or folder window to close."

        candidate_names = [target]
        for suffix in (" file", " folder", " window", " app", " application", " program"):
            if target.casefold().endswith(suffix):
                candidate_names.append(target[:-len(suffix)].strip())
        names = {
            name_part.casefold()
            for candidate in candidate_names
            for name_part in (candidate, Path(candidate).name)
            if name_part
        }
        windows = [
            window for window in gw.getAllWindows()
            if window.title and window.title.strip()
        ]
        exact = [
            window for window in windows
            if window.title.strip().casefold() in names
        ]
        matches = exact or [
            window for window in windows
            if any(name and name in window.title.casefold() for name in names)
        ]

        if not matches:
            return f"No open window matched '{target}'."

        closed = []
        failures = []
        for window in matches:
            try:
                window.close()
                closed.append(window.title.strip())
            except Exception as error:
                failures.append(f"{window.title.strip()}: {error}")

        if failures:
            details = "\n".join(failures)
            if closed:
                return (
                    f"Sent close requests to {len(closed)} window(s): "
                    f"{', '.join(closed)}.\nSome windows could not be closed:\n"
                    f"{details}"
                )
            return f"Could not close the matching window(s):\n{details}"

        return (
            f"Sent close requests to {len(closed)} window(s): "
            f"{', '.join(closed)}. Apps may ask to save unsaved work."
        )

    # MOVE MOUSE
    def move_mouse(self, x, y):
        pyautogui.moveTo(x, y, duration=0.5)
        return "Mouse moved."

    # TYPE TEXT
    def type_text(self, text):
        pyautogui.write(text, interval=0.03)
        return "Text entered."

    # CLICK
    def click(self, x, y):
        pyautogui.click(x, y)
        return "Clicked."
        # FIND AND FOCUS A WINDOW
    def focus_window(self, title):

        matches = gw.getWindowsWithTitle(title)

        if not matches:
            return f"Window '{title}' not found."

        window = matches[0]

        try:
            if window.isMinimized:
                window.restore()

            window.activate()

            return f"Focused window: {window.title}"

        except Exception as error:
            return f"Could not focus window: {error}"

    # MAXIMISE WINDOW
    def maximise_window(self, title):

        matches = gw.getWindowsWithTitle(title)

        if not matches:
            return "Window not found."

        matches[0].maximize()
        return "Window maximised."

    # MINIMISE WINDOW
    def minimise_window(self, title):

        matches = gw.getWindowsWithTitle(title)

        if not matches:
            return "Window not found."

        matches[0].minimize()
        return "Window minimised."

    # KEYBOARD SHORTCUT
    def press_key(self, key):

        pyautogui.press(key)
        return f"Pressed {key}."

desktop = DesktopControl()