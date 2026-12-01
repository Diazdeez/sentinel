import json
import os
import shutil
import subprocess


class WindowsHealthError(RuntimeError):
    pass


_STATUS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$defender = Get-MpComputerStatus
$firewall = @(Get-NetFirewallProfile | ForEach-Object {
    [PSCustomObject]@{
        name = $_.Name
        enabled = [bool]$_.Enabled
    }
})
[PSCustomObject]@{
    antivirus_enabled = [bool]$defender.AntivirusEnabled
    real_time_protection = [bool]$defender.RealTimeProtectionEnabled
    signature_age_days = [int]$defender.AntivirusSignatureAge
    firewall_profiles = $firewall
} | ConvertTo-Json -Depth 3 -Compress
"""


def get_windows_security_status():
    if os.name != "nt":
        raise WindowsHealthError(
            "Windows Defender and Firewall status are only available on Windows."
        )

    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        raise WindowsHealthError("PowerShell was not found.")

    try:
        result = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                _STATUS_SCRIPT,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WindowsHealthError(
            f"Could not query Windows security status: {error}"
        ) from error

    if result.returncode:
        detail = result.stderr.strip() or "PowerShell returned an error."
        raise WindowsHealthError(
            f"Could not query Windows Defender and Firewall status: {detail}"
        )

    try:
        status = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise WindowsHealthError(
            "Windows security status returned invalid data."
        ) from error

    required = {
        "antivirus_enabled",
        "real_time_protection",
        "signature_age_days",
        "firewall_profiles",
    }
    if not isinstance(status, dict) or not required.issubset(status):
        raise WindowsHealthError(
            "Windows security status was incomplete."
        )
    return status


def format_windows_security_status(status):
    profiles = status["firewall_profiles"]
    profile_lines = [
        f"{profile['name']}: {'On' if profile['enabled'] else 'Off'}"
        for profile in profiles
    ]
    return (
        "WINDOWS SECURITY STATUS (read-only)\n"
        f"Antivirus enabled: {status['antivirus_enabled']}\n"
        f"Real-time protection: {status['real_time_protection']}\n"
        f"Signature age: {status['signature_age_days']} day(s)\n"
        "Firewall profiles:\n"
        + ("\n".join(profile_lines) or "No profiles reported.")
        + "\nThis is a status snapshot, not a full security audit or guarantee."
    )
