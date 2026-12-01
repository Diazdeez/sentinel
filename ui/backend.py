"""Qt bridge for Sentinel chat, file browsing, approvals, and system metrics."""

from __future__ import annotations

import importlib.util
import math
import os
import platform
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from pathlib import Path

import psutil
from PySide6.QtCore import QObject, Property, QSettings, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QFileDialog

from agents.project_analysis_agent import analyze_workspace
from core.brain import stream_ai
from computer.desktop_control import desktop
from computer.project_workspace import (
    MAX_DIRECT_READ_CHARS,
    MAX_EDITOR_CHARS,
    ProjectWorkspace,
    ProjectWorkspaceError,
)
from computer.voice_input import VoiceInputError, VoiceOutputError, listen_once, speak_text
from security.permissions import permissions
from sentinel_cli.dispatcher import dispatch_command, dispatch_feedback
from memory.memory_manager import memory


class ChatWorker(QThread):
    chunk = Signal(str, str)
    status = Signal(str, str)
    failed = Signal(str, str)

    def __init__(
        self,
        prompt: str,
        request_id: str,
        parent: QObject | None = None,
        file_context: dict | None = None,
        awareness_context: dict | None = None,
    ):
        super().__init__(parent)
        self.prompt = prompt
        self.request_id = request_id
        self.file_context = file_context
        self.awareness_context = awareness_context

    @staticmethod
    def _workspace_context(root: str, question: str, status_callback=None):
        content = analyze_workspace(
            root,
            question,
            status_callback=status_callback,
        )
        return {
            "path": f"Workspace analysis: {root}",
            "content": content,
            "deep_analysis": True,
        }

    def run(self):
        try:
            file_context = self.file_context
            if (
                isinstance(file_context, dict)
                and file_context.get("kind") == "workspace"
            ):
                file_context = self._workspace_context(
                    str(file_context.get("root", "")),
                    self.prompt,
                    status_callback=lambda message: self.status.emit(
                        self.request_id,
                        str(message),
                    ),
                )
            response = (
                None
                if file_context is not None or self.awareness_context is not None
                else dispatch_command(self.prompt)
            )
            if response is not None:
                response = str(response)
                if response.startswith("Contents of "):
                    heading, separator, content = response.partition("\n")
                    if separator:
                        file_context = {
                            "path": heading[len("Contents of "):].rstrip(":"),
                            "content": content,
                        }
                if file_context is None:
                    if response:
                        self.chunk.emit(self.request_id, response)
                    return

            if file_context is None:
                response = dispatch_feedback(self.prompt)
                if response is not None:
                    if response:
                        self.chunk.emit(self.request_id, str(response))
                    return

            for part in stream_ai(
                self.prompt,
                status_callback=lambda message: self.status.emit(
                    self.request_id,
                    str(message),
                ),
                file_context=file_context,
                awareness_context=self.awareness_context,
            ):
                if part:
                    self.chunk.emit(self.request_id, str(part))
        except Exception as error:
            self.failed.emit(self.request_id, str(error))


class FileListWorker(QThread):
    loaded = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, root: str, generation: int, parent=None):
        super().__init__(parent)
        self.root = root
        self.generation = generation

    def run(self):
        try:
            entries = ProjectWorkspace(self.root).list_readable_files()
            self.loaded.emit(self.generation, entries)
        except Exception as error:
            self.failed.emit(self.generation, str(error))


class FileSearchWorker(QThread):
    loaded = Signal(int, object, int, bool)
    failed = Signal(int, str)

    def __init__(self, root: str, query: str, generation: int, parent=None):
        super().__init__(parent)
        self.root = root
        self.query = query
        self.generation = generation
        self.entries = []

    def set_entries(self, entries):
        self.entries = list(entries)

    def run(self):
        try:
            files, scanned_files, incomplete = ProjectWorkspace(self.root).search_readable_files(
                self.query,
                entries=self.entries,
                should_cancel=self.isInterruptionRequested,
            )
            self.loaded.emit(
                self.generation,
                files,
                scanned_files,
                incomplete,
            )
        except Exception as error:
            self.failed.emit(self.generation, str(error))


class FileReadWorker(QThread):
    loaded = Signal(int, str, str)
    failed = Signal(int, str, str)

    def __init__(self, root: str, relative_path: str, generation: int, parent=None):
        super().__init__(parent)
        self.root = root
        self.relative_path = relative_path
        self.generation = generation

    def run(self):
        try:
            content = ProjectWorkspace(self.root).read_file(self.relative_path)
            self.loaded.emit(self.generation, self.relative_path, content)
        except Exception as error:
            self.failed.emit(self.generation, self.relative_path, str(error))


class FileEditReadWorker(QThread):
    loaded = Signal(int, str, str)
    failed = Signal(int, str, str)

    def __init__(self, root: str, relative_path: str, generation: int, parent=None):
        super().__init__(parent)
        self.root = root
        self.relative_path = relative_path
        self.generation = generation

    def run(self):
        try:
            content = ProjectWorkspace(self.root).read_editable_file(
                self.relative_path
            )
            self.loaded.emit(self.generation, self.relative_path, content)
        except Exception as error:
            self.failed.emit(self.generation, self.relative_path, str(error))


class FileSaveWorker(QThread):
    saved = Signal(int, str, str)
    cancelled = Signal(int)
    failed = Signal(int, str)

    def __init__(
        self,
        root: str,
        relative_path: str,
        expected_content: str,
        new_content: str,
        generation: int,
        parent=None,
    ):
        super().__init__(parent)
        self.root = root
        self.relative_path = relative_path
        self.expected_content = expected_content
        self.new_content = new_content
        self.generation = generation

    def run(self):
        try:
            workspace = ProjectWorkspace(self.root)
            if len(self.new_content) > MAX_EDITOR_CHARS:
                raise ProjectWorkspaceError(
                    f"Edited content exceeds the {MAX_EDITOR_CHARS:,}-character limit."
                )
            if not workspace.is_editable_file(self.relative_path):
                raise ProjectWorkspaceError(
                    "This file type or path is not allowed for direct editing."
                )
            current = workspace.read_editable_file(self.relative_path)
            if current != self.expected_content:
                raise ProjectWorkspaceError(
                    "The file changed after it was opened. Refresh it before saving."
                )
            plan = {
                "goal": "Save edits to the selected workspace file",
                "steps": [{
                    "action": "edit_project",
                    "target": json.dumps({
                        "root": self.root,
                        "files": [self.relative_path],
                    }),
                }],
            }
            if not permissions.confirm_plan(plan):
                self.cancelled.emit(self.generation)
                return
            workspace.replace_text_file(
                self.relative_path,
                self.expected_content,
                self.new_content,
            )
            self.saved.emit(
                self.generation,
                self.relative_path,
                self.new_content,
            )
        except Exception as error:
            self.failed.emit(self.generation, str(error))


class VoiceWorker(QThread):
    transcript = Signal(str)
    failed = Signal(str)

    def run(self):
        try:
            text = listen_once()
            if text:
                self.transcript.emit(text)
            else:
                self.failed.emit("No speech was recognized.")
        except VoiceInputError as error:
            self.failed.emit(str(error))


class SpeechWorker(QThread):
    failed = Signal(str)

    def __init__(self, text: str, parent: QObject | None = None):
        super().__init__(parent)
        self.text = text

    def run(self):
        try:
            speak_text(self.text)
        except VoiceOutputError as error:
            self.failed.emit(str(error))


class SentinelBackend(QObject):
    metricsChanged = Signal()
    messagesChanged = Signal()
    busyChanged = Signal()
    taskQueueChanged = Signal()
    statusChanged = Signal()
    projectChanged = Signal()
    filesChanged = Signal()
    currentPageChanged = Signal()
    confirmationRequested = Signal(str, str, str)
    voiceAvailableChanged = Signal()
    fileEditDraftChanged = Signal()
    windowsSettingsChanged = Signal()
    trayAvailableChanged = Signal()
    trayNotificationRequested = Signal(str, str)
    showWindowRequested = Signal(str)
    hideToTrayRequested = Signal()
    quitRequested = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._cpu = 0.0
        self._memory = psutil.virtual_memory()
        self._cpu_history = [0.0] * 32
        self._memory_history = [float(self._memory.percent)] * 32
        self._processes: list[dict] = []
        self._drives: list[dict] = []
        self._network_name = "Checking adapters"
        self._network_status = "—"
        self._download_mbps = 0.0
        self._upload_mbps = 0.0
        self._last_network = None
        self._last_network_name = ""
        self._last_network_time = time.monotonic()
        self._battery = "Not reported"
        self._battery_percent: float | None = None
        self._battery_plugged = False
        self._system_status = "Collecting system readings"
        self._health_alerts: list[str] = []
        self._temperature_status = "Hardware temperature sensors unavailable"
        self._temperature_alerts: list[str] = []
        self._active_window = {"title": "", "process": ""}
        self._task_queue: deque[dict] = deque()
        self._active_request_id = ""
        self._processor_name = self._read_processor_name()
        self._status_text = "Ready · local assistant"
        self._busy = False
        self._last_request_failed = False
        self._messages = [{
            "role": "assistant",
            "content": "Sentinel is ready. Ask a question or give me a task.",
        }]
        self._project_root = getattr(stream_ai, "_project_root", "")
        self._file_entries: list[dict] = []
        self._file_entries_cache: list[dict] = []
        self._file_cache_root = ""
        self._selected_file_path = ""
        self._selected_file_content = ""
        self._selected_file_ready = False
        self._selected_file_loading = False
        self._selected_file_error = ""
        self._selected_file_editable = False
        self._file_editing = False
        self._file_edit_loading = False
        self._file_edit_error = ""
        self._file_saving = False
        self._file_edit_original = ""
        self._file_edit_draft = ""
        self._file_search_text = ""
        self._content_search_enabled = False
        self._files_loading = False
        self._file_list_error = ""
        self._file_search_loading = False
        self._file_search_error = ""
        self._file_search_incomplete = False
        self._file_search_scanned = 0
        self._file_worker: FileListWorker | None = None
        self._file_search_worker: FileSearchWorker | None = None
        self._file_read_worker: FileReadWorker | None = None
        self._file_edit_read_worker: FileEditReadWorker | None = None
        self._file_save_worker: FileSaveWorker | None = None
        self._file_refresh_generation = 0
        self._file_search_generation = 0
        self._file_read_generation = 0
        self._file_refresh_pending = False
        self._file_search_pending = False
        self._pending_file_read = None
        self._current_page = "Dashboard"
        self._settings = QSettings("Sentinel", "Sentinel")
        self._tray_available = False
        self._windows_supported = os.name == "nt"
        self._minimize_to_tray = bool(
            self._settings.value("minimizeToTray", False, type=bool)
        )
        self._windows_notifications = bool(
            self._settings.value("windowsNotifications", True, type=bool)
        )
        self._start_with_windows = self._read_startup_registration()
        self._settings.setValue("startWithWindows", self._start_with_windows)
        self._worker: ChatWorker | None = None
        self._voice_worker: VoiceWorker | None = None
        self._speech_worker: SpeechWorker | None = None
        self._speak_responses = False
        self._approval_lock = threading.Lock()
        self._pending_approvals: dict[str, dict] = {}
        self._closing = False

        permissions.confirmation_handler = self._request_confirmation

        self._metrics_timer = QTimer(self)
        self._metrics_timer.setInterval(1800)
        self._metrics_timer.timeout.connect(self._refresh_metrics)
        self._refresh_metrics()
        self._metrics_timer.start()

        self._slow_metrics_timer = QTimer(self)
        self._slow_metrics_timer.setInterval(12_000)
        self._slow_metrics_timer.timeout.connect(self._refresh_slow_metrics)
        self._slow_metrics_timer.start()
        QTimer.singleShot(1500, self._refresh_slow_metrics)

        self._file_search_timer = QTimer(self)
        self._file_search_timer.setSingleShot(True)
        self._file_search_timer.setInterval(250)
        self._file_search_timer.timeout.connect(self._apply_file_filter)

    @Property(float, notify=metricsChanged)
    def cpuUsage(self):
        return self._cpu

    @Property(float, notify=metricsChanged)
    def memoryUsage(self):
        return float(self._memory.percent)

    @Property(str, notify=metricsChanged)
    def memoryUsedText(self):
        return f"{self._memory.used / (1024 ** 3):.1f} GB"

    @Property(str, notify=metricsChanged)
    def memoryTotalText(self):
        return f"{self._memory.total / (1024 ** 3):.1f} GB"

    @Property(str, notify=metricsChanged)
    def memoryFreeText(self):
        return f"{self._memory.available / (1024 ** 3):.1f} GB free"

    @Property(str, notify=metricsChanged)
    def systemStatus(self):
        return self._system_status

    @Property("QVariantList", notify=metricsChanged)
    def healthAlerts(self):
        return list(self._health_alerts)

    @Property(str, notify=metricsChanged)
    def healthSummary(self):
        if not self._health_alerts:
            return "No monitored condition needs attention."
        return "  ·  ".join(self._health_alerts[:3])

    @Property(str, notify=metricsChanged)
    def temperatureStatus(self):
        return self._temperature_status

    @Property(str, notify=metricsChanged)
    def activeWindowText(self):
        process = self._active_window.get("process", "") or "Unknown app"
        title = self._active_window.get("title", "") or "Untitled window"
        return f"{process} · {title}"

    @Property(str, notify=metricsChanged)
    def hostName(self):
        return platform.node() or "This PC"

    @Property(str, notify=metricsChanged)
    def operatingSystem(self):
        return f"{platform.system()} {platform.release()}"

    @Property(str, notify=metricsChanged)
    def processorName(self):
        return self._processor_name

    @Property(str, notify=metricsChanged)
    def processorCores(self):
        return f"{psutil.cpu_count(logical=False) or '—'} cores · {psutil.cpu_count(logical=True) or '—'} threads"

    @Property(str, notify=metricsChanged)
    def networkName(self):
        return self._network_name

    @Property(str, notify=metricsChanged)
    def networkStatus(self):
        return self._network_status

    @Property(float, notify=metricsChanged)
    def downloadMbps(self):
        return self._download_mbps

    @Property(float, notify=metricsChanged)
    def uploadMbps(self):
        return self._upload_mbps

    @Property(str, notify=metricsChanged)
    def batteryStatus(self):
        return self._battery

    @Property("QVariantList", notify=metricsChanged)
    def cpuHistory(self):
        return list(self._cpu_history)

    @Property("QVariantList", notify=metricsChanged)
    def memoryHistory(self):
        return list(self._memory_history)

    @Property("QVariantList", notify=metricsChanged)
    def processes(self):
        return list(self._processes)

    @Property("QVariantList", notify=metricsChanged)
    def drives(self):
        return list(self._drives)

    @Property("QVariantList", notify=messagesChanged)
    def messages(self):
        return [dict(message) for message in self._messages]

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    @Property(int, notify=taskQueueChanged)
    def queueCount(self):
        return len(self._task_queue)

    @Property(str, notify=statusChanged)
    def statusText(self):
        return self._status_text

    @Property(str, notify=projectChanged)
    def selectedProject(self):
        return self._project_root or "No project selected"

    @Property("QVariantList", notify=filesChanged)
    def fileEntries(self):
        return [dict(entry) for entry in self._file_entries]

    @Property(str, notify=filesChanged)
    def selectedFilePath(self):
        return self._selected_file_path

    @Property(str, notify=filesChanged)
    def selectedFileContent(self):
        return self._selected_file_content

    @Property(bool, notify=filesChanged)
    def selectedFileReady(self):
        return self._selected_file_ready

    @Property(bool, notify=filesChanged)
    def selectedFileLoading(self):
        return self._selected_file_loading

    @Property(str, notify=filesChanged)
    def selectedFileError(self):
        return self._selected_file_error

    @Property(bool, notify=filesChanged)
    def selectedFileEditable(self):
        return self._selected_file_editable

    @Property(bool, notify=filesChanged)
    def fileEditing(self):
        return self._file_editing

    @Property(bool, notify=filesChanged)
    def fileEditLoading(self):
        return self._file_edit_loading

    @Property(str, notify=filesChanged)
    def fileEditError(self):
        return self._file_edit_error

    @Property(bool, notify=filesChanged)
    def fileSaving(self):
        return self._file_saving

    @Property(str, notify=fileEditDraftChanged)
    def fileEditDraft(self):
        return self._file_edit_draft

    @Property(bool, notify=filesChanged)
    def filesLoading(self):
        return self._files_loading or self._file_search_loading

    @Property(bool, notify=filesChanged)
    def fileWorkBusy(self):
        workers = (
            self._file_worker,
            self._file_search_worker,
            self._file_read_worker,
            self._file_edit_read_worker,
            self._file_save_worker,
        )
        return (
            self._files_loading
            or self._file_search_loading
            or self._selected_file_loading
            or self._file_editing
            or self._file_edit_loading
            or self._file_saving
            or any(worker and worker.isRunning() for worker in workers)
        )

    @Property(bool, notify=filesChanged)
    def fileSearchActive(self):
        return bool(self._file_search_text)

    @Property(bool, notify=filesChanged)
    def contentSearchEnabled(self):
        return self._content_search_enabled

    @Property(bool, notify=filesChanged)
    def fileSearchIncomplete(self):
        return self._file_search_incomplete

    @Property(str, notify=filesChanged)
    def fileListError(self):
        return self._file_list_error

    @Property(str, notify=filesChanged)
    def fileSearchError(self):
        return self._file_search_error

    @Property(str, notify=filesChanged)
    def fileCountText(self):
        if not self._project_root:
            return "Select a workspace to browse supported files"
        if self._file_list_error:
            return f"Workspace scan failed: {self._file_list_error[:100]}"
        if self._file_search_error:
            return f"Search failed: {self._file_search_error[:100]}"
        if self._file_search_loading:
            return "Searching text contents…"
        if self._files_loading:
            return "Refreshing workspace file list…" if self._file_cache_root else "Scanning workspace files…"
        if self._content_search_enabled and self._file_search_text:
            result = (
                f"{len(self._file_entries)} match(es) · "
                f"{self._file_search_scanned} text files checked"
            )
            return result + (" · limits reached" if self._file_search_incomplete else "")
        if self._file_search_text:
            return f"{len(self._file_entries)} matching file(s)"
        if not self._file_entries and self._file_cache_root == self._project_root:
            return "No supported readable files found"
        return f"{len(self._file_entries)} readable file(s) listed"

    @Property(str, notify=currentPageChanged)
    def currentPage(self):
        return self._current_page

    @Property(bool, notify=windowsSettingsChanged)
    def minimizeToTray(self):
        return self._minimize_to_tray

    @Property(bool, notify=windowsSettingsChanged)
    def startWithWindows(self):
        return self._start_with_windows

    @Property(bool, notify=windowsSettingsChanged)
    def windowsNotifications(self):
        return self._windows_notifications

    @Property(bool, notify=trayAvailableChanged)
    def trayAvailable(self):
        return self._tray_available

    @Property(bool, constant=True)
    def windowsSupported(self):
        return self._windows_supported

    @Property(bool, notify=voiceAvailableChanged)
    def voiceAvailable(self):
        try:
            return (
                importlib.util.find_spec("sounddevice") is not None
                and importlib.util.find_spec("vosk") is not None
            )
        except (ImportError, ValueError):
            return False

    def _refresh_metrics(self):
        try:
            self._cpu = float(psutil.cpu_percent(interval=None))
            self._memory = psutil.virtual_memory()
            self._cpu_history = (self._cpu_history + [self._cpu])[-48:]
            self._memory_history = (
                self._memory_history + [float(self._memory.percent)]
            )[-48:]

            load_is_high = self._cpu >= 90 or self._memory.percent >= 90
            self._system_status = (
                "High resource use" if load_is_high else "Resources in normal range"
            )

            self._refresh_network()
            self._refresh_awareness()
            self._update_health_alerts()
        except Exception as error:
            self._status_text = f"System monitor warning · {error}"
            self.statusChanged.emit()
        self.metricsChanged.emit()

    def _refresh_slow_metrics(self):
        if self._closing:
            return
        try:
            self._refresh_drives()
            self._refresh_processes()
            self._refresh_battery()
            self._refresh_temperatures()
            self._update_health_alerts()
        except Exception as error:
            self._status_text = f"System monitor warning: {error}"
            self.statusChanged.emit()
        self.metricsChanged.emit()

    def _refresh_awareness(self):
        try:
            active = desktop.active_window()
        except Exception:
            return

        title = str(active.get("title", "") or "").strip()
        process = str(active.get("process", "") or "").strip()
        if not title:
            return
        is_sentinel_window = (
            process.casefold() in {"python.exe", "pythonw.exe"}
            and "sentinel" in title.casefold()
        )
        if not is_sentinel_window:
            self._active_window = {"title": title[:500], "process": process[:160]}

    def _refresh_temperatures(self):
        try:
            sensors = psutil.sensors_temperatures(fahrenheit=False)
        except Exception:
            sensors = {}

        readings = []
        alerts = []
        for sensor_name, entries in (sensors or {}).items():
            for entry in entries:
                current = getattr(entry, "current", None)
                try:
                    current = float(current)
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(current):
                    continue
                label = str(getattr(entry, "label", "") or sensor_name)
                readings.append(f"{label}: {current:.0f}°C")
                high = getattr(entry, "high", None)
                critical = getattr(entry, "critical", None)
                limits = [value for value in (high, critical) if value is not None]
                try:
                    limit = min(float(value) for value in limits)
                except (TypeError, ValueError):
                    limit = None
                if limit is not None and current >= limit:
                    alerts.append(f"High temperature at {label} ({current:.0f}°C)")

        self._temperature_alerts = alerts
        self._temperature_status = (
            " · ".join(readings[:3])
            if readings
            else "No hardware temperature sensor exposed by this system"
        )

    def _update_health_alerts(self):
        previous_alerts = {
            self._health_alert_key(alert) for alert in self._health_alerts
        }
        alerts = []
        if self._cpu >= 90:
            alerts.append(f"CPU use is high ({self._cpu:.0f}%)")
        if self._memory.percent >= 90:
            alerts.append(f"Memory use is high ({self._memory.percent:.0f}%)")
        for drive in self._drives:
            if drive.get("percent", 0) >= 92:
                alerts.append(
                    f"Storage is nearly full ({drive.get('mount', 'drive')} "
                    f"{drive.get('percent', 0):.0f}%)"
                )
        if (
            self._battery_percent is not None
            and self._battery_percent <= 20
            and not self._battery_plugged
        ):
            alerts.append(f"Battery is low ({self._battery_percent:.0f}%)")
        if self._network_status == "Offline":
            alerts.append("Network is offline")
        alerts.extend(self._temperature_alerts)
        self._health_alerts = alerts
        new_alerts = [
            alert for alert in alerts
            if self._health_alert_key(alert) not in previous_alerts
        ]
        if new_alerts:
            self._notify_windows(
                "System condition needs attention",
                "; ".join(new_alerts[:2]),
            )
        self._system_status = (
            "High resource use"
            if self._cpu >= 90 or self._memory.percent >= 90
            else "Needs attention" if alerts else "All systems normal"
        )

    @staticmethod
    def _health_alert_key(alert: str) -> str:
        if alert.startswith("CPU use is high"):
            return "cpu"
        if alert.startswith("Memory use is high"):
            return "memory"
        if alert.startswith("Storage is nearly full"):
            drive = alert.partition("(")[2].split(" ", 1)[0]
            return f"storage:{drive}"
        if alert.startswith("Battery is low"):
            return "battery"
        if alert == "Network is offline":
            return "network"
        if alert.startswith("High temperature at "):
            sensor = alert[len("High temperature at "):].partition(" (")[0]
            return f"temperature:{sensor}"
        return alert

    def _refresh_drives(self):
        drives = []
        seen = set()
        try:
            partitions = psutil.disk_partitions(all=False)
        except Exception:
            partitions = []

        for partition in partitions:
            mount = partition.mountpoint
            if mount in seen or "cdrom" in partition.opts.casefold():
                continue
            seen.add(mount)
            try:
                usage = psutil.disk_usage(mount)
            except (PermissionError, OSError):
                continue
            label = partition.device.rstrip("\\") or mount
            drives.append({
                "name": label,
                "mount": mount,
                "used": usage.used / (1024 ** 3),
                "total": usage.total / (1024 ** 3),
                "free": usage.free / (1024 ** 3),
                "percent": usage.percent,
            })
            if len(drives) >= 3:
                break
        self._drives = drives

    def _refresh_network(self):
        try:
            stats = psutil.net_if_stats()
            candidates = [
                name for name, info in stats.items()
                if info.isup and name.casefold() not in {"lo", "loopback"}
            ]
            self._network_name = candidates[0] if candidates else "No active adapter"
            self._network_status = "Connected" if candidates else "Offline"
            counters_by_interface = psutil.net_io_counters(pernic=True)
            counters = counters_by_interface.get(self._network_name)
            now = time.monotonic()
            if (
                counters is not None
                and self._last_network is not None
                and self._last_network_name == self._network_name
            ):
                elapsed = max(now - self._last_network_time, 0.1)
                received = max(counters.bytes_recv - self._last_network.bytes_recv, 0)
                sent = max(counters.bytes_sent - self._last_network.bytes_sent, 0)
                self._download_mbps = received * 8 / elapsed / 1_000_000
                self._upload_mbps = sent * 8 / elapsed / 1_000_000
            else:
                self._download_mbps = 0.0
                self._upload_mbps = 0.0
            self._last_network = counters
            self._last_network_name = self._network_name
            self._last_network_time = now
        except Exception:
            self._network_name = "Adapter readings unavailable"
            self._network_status = "Unknown"

    def _refresh_processes(self):
        processes = []
        logical_cpus = max(psutil.cpu_count(logical=True) or 1, 1)
        for process in psutil.process_iter(["name", "memory_percent"]):
            try:
                info = process.info
                processes.append({
                    "name": info.get("name") or "Unknown process",
                    "cpu": float(process.cpu_percent(interval=None)) / logical_cpus,
                    "memory": float(info.get("memory_percent") or 0.0),
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        self._processes = sorted(
            processes,
            key=lambda item: item["cpu"],
            reverse=True,
        )[:4]

    @staticmethod
    def _read_processor_name():
        if os.name == "nt":
            try:
                import winreg

                registry_path = (
                    r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
                )
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, registry_path) as key:
                    name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if isinstance(name, str) and name.strip():
                    return name.strip()
            except (OSError, ImportError):
                pass
        name = (platform.processor() or "").strip()
        if name and "family" not in name.casefold():
            return name
        return platform.machine() or "Processor details unavailable"

    def _refresh_battery(self):
        try:
            battery = psutil.sensors_battery()
        except Exception:
            battery = None
        if battery is None:
            self._battery = "Not reported by this device"
            self._battery_percent = None
            self._battery_plugged = False
        else:
            power_state = "Charging" if battery.power_plugged else "On battery"
            self._battery_percent = float(battery.percent)
            self._battery_plugged = bool(battery.power_plugged)
            self._battery = f"{battery.percent:.0f}% · {power_state}"

    @Slot(str)
    def navigate(self, page: str):
        if page != self._current_page:
            self._current_page = page
            self.currentPageChanged.emit()
        if (
            page == "Files & Search"
            and self._project_root
            and self._file_cache_root != self._project_root
            and not (self._file_worker and self._file_worker.isRunning())
        ):
            self.refreshFiles()

    @Slot(bool)
    def setMinimizeToTray(self, enabled: bool):
        enabled = bool(enabled)
        if enabled and (not self._windows_supported or not self._tray_available):
            self._set_status("A Windows notification-area icon is required for this option")
            self.windowsSettingsChanged.emit()
            return
        self._minimize_to_tray = enabled
        self._settings.setValue("minimizeToTray", enabled)
        self.windowsSettingsChanged.emit()

    @Slot(bool)
    def setWindowsNotifications(self, enabled: bool):
        self._windows_notifications = bool(enabled)
        self._settings.setValue("windowsNotifications", self._windows_notifications)
        self.windowsSettingsChanged.emit()

    @Slot(bool)
    def setStartWithWindows(self, enabled: bool):
        enabled = bool(enabled)
        if not self._windows_supported:
            self._set_status("Starting with Windows is only available on Windows")
            self.windowsSettingsChanged.emit()
            return
        previous = self._start_with_windows
        try:
            self._write_startup_registration(enabled)
        except OSError as error:
            self._start_with_windows = previous
            self._set_status(f"Could not update Windows startup setting · {error}")
            self.windowsSettingsChanged.emit()
            return
        self._start_with_windows = enabled
        self._settings.setValue("startWithWindows", enabled)
        self.windowsSettingsChanged.emit()
        self._set_status(
            "Sentinel will start when you sign in"
            if enabled else "Sentinel was removed from Windows startup"
        )

    @Slot(bool)
    def setTrayAvailable(self, available: bool):
        available = bool(available)
        if self._tray_available != available:
            self._tray_available = available
            self.trayAvailableChanged.emit()

    @Slot()
    def hideToTray(self):
        if self._tray_available:
            self.hideToTrayRequested.emit()

    @Slot()
    def quitFromTray(self):
        if self._file_editing and not self._file_saving:
            self._set_status("Save or cancel the open file edit before quitting Sentinel")
            self.showWindowRequested.emit(self._current_page)
            return
        workers = (
            self._worker,
            self._voice_worker,
            self._speech_worker,
            self._file_worker,
            self._file_search_worker,
            self._file_read_worker,
            self._file_edit_read_worker,
            self._file_save_worker,
        )
        if self._busy or any(worker and worker.isRunning() for worker in workers):
            self._set_status("Wait for active work to finish before quitting Sentinel")
            self.showWindowRequested.emit(self._current_page)
            return
        self.quitRequested.emit()

    def _notify_windows(self, title: str, body: str):
        if self._windows_notifications:
            self.trayNotificationRequested.emit(title, body)

    def _read_startup_registration(self) -> bool:
        if not self._windows_supported:
            return False
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_READ,
            ) as run_key:
                winreg.QueryValueEx(run_key, "Sentinel")
            return True
        except FileNotFoundError:
            return False
        except OSError:
            return bool(self._settings.value("startWithWindows", False, type=bool))

    @staticmethod
    def _write_startup_registration(enabled: bool):
        import winreg

        run_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            run_path,
            0,
            winreg.KEY_SET_VALUE,
        ) as run_key:
            if enabled:
                python_path = Path(sys.executable)
                if python_path.name.casefold() == "python.exe":
                    pythonw_path = python_path.with_name("pythonw.exe")
                    if pythonw_path.exists():
                        python_path = pythonw_path
                script_path = Path(__file__).resolve().parent.parent / "desktop.py"
                command = subprocess.list2cmdline([str(python_path), str(script_path)])
                winreg.SetValueEx(run_key, "Sentinel", 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(run_key, "Sentinel")
                except FileNotFoundError:
                    pass

    @Slot()
    def selectProject(self):
        if self._busy or self._file_editing or self._file_edit_loading or self._file_saving:
            self._set_status("Let queued tasks finish before changing the workspace")
            return
        path = QFileDialog.getExistingDirectory(
            None,
            "Select a Sentinel project",
            self._project_root or str(Path.home()),
        )
        if not path:
            return
        try:
            workspace = ProjectWorkspace(path)
        except ProjectWorkspaceError as error:
            self._set_status(f"Could not select project · {error}")
            return
        self._project_root = str(workspace.root)
        stream_ai._project_root = self._project_root
        self.projectChanged.emit()
        self._reset_selected_file()
        self._file_entries = []
        self._file_entries_cache = []
        self._file_cache_root = ""
        self._file_list_error = ""
        self.filesChanged.emit()
        self.refreshFiles()
        self._set_status("Project selected · edits still require approval")

    @Slot()
    def clearProject(self):
        if self._busy or self._file_editing or self._file_edit_loading or self._file_saving:
            self._set_status("Let queued tasks finish before clearing the workspace")
            return
        self._project_root = ""
        if hasattr(stream_ai, "_project_root"):
            delattr(stream_ai, "_project_root")
        self.projectChanged.emit()
        self._reset_selected_file()
        self._file_entries = []
        self._file_entries_cache = []
        self._file_cache_root = ""
        self._file_list_error = ""
        self.refreshFiles()
        self._set_status("Project selection cleared")

    def _reset_selected_file(self):
        self._file_read_generation += 1
        self._pending_file_read = None
        self._selected_file_path = ""
        self._selected_file_content = ""
        self._selected_file_ready = False
        self._selected_file_loading = False
        self._selected_file_error = ""
        self._selected_file_editable = False
        self._file_editing = False
        self._file_edit_loading = False
        self._file_edit_error = ""
        self._file_saving = False
        self._file_edit_original = ""
        self._file_edit_draft = ""
        self.fileEditDraftChanged.emit()

    @Slot()
    def clearSelectedFile(self):
        if self._file_editing or self._file_edit_loading or self._file_saving:
            self._set_status("Save or cancel the current file edit before clearing it")
            return
        self._reset_selected_file()
        self.filesChanged.emit()

    @Slot()
    def beginFileEdit(self):
        if not self._selected_file_ready or not self._selected_file_editable:
            self._set_status("This file is not available for direct text editing")
            return
        if self._busy:
            self._set_status("Wait for the active assistant request before editing a file")
            return
        if self._file_edit_loading or self._file_editing or self._file_saving:
            return

        worker = FileEditReadWorker(
            self._project_root,
            self._selected_file_path,
            self._file_read_generation,
            self,
        )
        worker.loaded.connect(self._apply_file_edit_content)
        worker.failed.connect(self._file_edit_load_failed)
        worker.finished.connect(self._finish_file_edit_load)
        worker.finished.connect(worker.deleteLater)
        self._file_edit_read_worker = worker
        self._file_edit_loading = True
        self._file_edit_error = ""
        self.filesChanged.emit()
        worker.start()

    def _preview_text(self, content: str):
        if len(content) > MAX_DIRECT_READ_CHARS:
            return (
                content[:MAX_DIRECT_READ_CHARS]
                + "\n[Content truncated at 20,000 characters.]"
            )
        return content

    def _apply_file_edit_content(
        self,
        generation: int,
        relative_path: str,
        content: str,
    ):
        if (
            generation != self._file_read_generation
            or relative_path != self._selected_file_path
        ):
            return
        self._file_edit_original = content
        self._file_edit_draft = content.replace("\r\n", "\n").replace("\r", "\n")
        self._selected_file_content = self._preview_text(content)
        self._file_edit_loading = False
        self._file_edit_error = ""
        self._file_editing = True
        self.fileEditDraftChanged.emit()
        self.filesChanged.emit()

    def _file_edit_load_failed(
        self,
        generation: int,
        relative_path: str,
        message: str,
    ):
        if (
            generation != self._file_read_generation
            or relative_path != self._selected_file_path
        ):
            return
        self._file_edit_loading = False
        self._file_edit_error = message
        self._selected_file_editable = False
        self._file_edit_error = ""
        self.filesChanged.emit()
        self._set_status(f"File is not available for editing: {message}")

    def _finish_file_edit_load(self):
        worker = self.sender()
        if self._file_edit_read_worker is worker:
            self._file_edit_read_worker = None
        self.filesChanged.emit()

    @Slot(str)
    def updateFileEditDraft(self, content: str):
        if (
            self._file_editing
            and not self._file_saving
            and self._file_edit_draft != content
        ):
            self._file_edit_draft = content
            self.fileEditDraftChanged.emit()

    @Slot()
    def cancelFileEdit(self):
        if self._file_saving:
            return
        self._file_editing = False
        self._file_edit_original = ""
        self._file_edit_draft = ""
        self.fileEditDraftChanged.emit()
        self.filesChanged.emit()

    @Slot(str)
    def saveSelectedFile(self, new_content: str):
        if not self._file_editing or not self._selected_file_editable:
            self._set_status("Open an editable text file before saving")
            return
        if self._file_saving:
            return
        if (
            new_content.replace("\r\n", "\n").replace("\r", "\n")
            == self._file_edit_original.replace("\r\n", "\n").replace("\r", "\n")
        ):
            self.cancelFileEdit()
            self._set_status("No file changes to save")
            return

        worker = FileSaveWorker(
            self._project_root,
            self._selected_file_path,
            self._file_edit_original,
            new_content,
            self._file_read_generation,
            self,
        )
        worker.saved.connect(self._file_edit_saved)
        worker.cancelled.connect(self._file_edit_cancelled)
        worker.failed.connect(self._file_edit_failed)
        worker.finished.connect(self._finish_file_save)
        worker.finished.connect(worker.deleteLater)
        self._file_save_worker = worker
        self._file_saving = True
        self.filesChanged.emit()
        worker.start()

    def _file_edit_saved(self, generation: int, relative_path: str, content: str):
        if (
            generation != self._file_read_generation
            or relative_path != self._selected_file_path
        ):
            return
        self._selected_file_content = self._preview_text(content)
        self._file_edit_original = ""
        self._file_edit_draft = ""
        self.fileEditDraftChanged.emit()
        self._file_editing = False
        self._file_saving = False
        self.filesChanged.emit()
        self.refreshFiles()
        self._set_status(f"Saved file: {relative_path}")

    def _file_edit_cancelled(self, generation: int):
        if generation != self._file_read_generation:
            return
        self._file_saving = False
        self.filesChanged.emit()
        self._set_status("File save cancelled; no changes were written")

    def _file_edit_failed(self, generation: int, message: str):
        if generation != self._file_read_generation:
            return
        self._file_saving = False
        self.filesChanged.emit()
        self._set_status(f"Could not save file: {message}")

    def _finish_file_save(self):
        worker = self.sender()
        if self._file_save_worker is worker:
            self._file_save_worker = None
        if self._file_saving:
            self._file_saving = False
        self.filesChanged.emit()

    @Slot(str)
    def searchFiles(self, search_text: str):
        self._file_search_text = (search_text or "").strip()
        self._file_search_generation += 1
        if self._file_search_worker is not None and self._file_search_worker.isRunning():
            self._file_search_worker.requestInterruption()
        self._file_search_timer.start()

    @Slot(bool)
    def setContentSearchEnabled(self, enabled: bool):
        enabled = bool(enabled)
        if self._content_search_enabled == enabled:
            return
        self._content_search_enabled = enabled
        self._file_search_generation += 1
        self._file_search_pending = False
        if self._file_search_worker is not None and self._file_search_worker.isRunning():
            self._file_search_worker.requestInterruption()
        self._file_search_timer.start()

    @Slot()
    def refreshFiles(self):
        self._file_refresh_generation += 1
        self._file_refresh_pending = True
        self._file_search_generation += 1
        self._file_search_pending = False
        self._file_search_error = ""
        self._file_search_incomplete = False
        self._file_search_scanned = 0
        self._file_search_timer.stop()
        if self._file_search_worker is not None and self._file_search_worker.isRunning():
            self._file_search_worker.requestInterruption()
        self._start_file_refresh()

    def _start_file_refresh(self):
        if not self._project_root:
            self._file_entries = []
            self._file_entries_cache = []
            self._file_cache_root = ""
            self._files_loading = False
            self._file_list_error = ""
            self._file_search_loading = False
            self._file_search_error = ""
            self._file_search_incomplete = False
            self._file_search_scanned = 0
            self._file_refresh_pending = False
            self.filesChanged.emit()
            return
        self._files_loading = True
        self._file_list_error = ""
        self.filesChanged.emit()
        if self._file_worker is not None and self._file_worker.isRunning():
            self._file_refresh_pending = True
            return

        self._file_refresh_pending = False
        worker = FileListWorker(
            self._project_root,
            self._file_refresh_generation,
            self,
        )
        worker.loaded.connect(self._apply_file_entries)
        worker.failed.connect(self._file_list_failed)
        worker.finished.connect(self._finish_file_refresh)
        worker.finished.connect(worker.deleteLater)
        self._file_worker = worker
        worker.start()

    def _finish_file_refresh(self):
        worker = self.sender()
        if self._file_worker is worker:
            self._file_worker = None
        if self._file_refresh_pending:
            self._start_file_refresh()
        elif not self._file_cache_root or self._file_cache_root != self._project_root:
            self._files_loading = False
            self.filesChanged.emit()

    def _apply_file_entries(self, generation: int, entries):
        if generation == self._file_refresh_generation:
            self._file_entries_cache = list(entries)
            self._file_cache_root = self._project_root
            self._files_loading = False
            self._file_list_error = ""
            self._apply_file_filter()

    def _apply_file_filter(self):
        if not self._project_root or self._file_cache_root != self._project_root:
            self._file_entries = []
            self._file_search_loading = False
            self._file_search_error = ""
            self._file_search_incomplete = False
            self._file_search_scanned = 0
            self.filesChanged.emit()
            return

        query = self._file_search_text.casefold()
        if self._content_search_enabled and query:
            self._file_entries = []
            self._file_search_error = ""
            self._file_search_incomplete = False
            self._file_search_scanned = 0
            self._file_search_loading = True
            self._start_file_content_search()
            self.filesChanged.emit()
            return

        self._file_search_loading = False
        self._file_search_error = ""
        self._file_search_scanned = 0
        self._file_search_incomplete = False
        self._file_entries = [
            dict(entry, matchType="Name")
            for entry in self._file_entries_cache
            if not query or query in entry["path"].casefold()
        ]
        self.filesChanged.emit()

    def _start_file_content_search(self):
        if not self._project_root or not self._file_search_text:
            self._file_search_loading = False
            self._file_entries = []
            self.filesChanged.emit()
            return
        if self._file_search_worker is not None and self._file_search_worker.isRunning():
            self._file_search_pending = True
            return

        self._file_search_pending = False
        worker = FileSearchWorker(
            self._project_root,
            self._file_search_text,
            self._file_search_generation,
            self,
        )
        worker.set_entries(self._file_entries_cache)
        worker.loaded.connect(self._apply_file_search_results)
        worker.failed.connect(self._file_search_failed)
        worker.finished.connect(self._finish_file_content_search)
        worker.finished.connect(worker.deleteLater)
        self._file_search_worker = worker
        worker.start()

    def _finish_file_content_search(self):
        worker = self.sender()
        if self._file_search_worker is worker:
            self._file_search_worker = None
        if self._file_search_pending:
            self._file_search_pending = False
            if not self._file_search_timer.isActive():
                self._start_file_content_search()

    def _apply_file_search_results(
        self,
        generation: int,
        entries,
        scanned_files: int,
        incomplete: bool,
    ):
        if generation != self._file_search_generation:
            return
        self._file_entries = list(entries)
        self._file_search_scanned = scanned_files
        self._file_search_incomplete = incomplete
        self._file_search_loading = False
        self._file_search_error = ""
        self.filesChanged.emit()

    def _file_search_failed(self, generation: int, message: str):
        if generation != self._file_search_generation:
            return
        self._file_entries = []
        self._file_search_loading = False
        self._file_search_error = message
        self.filesChanged.emit()
        self._set_status(f"Could not search workspace files: {message}")

    def _file_list_failed(self, generation: int, message: str):
        if generation == self._file_refresh_generation:
            self._files_loading = False
            self._file_list_error = message
            self.filesChanged.emit()
            self._set_status(f"Could not list workspace files: {message}")

    @Slot(str)
    def openFile(self, relative_path: str):
        if not self._project_root:
            self._set_status("Select a workspace before reading files")
            return
        if self._file_editing or self._file_edit_loading or self._file_saving:
            self._set_status("Save or cancel the current file edit before opening another file")
            return
        self._file_read_generation += 1
        self._selected_file_path = relative_path
        self._selected_file_content = "Loading file..."
        self._selected_file_ready = False
        self._selected_file_loading = True
        self._selected_file_error = ""
        self._selected_file_editable = False
        self._file_edit_error = ""
        self.filesChanged.emit()

        request = (self._project_root, relative_path, self._file_read_generation)
        if self._file_read_worker is not None and self._file_read_worker.isRunning():
            self._pending_file_read = request
            return
        self._start_file_read(*request)

    def _start_file_read(self, root: str, relative_path: str, generation: int):
        worker = FileReadWorker(root, relative_path, generation, self)
        worker.loaded.connect(self._apply_file_content)
        worker.failed.connect(self._file_read_failed)
        worker.finished.connect(self._finish_file_read)
        worker.finished.connect(worker.deleteLater)
        self._file_read_worker = worker
        worker.start()

    def _finish_file_read(self):
        worker = self.sender()
        if self._file_read_worker is worker:
            self._file_read_worker = None
        pending = self._pending_file_read
        self._pending_file_read = None
        if pending and pending[2] == self._file_read_generation:
            self._start_file_read(*pending)
        elif not self._selected_file_loading:
            self.filesChanged.emit()

    def _apply_file_content(self, generation: int, relative_path: str, content: str):
        if generation != self._file_read_generation:
            return
        self._selected_file_path = relative_path
        self._selected_file_content = content
        self._selected_file_ready = True
        self._selected_file_loading = False
        self._selected_file_error = ""
        self._file_edit_error = ""
        try:
            workspace = ProjectWorkspace(self._project_root)
            self._selected_file_editable = workspace.is_editable_file(relative_path)
        except ProjectWorkspaceError:
            self._selected_file_editable = False
        self.filesChanged.emit()
        self._set_status(f"File opened: {relative_path}")

    def _file_read_failed(self, generation: int, relative_path: str, message: str):
        if generation != self._file_read_generation:
            return
        self._selected_file_content = f"Could not read {relative_path}: {message}"
        self._selected_file_ready = False
        self._selected_file_loading = False
        self._selected_file_error = message
        self._selected_file_editable = False
        self.filesChanged.emit()
        self._set_status("File could not be read")

    @Slot(str)
    def askAboutSelectedFile(self, question: str):
        if not self._selected_file_ready:
            self._set_status("Choose a readable file first")
            return
        prompt = (question or "").strip() or (
            "Summarize this file, explain its main points, and note anything "
            "that needs attention."
        )
        context = {
            "path": self._selected_file_path,
            "content": self._selected_file_content,
        }
        self.navigate("Chat AI")
        self._send_message(prompt, file_context=context)

    @Slot(str)
    def askAboutWorkspace(self, question: str):
        if not self._project_root:
            self._set_status("Select a workspace before asking about its folder")
            return
        prompt = (question or "").strip() or (
            "Summarize this entire workspace: explain its purpose, folder structure, "
            "main components, and how the important files relate. Mention any "
            "files or sections you could not inspect."
        )
        context = {"kind": "workspace", "root": self._project_root}
        self.navigate("Chat AI")
        self._send_message(prompt, file_context=context)

    @Slot(str)
    def sendMessage(self, text: str):
        self._send_message(text)

    def _send_message(self, text: str, file_context: dict | None = None):
        prompt = (text or "").strip()
        if not prompt:
            return

        command = prompt.casefold()
        if command == "clear":
            self.newConversation()
            return
        if command == "/voice on":
            self._speak_responses = True
            self._set_status("Spoken replies enabled")
            return
        if command == "/voice off":
            self._speak_responses = False
            self._set_status("Spoken replies disabled")
            return

        if self._busy and len(self._task_queue) >= 5:
            self._set_status("Task queue is full. Wait for a task to finish.")
            return

        request_id = uuid.uuid4().hex
        awareness_context = (
            self._awareness_context_for(prompt)
            if file_context is None
            else None
        )
        self._messages.append({
            "role": "user",
            "content": prompt,
            "requestId": request_id,
        })
        self._messages.append({
            "role": "assistant",
            "content": "",
            "requestId": request_id,
            "state": "queued",
        })
        self.messagesChanged.emit()

        self._task_queue.append({
            "request_id": request_id,
            "prompt": prompt,
            "file_context": file_context,
            "awareness_context": awareness_context,
        })
        self.taskQueueChanged.emit()
        if self._worker is not None:
            self._set_status(
                f"Queued {len(self._task_queue)} task(s) behind the active request"
            )
        else:
            self._start_next_chat()

    def _awareness_context_for(self, prompt: str):
        normalized = prompt.casefold().lstrip()
        polite_prefixes = ("please ", "can you ", "could you ", "would you ")
        while True:
            for prefix in polite_prefixes:
                if normalized.startswith(prefix):
                    normalized = normalized[len(prefix):]
                    break
            else:
                break
        if normalized.startswith((
            "open ", "close ", "launch ", "focus ", "switch to ",
            "start ", "stop ", "delete ", "remove ", "write ", "edit ",
            "fix ", "build ", "create ", "implement ", "modify ",
            "change ", "add ", "refactor ", "update ", "run ",
        )):
            return None
        cues = (
            "this app",
            "this window",
            "current app",
            "current window",
            "active app",
            "active window",
            "what am i working on",
            "what am i doing",
            "what am i looking at",
            "help me with this",
            "how is my pc doing",
            "how is my computer doing",
            "computer health",
            "pc health",
            "system condition",
            "system health",
            "hardware health",
            "is my pc okay",
            "is my computer okay",
            "what is wrong with my pc",
            "what is wrong with my computer",
        )
        if not any(cue in prompt.casefold() for cue in cues):
            return None
        return {
            "last_active_window": dict(self._active_window),
            "system_condition": self._system_status,
            "health_alerts": list(self._health_alerts),
            "cpu_percent": round(self._cpu, 1),
            "memory_percent": round(float(self._memory.percent), 1),
            "battery": self._battery,
            "temperature_sensors": self._temperature_status,
            "network": self._network_status,
            "selected_workspace": self._project_root,
        }

    def _start_next_chat(self):
        if self._worker is not None:
            return
        if not self._task_queue:
            self._active_request_id = ""
            self._set_busy(False)
            self.taskQueueChanged.emit()
            return

        task = self._task_queue.popleft()
        request_id = task["request_id"]
        self._active_request_id = request_id
        assistant_message = self._assistant_message(request_id)
        if assistant_message is not None:
            assistant_message["state"] = "working"
            self.messagesChanged.emit()

        self._set_busy(True)
        self.taskQueueChanged.emit()
        queued = len(self._task_queue)
        self._set_status(
            "Working on your request"
            + (f" · {queued} more queued" if queued else "")
        )

        worker = ChatWorker(
            task["prompt"],
            request_id,
            self,
            file_context=task["file_context"],
            awareness_context=task["awareness_context"],
        )
        worker.chunk.connect(self._append_response)
        worker.status.connect(self._on_worker_status)
        worker.failed.connect(self._append_error)
        worker.finished.connect(self._finish_chat)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _assistant_message(self, request_id: str):
        return next(
            (
                message for message in reversed(self._messages)
                if message.get("role") == "assistant"
                and message.get("requestId") == request_id
            ),
            None,
        )

    @Slot()
    def clearQueuedTasks(self):
        if not self._task_queue:
            return
        cancelled = list(self._task_queue)
        self._task_queue.clear()
        for task in cancelled:
            message = self._assistant_message(task["request_id"])
            if message is not None:
                message["content"] = "Cancelled before starting."
                message["state"] = "cancelled"
        self.messagesChanged.emit()
        self.taskQueueChanged.emit()
        self._set_status(f"Cancelled {len(cancelled)} queued task(s)")

    def _on_worker_status(self, request_id: str, message: str):
        if request_id == self._active_request_id:
            self._set_status(message)

    @Slot()
    def newConversation(self):
        if self._busy:
            self._set_status("Wait for the current response before starting a new chat")
            return
        session_id = getattr(stream_ai, "_session_id", None)
        if session_id:
            memory.clear_session(session_id)
            delattr(stream_ai, "_session_id")
        self._messages = [{
            "role": "assistant",
            "content": "New conversation started. What would you like to do?",
        }]
        self.messagesChanged.emit()
        self._set_status("New conversation")

    def _append_response(self, request_id: str, text: str):
        message = self._assistant_message(request_id)
        if message is None:
            return
        message["content"] += text
        message["state"] = "working"
        self.messagesChanged.emit()

    def _append_error(self, request_id: str, error_message: str):
        message = self._assistant_message(request_id)
        if message is not None:
            message["content"] = (
                f"I couldn't complete that request: {error_message}"
            )
            message["state"] = "error"
            self.messagesChanged.emit()
        self._set_status("Request failed")

    def _finish_chat(self):
        request_id = self._active_request_id
        self._worker = None
        selected_project = getattr(stream_ai, "_project_root", "")
        if selected_project != self._project_root:
            self._project_root = selected_project
            self.projectChanged.emit()
        should_speak = False
        speech_text = ""
        message = self._assistant_message(request_id)
        if message is not None:
            if not message["content"].strip():
                message["content"] = "No response was received. Please try again."
                message["state"] = "error"
                self.messagesChanged.emit()
            elif self._speak_responses:
                should_speak = True
                speech_text = message["content"]

        failed = bool(message and message.get("state") == "error")
        self._active_request_id = ""
        if should_speak:
            self._start_speech(speech_text)
        if self._task_queue:
            self._start_next_chat()
        else:
            self._set_busy(False)
            self.taskQueueChanged.emit()
            self._set_status(
                "Request failed · check the response for details"
                if failed
                else "Ready · local assistant"
            )
            self._notify_windows(
                "Sentinel request failed" if failed else "Sentinel response ready",
                "Open Sentinel to review the response.",
            )

    def _set_busy(self, value: bool):
        if self._busy != value:
            self._busy = value
            self.busyChanged.emit()

    def _set_status(self, value: str):
        self._status_text = value
        self.statusChanged.emit()

    @Slot()
    def startVoiceInput(self):
        if not self.voiceAvailable:
            self._set_status("Install requirements-voice.txt to enable voice input")
            return
        if self._busy or (self._voice_worker and self._voice_worker.isRunning()):
            return
        self._set_status("Listening for one request…")
        worker = VoiceWorker(self)
        worker.transcript.connect(self._on_voice_transcript)
        worker.failed.connect(self._set_status)
        worker.finished.connect(self._finish_voice)
        worker.finished.connect(worker.deleteLater)
        self._voice_worker = worker
        worker.start()

    def _on_voice_transcript(self, text: str):
        self._set_status("Voice request recognized")
        self.sendMessage(text)

    def _finish_voice(self):
        self._voice_worker = None
        self.voiceAvailableChanged.emit()

    def _start_speech(self, text: str):
        if not self.voiceAvailable:
            self._set_status("Install requirements-voice.txt for spoken replies")
            return
        worker = SpeechWorker(text, self)
        worker.failed.connect(self._set_status)
        worker.finished.connect(lambda: setattr(self, "_speech_worker", None))
        worker.finished.connect(worker.deleteLater)
        self._speech_worker = worker
        worker.start()

    @Slot(str)
    def quickAction(self, action: str):
        try:
            if action == "explorer":
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path.home())))
            elif action == "settings" and os.name == "nt":
                os.startfile("ms-settings:")
            elif action == "task-manager" and os.name == "nt":
                subprocess.Popen(["taskmgr.exe"], close_fds=True)
            elif action == "control-panel" and os.name == "nt":
                subprocess.Popen(["control.exe"], close_fds=True)
            elif action == "power-options" and os.name == "nt":
                os.startfile("ms-settings:powersleep")
            elif action == "screenshot":
                screen = QGuiApplication.primaryScreen()
                if screen is None:
                    raise RuntimeError("No display is available for a screenshot.")
                destination = Path(__file__).resolve().parent.parent / "data" / "desktop_preview.png"
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not screen.grabWindow(0).save(str(destination)):
                    raise RuntimeError("The screenshot could not be saved.")
                self._set_status(f"Screenshot saved · {destination}")
                return
            else:
                self._set_status("That quick action is unavailable on this system")
                return
            self._set_status("Quick action opened")
        except (OSError, RuntimeError) as error:
            self._set_status(f"Quick action failed · {error}")

    def _request_confirmation(self, steps, required_phrase: str):
        if self._closing:
            return ""
        request_id = uuid.uuid4().hex
        event = threading.Event()
        record = {"event": event, "response": ""}
        with self._approval_lock:
            self._pending_approvals[request_id] = record

        actions = [
            str(step.get("action", "unknown"))
            for step in steps if isinstance(step, dict)
        ]
        if any(action in {"run_project_tests", "run_project_file"} for action in actions):
            heading = (
                "UNSANDBOXED CODE: This runs with Sentinel's Windows permissions. "
                "It can access files and the network.\n\n"
            )
        elif any(action.startswith("mt5_") for action in actions):
            heading = "FINANCIAL ACTION: This sends a request to the active broker account.\n\n"
        else:
            heading = "Review this action before approving.\n\n"

        details = []
        for step in steps:
            if not isinstance(step, dict):
                continue
            try:
                target = permissions._describe_target(step)
            except Exception:
                target = str(step.get("target", ""))
            details.append(f"• {step.get('action', 'action')}: {target}")
        summary = heading + "\n".join(details)
        self.confirmationRequested.emit(request_id, required_phrase, summary)

        if not event.wait(timeout=300):
            with self._approval_lock:
                self._pending_approvals.pop(request_id, None)
            return ""
        with self._approval_lock:
            response = record["response"]
            self._pending_approvals.pop(request_id, None)
        return response

    @Slot(str, str)
    def resolveConfirmation(self, request_id: str, response: str):
        with self._approval_lock:
            record = self._pending_approvals.get(request_id)
            if not record:
                return
            record["response"] = response
            record["event"].set()

    @Slot()
    def shutdown(self):
        self._closing = True
        self._task_queue.clear()
        with self._approval_lock:
            pending = list(self._pending_approvals.values())
            for record in pending:
                record["response"] = ""
                record["event"].set()
        if self._metrics_timer.isActive():
            self._metrics_timer.stop()
        if self._slow_metrics_timer.isActive():
            self._slow_metrics_timer.stop()
        if self._file_search_timer.isActive():
            self._file_search_timer.stop()

