import ctypes
import ctypes.wintypes as wintypes
import getpass
import os
import time
from dataclasses import dataclass

import pyautogui

from security.windows_health import get_windows_security_status


class UnlockControlError(Exception):
    pass


# Lock screen / logon window class names observed on Windows 10/11.
_LOCK_WINDOW_CLASSES = {
    "screensaverwindow",
    "windows.ui.core.corewindow",
    "applicationframewindow",
    "logonui",
    "windows.corewindow",
}


class UnlockControl:

    def __init__(self):
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32
        self._powersave_state = None

    # ======================================
    # LOCK STATE DETECTION (best effort)
    # ======================================

    def is_locked(self):
        """Return True if the workstation appears to be locked.

        Detection is best effort: we inspect the foreground window class name.
        Modern Windows runs the lock screen on the secure desktop, so this may
        report unlocked even when the workstation is locked.
        """
        try:
            handle = self.user32.GetForegroundWindow()
            if not handle:
                return False
            buffer = ctypes.create_unicode_buffer(256)
            length = self.user32.GetClassNameW(handle, buffer, 256)
            if length == 0:
                return False
            class_name = buffer.value.casefold()
            for locked_class in _LOCK_WINDOW_CLASSES:
                if locked_class in class_name:
                    return True
            return False
        except Exception:
            return False

    # ======================================
    # KEEP RUNNING / WAKE DISPLAY
    # ================================== ES_CONTINUOUS = 0x80000000
    _ES_SYSTEM_REQUIRED = 0x00000001
    _ES_AWAYMODE_REQUIRED = 0x00000040
    _ES_DISPLAY_REQUIRED = 0x00000002

    def keep_awake(self, enable=True):
        """Ask Windows to keep the system running (away mode) so the assistant
        continues operating while the workstation is locked.

        Returns the previous execution state, or None on failure.
        """
        try:
            flags = self._ES_CONTINUOUS
            if enable:
                flags |= self._ES_SYSTEM_REQUIRED | self._ES_AWAYMODE_REQUIRED
            previous = self.kernel32.SetThreadExecutionState(flags)
            self._powersave_state = previous
            return previous
        except Exception as error:
            raise UnlockControlError(f"Could not set execution state: {error}")

    def wake_display(self):
        """Best-effort wake of the display by sending a harmless key event."""
        try:
            self.user32.keybd_event(0x14, 0, 0, 0)   # CAPS LOCK down
            self.user32.keybd_event(0x14, 0, 0x0002, 0)  # CAPS LOCK up
            return "Display wake request sent."
        except Exception as error:
            raise UnlockControlError(f"Could not wake display: {error}")

    # ======================================
    # UNLOCK ATTEMPT
    # ======================================

    def unlock_with_password(self, password=None):
        """Attempt to unlock the workstation by typing the user's password.

        The password is never persisted: it is read once at runtime (via
        getpass when not supplied) and held in memory only for this call.

        IMPORTANT LIMITATION: Windows runs the lock screen / logon UI on the
        secure desktop. A normal user-mode process cannot send keystrokes to
        it. This attempt will succeed only if the process has sufficient
        privilege (for example elevated/SYSTEM) or if a credential provider
        allows it. On a standard locked workstation this will typically fail.
        """
        if password is None:
            password = getpass.getpass("Enter your Windows password: ")
        if not password:
            return "No password provided. Unlock cancelled."

        try:
            if not self.is_locked():
                # Still attempt to dismiss any password prompt that may be present.
                pass

            self.wake_display()
            time.sleep(0.5)

            pyautogui.PAUSE = 0.05
            pyautogui.FAILSAFE = True

            # Wake/attract attention at the lock screen.
            pyautogui.press("enter")
            time.sleep(0.4)

            # Type the password and submit.
            pyautogui.write(password, interval=0.02)
            pyautogui.press("enter")

            # Clear the password from the local variable as soon as possible.
            password = None

            time.sleep(2.0)
            if not self.is_locked():
                return "Unlock attempt completed; workstation no longer appears locked."
            return (
                "Unlock attempt completed, but the workstation still appears "
                "locked. The secure desktop likely blocked input from this "
                "process; elevation or a SYSTEM-privilege service may be required."
            )
        except Exception as error:
            password = None
            raise UnlockControlError(f"Unlock attempt failed: {error}")
        finally:
            password = None

    # ======================================
    # SYSTEM STATUS
    # ======================================

    def status(self):
        return {
            "locked": self.is_locked(),
            "keep_awake_active": self._powersave_state is not None,
            "security": get_windows_security_status(),
        }


unlock = UnlockControl()
