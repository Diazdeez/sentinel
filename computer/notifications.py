import json
import os
import subprocess
import time
from pathlib import Path


class NotificationError(Exception):
    pass


class Notifications:

    def __init__(self):
        self.notification_log = (
            Path(__file__).resolve().parent.parent / "data" / "notifications.jsonl"
        )

    def _log(self, title, body):
        try:
            self.notification_log.parent.mkdir(parents=True, exist_ok=True)
            record = {
                "timestamp": time.time(),
                "title": title,
                "body": body,
            }
            with self.notification_log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception:
            pass

    # ======================================
    # TOAST NOTIFICATIONS (PowerShell / BurntToast)
    # ==================================____

    def toast(self, title, body, duration="short"):
        """Show a Windows toast notification via PowerShell."""
        try:
            ps_script = (
                f"[Windows.UI.Notifications.ToastNotificationManager, "
                f"Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
                f"$template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02; "
                f"$toastXml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template); "
                f"$textElements = $toastXml.GetElementsByTagName('text'); "
                f"$textElements[0].AppendChild($toastXml.CreateTextNode('{title}')); "
                f"$textElements[1].AppendChild($toastXml.CreateTextNode('{body}')); "
                f"$toast = [Windows.UI.Notifications.ToastNotification]::new($toastXml); "
                f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Sentinel').Show($toast)"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode != 0:
                return f"Toast notification failed: {result.stderr.strip()}"
            self._log(title, body)
            return "Toast notification shown."
        except Exception as error:
            raise NotificationError(f"Toast notification failed: {error}")

    def toast_burnttoast(self, title, body, icon=None):
        """Show a toast using the BurntToast module if available."""
        try:
            icon_param = f"-Icon '{icon}'" if icon else ""
            ps_script = (
                f"New-BurntToastNotification -Text '{title}', '{body}' {icon_param} -AppId 'Sentinel'"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode != 0:
                return f"BurntToast failed (module may not be installed): {result.stderr.strip()}"
            self._log(title, body)
            return "BurntToast notification shown."
        except Exception as error:
            raise NotificationError(f"BurntToast notification failed: {error}")

    # ======================================
    # BALLOON TIPS (legacy)
    # ==================================____

    def balloon_tip(self, title, body, timeout=10):
        """Show a legacy tray balloon tip via PowerShell."""
        try:
            ps_script = (
                f"Add-Type -AssemblyName System.Windows.Forms; "
                f"$notify = New-Object System.Windows.Forms.NotifyIcon; "
                f"$notify.Visible = $true; "
                f"$notify.ShowBalloonTip({timeout * 1000}, '{title}', '{body}', 'Info'); "
                f"Start-Sleep -Seconds {timeout}; "
                f"$notify.Dispose()"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True, text=True, timeout=timeout + 10,
            )
            if result.returncode != 0:
                return f"Balloon tip failed: {result.stderr.strip()}"
            self._log(title, body)
            return "Balloon tip shown."
        except Exception as error:
            raise NotificationError(f"Balloon tip failed: {error}")

    # ======================================
    # NOTIFICATION HISTORY
    # ==================================____

    def history(self, limit=50):
        try:
            if not self.notification_log.exists():
                return "No notification history."
            records = []
            with self.notification_log.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        records.append(json.loads(line))
            return records[-limit:]
        except Exception as error:
            raise NotificationError(f"Could not read notification history: {error}")


notify = Notifications()
