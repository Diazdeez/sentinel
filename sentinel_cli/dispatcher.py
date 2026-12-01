"""Ordered dispatch for direct CLI commands."""

from sentinel_cli.commands.admin import (
    _handle_admin_command,
    _handle_unlock_command,
)
from sentinel_cli.commands.apps_web import (
    _handle_app_command,
    _handle_image_command,
    _handle_web_command,
)
from sentinel_cli.commands.clipboard import _handle_clipboard_command
from sentinel_cli.commands.conversation import (
    _handle_feedback_command,
    _handle_file_read_command,
    _handle_memory_command,
    _handle_new_project_command,
    _handle_project_command,
)
from sentinel_cli.commands.filesystem import _handle_filesystem_command
from sentinel_cli.commands.network import _handle_network_command
from sentinel_cli.commands.notifications import _handle_notify_command
from sentinel_cli.commands.system import (
    _handle_power_command,
    _handle_system_command,
)
from sentinel_cli.commands.trading import _handle_mt5_command
from sentinel_cli.commands.windows import _handle_window_command


COMMAND_HANDLERS = (
    _handle_memory_command,
    _handle_file_read_command,
    _handle_project_command,
    _handle_new_project_command,
    _handle_image_command,
    _handle_app_command,
    _handle_web_command,
    _handle_mt5_command,
    _handle_admin_command,
    _handle_unlock_command,
    _handle_window_command,
    _handle_system_command,
    _handle_power_command,
    _handle_filesystem_command,
    _handle_network_command,
    _handle_clipboard_command,
    _handle_notify_command,
)


def dispatch_command(command):
    """Run the first feature handler that recognizes a command."""
    for handler in COMMAND_HANDLERS:
        response = handler(command)
        if response is not None:
            return response
    return None


def dispatch_feedback(command):
    """Handle feedback after voice input has been resolved by the app loop."""
    return _handle_feedback_command(command)
