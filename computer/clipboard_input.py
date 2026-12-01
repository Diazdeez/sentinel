import ctypes
import ctypes.wintypes as wintypes
import json
import threading
import time
from pathlib import Path


class ClipboardInputError(Exception):
    pass


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

CF_TEXT = 1
CF_UNICODETEXT = 13
CF_HDROP = 15
GHND = 0x0002


class ClipboardInput:

    def __init__(self):
        self._hotkey_listener = None
        self._hotkey_stop = threading.Event()
        self._registered_hotkeys = {}
        self._macro_playing = False

    # ======================================
    # CLIPBOARD
    # ==================================____

    def clipboard_get_text(self):
        try:
            if not user32.OpenClipboard(None):
                return "Could not open clipboard."
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    handle = user32.GetClipboardData(CF_TEXT)
                if not handle:
                    return "Clipboard does not contain text."
                locked = kernel32.GlobalLock(handle)
                if not locked:
                    return "Could not lock clipboard data."
                try:
                    text = ctypes.wstring_at(locked)
                finally:
                    kernel32.GlobalUnlock(handle)
                return text
            finally:
                user32.CloseClipboard()
        except Exception as error:
            raise ClipboardInputError(f"Could not read clipboard: {error}")

    def clipboard_set_text(self, text):
        try:
            if not user32.OpenClipboard(None):
                return "Could not open clipboard."
            try:
                user32.EmptyClipboard()
                encoded = ctypes.create_unicode_buffer(text)
                size = (len(text) + 1) * ctypes.sizeof(ctypes.c_wchar)
                handle = kernel32.GlobalAlloc(GHND, size)
                if not handle:
                    return "Could not allocate clipboard memory."
                locked = kernel32.GlobalLock(handle)
                if not locked:
                    kernel32.GlobalFree(handle)
                    return "Could not lock clipboard memory."
                try:
                    ctypes.memmove(locked, encoded, size)
                finally:
                    kernel32.GlobalUnlock(handle)
                user32.SetClipboardData(CF_UNICODETEXT, handle)
                return "Clipboard text set."
            finally:
                user32.CloseClipboard()
        except Exception as error:
            raise ClipboardInputError(f"Could not set clipboard: {error}")

    def clipboard_clear(self):
        try:
            if not user32.OpenClipboard(None):
                return "Could not open clipboard."
            try:
                user32.EmptyClipboard()
                return "Clipboard cleared."
            finally:
                user32.CloseClipboard()
        except Exception as error:
            raise ClipboardInputError(f"Could not clear clipboard: {error}")

    # ======================================
    # MACROS
    # ==================================____

    def macro_record(self, duration_seconds=10):
        """Record mouse and keyboard events for playback (best effort)."""
        try:
            import pynput
            from pynput import mouse, keyboard
        except ImportError:
            return "pynput not installed. Install with: pip install pynput"

        events = []
        stop = threading.Event()

        def on_move(x, y):
            events.append({"t": time.time(), "type": "move", "x": x, "y": y})

        def on_click(x, y, button, pressed):
            events.append({
                "t": time.time(), "type": "click", "x": x, "y": y,
                "button": str(button), "pressed": pressed,
            })

        def on_scroll(x, y, dx, dy):
            events.append({"t": time.time(), "type": "scroll", "x": x, "y": y, "dx": dx, "dy": dy})

        def on_press(key):
            events.append({"t": time.time(), "type": "key_down", "key": str(key)})

        def on_release(key):
            events.append({"t": time.time(), "type": "key_up", "key": str(key)})
            if key == keyboard.Key.esc:
                stop.set()
                return False

        mouse_listener = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
        keyboard_listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        mouse_listener.start()
        keyboard_listener.start()

        deadline = time.time() + duration_seconds
        while time.time() < deadline and not stop.is_set():
            time.sleep(0.1)

        stop.set()
        mouse_listener.stop()
        keyboard_listener.stop()

        macro_path = Path(__file__).resolve().parent.parent / "data" / "macros"
        macro_path.mkdir(parents=True, exist_ok=True)
        file_path = macro_path / f"macro_{int(time.time())}.json"
        with file_path.open("w", encoding="utf-8") as f:
            json.dump(events, f, indent=2)

        return f"Recorded {len(events)} events to {file_path.name} (press Esc to stop early)."

    def macro_play(self, macro_file, iterations=1):
        """Play back a recorded macro file."""
        if self._macro_playing:
            return "A macro is already playing."
        try:
            path = Path(macro_file).expanduser().resolve()
            if not path.exists():
                return f"Macro file not found: {path}"
            with path.open("r", encoding="utf-8") as f:
                events = json.load(f)

            try:
                import pynput
                from pynput import mouse, keyboard
            except ImportError:
                return "pynput not installed. Install with: pip install pynput"

            self._macro_playing = True
            try:
                mouse_ctrl = mouse.Controller()
                keyboard_ctrl = keyboard.Controller()

                button_map = {
                    "Button.left": mouse.Button.left,
                    "Button.right": mouse.Button.right,
                    "Button.middle": mouse.Button.middle,
                }

                key_map = {
                    "Key.ctrl": keyboard.Key.ctrl,
                    "Key.alt": keyboard.Key.alt,
                    "Key.shift": keyboard.Key.shift,
                    "Key.cmd": keyboard.Key.cmd,
                    "Key.space": keyboard.Key.space,
                    "Key.enter": keyboard.Key.enter,
                    "Key.tab": keyboard.Key.tab,
                    "Key.esc": keyboard.Key.esc,
                    "Key.backspace": keyboard.Key.backspace,
                    "Key.delete": keyboard.Key.delete,
                    "Key.up": keyboard.Key.up,
                    "Key.down": keyboard.Key.down,
                    "Key.left": keyboard.Key.left,
                    "Key.right": keyboard.Key.right,
                }

                def resolve_key(k):
                    if k in key_map:
                        return key_map[k]
                    if k.startswith("'") and k.endswith("'"):
                        return k[1:-1]
                    return k

                start = time.time()
                base_t = events[0]["t"] if events else 0
                for _ in range(iterations):
                    for event in events:
                        if not self._macro_playing:
                            break
                        elapsed = time.time() - start
                        target = event["t"] - base_t
                        wait = target - elapsed
                        if wait > 0:
                            time.sleep(wait)
                        etype = event["type"]
                        if etype == "move":
                            mouse_ctrl.position = (event["x"], event["y"])
                        elif etype == "click":
                            btn = button_map.get(event["button"], mouse.Button.left)
                            mouse_ctrl.position = (event["x"], event["y"])
                            if event["pressed"]:
                                mouse_ctrl.press(btn)
                            else:
                                mouse_ctrl.release(btn)
                        elif etype == "scroll":
                            mouse_ctrl.scroll(event["dx"], event["dy"])
                        elif etype == "key_down":
                            key = resolve_key(event["key"])
                            keyboard_ctrl.press(key)
                        elif etype == "key_up":
                            key = resolve_key(event["key"])
                            keyboard_ctrl.release(key)
            finally:
                self._macro_playing = False

            return f"Played macro {path.name} ({iterations} iteration(s))."
        except Exception as error:
            self._macro_playing = False
            raise ClipboardInputError(f"Macro play failed: {error}")

    def macro_stop(self):
        self._macro_playing = False
        return "Macro playback stopped."

    # ======================================
    # GLOBAL HOTKEYS
    # ==================================____

    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_WIN = 0x0008
    WM_HOTKEY = 0x0312

    def register_hotkey(self, name, modifiers, key, callback=None):
        """Register a global hotkey. Returns a hotkey ID."""
        try:
            hk_id = len(self._registered_hotkeys) + 1
            mod = 0
            for m in modifiers:
                m = m.casefold()
                if m == "alt":
                    mod |= self.MOD_ALT
                elif m == "ctrl" or m == "control":
                    mod |= self.MOD_CONTROL
                elif m == "shift":
                    mod |= self.MOD_SHIFT
                elif m == "win":
                    mod |= self.MOD_WIN
            vk = user32.VkKeyScanW(key)
            if vk == -1:
                return f"Could not map key '{key}' to a virtual key."
            if not user32.RegisterHotKey(None, hk_id, mod, vk & 0xFF):
                return f"Failed to register hotkey {name} (may already be in use)."
            self._registered_hotkeys[hk_id] = {
                "name": name,
                "modifiers": modifiers,
                "key": key,
                "callback": callback,
            }
            return f"Registered hotkey {name}: {' + '.join(modifiers)} + {key}"
        except Exception as error:
            raise ClipboardInputError(f"Could not register hotkey: {error}")

    def unregister_hotkey(self, name):
        for hk_id, info in list(self._registered_hotkeys.items()):
            if info["name"] == name:
                user32.UnregisterHotKey(None, hk_id)
                del self._registered_hotkeys[hk_id]
                return f"Unregistered hotkey {name}."
        return f"Hotkey '{name}' not found."

    def list_hotkeys(self):
        return [
            {"name": info["name"], "modifiers": info["modifiers"], "key": info["key"]}
            for info in self._registered_hotkeys.values()
        ]

    def start_hotkey_listener(self):
        """Block and dispatch registered hotkeys. Call in a background thread."""
        if self._hotkey_listener and self._hotkey_listener.is_alive():
            return "Hotkey listener already running."
        self._hotkey_stop.clear()
        msg = ctypes.wintypes.MSG()

        def loop():
            while not self._hotkey_stop.is_set():
                if user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == self.WM_HOTKEY:
                        hk_id = msg.wParam
                        info = self._registered_hotkeys.get(hk_id)
                        if info and info["callback"]:
                            try:
                                info["callback"]()
                            except Exception:
                                pass
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))

        self._hotkey_listener = threading.Thread(target=loop, daemon=True)
        self._hotkey_listener.start()
        return "Global hotkey listener started."

    def stop_hotkey_listener(self):
        self._hotkey_stop.set()
        user32.PostThreadMessageW(
            self._hotkey_listener.ident if self._hotkey_listener else 0,
            0x0012, 0, 0
        ) if self._hotkey_listener else None
        return "Hotkey listener stopped."

    # ======================================
    # INPUT BLOCK
    # ==================================____

    def block_input(self, block=True):
        try:
            user32.BlockInput(bool(block))
            return f"Input {'blocked' if block else 'unblocked'}."
        except Exception as error:
            return f"Could not {'block' if block else 'unblock'} input: {error}"


clipboard_input = ClipboardInput()
