import ctypes
import ctypes.wintypes as wintypes
import os
import subprocess
import time


class PowerHardwareError(Exception):
    pass


kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
powrprof = ctypes.windll.powrprof

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002


class PowerHardware:

    def __init__(self):
        self._keep_awake_state = None

    # ======================================
    # POWER ACTIONS (require confirmation)
    # ==================================____

    def sleep(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to put the PC to sleep."
        try:
            powrprof.SetSuspendState(0, 0, 0)
            return "Putting PC to sleep."
        except Exception as error:
            raise PowerHardwareError(f"Could not sleep: {error}")

    def hibernate(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to hibernate the PC."
        try:
            powrprof.SetSuspendState(1, 0, 0)
            return "Hibernating PC."
        except Exception as error:
            raise PowerHardwareError(f"Could not hibernate: {error}")

    def restart(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to restart the PC."
        try:
            subprocess.run(["shutdown.exe", "/r", "/t", "0"], capture_output=True, text=True, timeout=10)
            return "Restarting PC."
        except Exception as error:
            raise PowerHardwareError(f"Could not restart: {error}")

    def shutdown(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to shut down the PC."
        try:
            subprocess.run(["shutdown.exe", "/s", "/t", "0"], capture_output=True, text=True, timeout=10)
            return "Shutting down PC."
        except Exception as error:
            raise PowerHardwareError(f"Could not shut down: {error}")

    def abort_shutdown(self):
        try:
            subprocess.run(["shutdown.exe", "/a"], capture_output=True, text=True, timeout=10)
            return "Shutdown aborted."
        except Exception as error:
            return f"Could not abort shutdown: {error}"

    # ======================================
    # KEEP AWAKE
    # ==================================____

    def keep_awake(self, enable=True):
        try:
            flags = ES_CONTINUOUS
            if enable:
                flags |= ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
            previous = kernel32.SetThreadExecutionState(flags)
            self._keep_awake_state = previous if enable else None
            return f"Keep-awake {'enabled' if enable else 'disabled'}."
        except Exception as error:
            raise PowerHardwareError(f"Could not set keep-awake: {error}")

    # ======================================
    # BATTERY / POWER
    # ==================================____

    def battery_status(self):
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance -ClassName Win32_Battery | Select-Object EstimatedChargeRemaining, BatteryStatus, PowerOnline | ConvertTo-Json"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read battery status: {result.stderr.strip()}"
            return result.stdout.strip() or "No battery information available."
        except Exception as error:
            raise PowerHardwareError(f"Could not read battery status: {error}")

    def power_plan(self):
        try:
            result = subprocess.run(
                ["powercfg", "/L"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read power plans: {result.stderr.strip()}"
            return result.stdout.strip()
        except Exception as error:
            raise PowerHardwareError(f"Could not read power plans: {error}")

    def set_power_plan(self, plan_guid, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to set power plan {plan_guid}."
        try:
            result = subprocess.run(
                ["powercfg", "/S", plan_guid],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Power plan set to {plan_guid}."
            return f"Could not set power plan: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            raise PowerHardwareError(f"Could not set power plan: {error}")

    # ======================================
    # VOLUME / AUDIO
    # ==================================____

    def volume_get(self):
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            level = volume.GetMasterVolumeLevelScalar()
            muted = volume.GetMute()
            return {
                "volume_percent": round(level * 100),
                "muted": bool(muted),
            }
        except Exception as error:
            return f"Could not read volume: {error}"

    def volume_set(self, level):
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            volume.SetMasterVolumeLevelScalar(max(0.0, min(1.0, level / 100.0)), None)
            return f"Volume set to {level}%."
        except Exception as error:
            return f"Could not set volume: {error}"

    def volume_mute(self, muted=True):
        try:
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            volume.SetMute(bool(muted), None)
            return f"Volume {'muted' if muted else 'unmuted'}."
        except Exception as error:
            return f"Could not mute volume: {error}"

    # ======================================
    # DISPLAY / BRIGHTNESS
    # ==================================____

    def brightness_get(self):
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1 CurrentBrightness | ConvertTo-Json"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                return f"Could not read brightness: {result.stderr.strip()}"
            return result.stdout.strip() or "Brightness information unavailable."
        except Exception as error:
            return f"Could not read brightness: {error}"

    def brightness_set(self, level, confirmed=False):
        if not 0 <= level <= 100:
            return "Brightness level must be between 0 and 100."
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to set brightness to {level}%."
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"Brightness set to {level}%."
            return f"Could not set brightness: {result.stderr.strip() or result.stdout.strip()}"
        except Exception as error:
            return f"Could not set brightness: {error}"

    def turn_off_display(self):
        try:
            user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)
            return "Display turned off."
        except Exception as error:
            return f"Could not turn off display: {error}"

    # ======================================
    # SYSTEM STATUS
    # ==================================____

    def status(self):
        return {
            "keep_awake_active": self._keep_awake_state is not None,
        }


power = PowerHardware()
