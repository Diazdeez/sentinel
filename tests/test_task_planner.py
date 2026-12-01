import pytest

from agents.task_planner import validate_step
from security.permissions import PermissionManager


def test_planner_rejects_actions_outside_approved_capabilities():
    with pytest.raises(ValueError, match="Unsupported action"):
        validate_step(
            {"action": "run_arbitrary_command", "target": "whoami"},
            1,
            [],
        )


def test_file_creation_remains_confirmation_gated():
    assert "create_file" in PermissionManager.CONFIRMATION_ACTIONS
