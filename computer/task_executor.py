import time
import json
import re
import webbrowser

from pathlib import Path
from urllib.parse import urlparse

from computer.windows_control import pc
from computer.desktop_control import desktop
from security.permissions import permissions
from security.windows_health import format_windows_security_status


class TaskExecutor:

    def __init__(self):

        self.allowed_actions = {
            "open_app", "open_website", "open_path", "list_directory", "find_files",
            "find_folders", "find_items",
            "create_folder", "create_file", "copy_path", "system_status",
            "running_apps", "installed_apps", "screenshot", "wait",
            "security_status",
        }

    def execute_step(self, step, approved=False):

        if not isinstance(step, dict):
            return {
                "success": False,
                "message": "Invalid step format."
            }

        action = step.get("action")
        target = step.get("target", "")

        if not isinstance(action, str) or action not in self.allowed_actions:
            return {
                "success": False,
                "message": "Action is not permitted."
            }

        if action in permissions.CONFIRMATION_ACTIONS and not approved:
            return {
                "success": False,
                "message": "Approval is required before changing local files."
            }

        try:

            # OPEN APPLICATION
            if action == "open_app":

                if not isinstance(target, str) or not target.strip():
                    return {
                        "success": False,
                        "message": "No application specified."
                    }

                result = pc.open_app(target.strip())

                success = (
                    isinstance(result, str)
                    and not result.startswith(
                        (
                            "I couldn't find",
                            "Could not open",
                            "Several applications match"
                        )
                    )
                )

                return {
                    "success": success,
                    "message": result
                }

            # OPEN WEBSITE
            elif action == "open_website":

                if not isinstance(target, str):
                    return {
                        "success": False,
                        "message": "Website URL must be text."
                    }

                target = target.strip()
                parsed = urlparse(target)

                if (
                    parsed.scheme not in ("http", "https")
                    or not parsed.netloc
                ):
                    return {
                        "success": False,
                        "message": "Invalid website URL."
                    }

                opened = webbrowser.open_new_tab(target)

                return {
                    "success": bool(opened),
                    "message": (
                        f"Opened website: {target}"
                        if opened
                        else "Could not open website."
                    )
                }

            # OPEN FILE OR FOLDER
            elif action == "open_path":

                if not isinstance(target, str) or not target.strip():
                    return {
                        "success": False,
                        "message": "No file or folder path specified."
                    }

                path = Path(target).expanduser()

                if not path.exists():
                    return {
                        "success": False,
                        "message": "The specified path does not exist."
                    }

                result = pc.open_path(str(path))

                success = (
                    isinstance(result, str)
                    and not result.startswith(
                        (
                            "Could not open",
                            "File or folder does not exist"
                        )
                    )
                )

                return {
                    "success": success,
                    "message": result
                }

            # LIST FOLDER CONTENTS
            elif action == "list_directory":

                if not isinstance(target, str) or not target.strip():
                    return {
                        "success": False,
                        "message": "No folder specified."
                    }

                contents = pc.list_directory(target.strip())

                if not isinstance(contents, list):
                    return {
                        "success": False,
                        "message": str(contents)
                    }

                if not contents:
                    message = "The folder is empty."

                else:
                    lines = []

                    for item in contents[:50]:

                        if isinstance(item, dict):
                            name = item.get("name", "Unknown")
                            item_type = item.get("type", "UNKNOWN")
                            lines.append(f"{item_type}: {name}")

                        else:
                            lines.append(str(item))

                    message = "\n".join(lines)

                    if len(contents) > 50:
                        message += (
                            f"\n...and {len(contents) - 50} more items."
                        )

                return {
                    "success": True,
                    "message": message
                }

            # SEARCH LOCAL STORAGE
            elif action in {"find_files", "find_folders", "find_items"}:

                try:
                    search = json.loads(target)

                except (TypeError, json.JSONDecodeError):
                    return {
                        "success": False,
                        "message": "Invalid file-search parameters."
                    }

                if not isinstance(search, dict):
                    return {
                        "success": False,
                        "message": "File-search parameters must be a JSON object."
                    }

                name = search.get("name", "")
                location = search.get("location", "")
                extension = search.get("extension", "")

                if not isinstance(name, str):
                    return {
                        "success": False,
                        "message": "Search name must be text."
                    }

                if not isinstance(location, str):
                    return {
                        "success": False,
                        "message": "Search location must be text."
                    }

                if not isinstance(extension, str):
                    return {
                        "success": False,
                        "message": "File extension must be text."
                    }

                name = name.strip()
                location = location.strip() or None
                extension = extension.strip()

                if not name and not extension:
                    return {
                        "success": False,
                        "message": "Provide a filename or file extension."
                    }

                if extension and not extension.startswith("."):
                    extension = "." + extension

                if action == "find_files":
                    matches = pc.find_files(
                        search_name=name,
                        location=location,
                        extension=extension,
                        max_results=50,
                    )
                elif action == "find_folders":
                    matches = pc.find_folders(
                        search_name=name,
                        location=location,
                        max_results=50,
                    )
                else:
                    matches = pc.find_items(
                        search_name=name,
                        location=location,
                        item_type="both",
                        max_results=50,
                    )

                if isinstance(matches, str):
                    return {
                        "success": False,
                        "message": matches
                    }

                if not isinstance(matches, list):
                    return {
                        "success": False,
                        "message": "Unexpected file-search result."
                    }

                scope = f" in {location}" if location else " on this computer"
                item_label = {
                    "find_files": "file(s)",
                    "find_folders": "folder(s)",
                    "find_items": "item(s)",
                }[action]

                if not matches:

                    criteria = []

                    if name:
                        criteria.append(f"name containing '{name}'")

                    if extension and action != "find_folders":
                        criteria.append(f"extension '{extension}'")

                    message = (
                        f"No {item_label} found matching "
                        + " and ".join(criteria)
                        + scope
                        + "."
                    )

                else:

                    message = (
                        f"Found {len(matches)} matching {item_label}:\n"
                        + "\n".join(str(item) for item in matches)
                    )

                return {
                    "success": True,
                    "message": message,
                    "data": matches
                }

            # CREATE FOLDER
            elif action == "create_folder":

                if not isinstance(target, str) or not target.strip():
                    return {
                        "success": False,
                        "message": "No folder path specified."
                    }

                result = pc.create_folder(target.strip())

                return {
                    "success": (
                        isinstance(result, str)
                        and result.startswith("Folder created:")
                    ),
                    "message": result
                }

            # CREATE FILE
            elif action == "create_file":

                try:
                    data = json.loads(target)

                except (TypeError, json.JSONDecodeError):
                    return {
                        "success": False,
                        "message": "Invalid file-creation parameters."
                    }

                if not isinstance(data, dict):
                    return {
                        "success": False,
                        "message": "File-creation parameters must be a JSON object."
                    }

                path = data.get("path")
                content = data.get("content", "")

                if not isinstance(path, str) or not path.strip():
                    return {
                        "success": False,
                        "message": "No valid file path specified."
                    }

                if not isinstance(content, str):
                    return {
                        "success": False,
                        "message": "File content must be text."
                    }

                result = pc.create_file(path, content)

                return {
                    "success": (
                        isinstance(result, str)
                        and result.startswith("File created:")
                    ),
                    "message": result
                }

            # COPY FILE OR FOLDER
            elif action == "copy_path":

                try:
                    data = json.loads(target)

                except (TypeError, json.JSONDecodeError):
                    return {
                        "success": False,
                        "message": "Invalid copy parameters."
                    }

                if not isinstance(data, dict):
                    return {
                        "success": False,
                        "message": "Copy parameters must be a JSON object."
                    }

                source = data.get("source")
                destination = data.get("destination")

                if (
                    not isinstance(source, str)
                    or not source.strip()
                    or not isinstance(destination, str)
                    or not destination.strip()
                ):
                    return {
                        "success": False,
                        "message": "Source or destination is missing or invalid."
                    }

                source = source.strip()
                destination = destination.strip()

                result = pc.copy_path(source, destination)

                success = (
                    isinstance(result, str)
                    and result.startswith("Copied successfully")
                )

                return {
                    "success": success,
                    "message": result,
                    "data": [destination] if success else []
                }

            # SYSTEM STATUS
            elif action == "system_status":

                status = pc.system_status()

                if not isinstance(status, dict):
                    return {
                        "success": False,
                        "message": "Could not retrieve system status."
                    }

                return {
                    "success": True,
                    "message": (
                        f"CPU Usage: {status['cpu_usage']}%\n"
                        f"RAM Usage: {status['ram_usage']}%\n"
                        f"Running Processes: "
                        f"{status['running_processes']}"
                    )
                }

            # WINDOWS DEFENDER AND FIREWALL STATUS
            elif action == "security_status":
                status = pc.security_status()
                if not isinstance(status, dict):
                    return {
                        "success": False,
                        "message": str(status),
                    }

                return {
                    "success": True,
                    "message": format_windows_security_status(status),
                }

            # RUNNING APPLICATIONS
            elif action == "running_apps":

                apps = pc.running_apps()

                return {
                    "success": True,
                    "message": (
                        "\n".join(apps[:30])
                        if apps else "No running applications found."
                    )
                }

            # INSTALLED APPLICATIONS
            elif action == "installed_apps":

                apps = pc.installed_apps()

                return {
                    "success": True,
                    "message": (
                        "\n".join(apps[:50])
                        if apps else "No applications found."
                    )
                }

            # SCREENSHOT
            elif action == "screenshot":

                result = desktop.screenshot()

                success = (
                    isinstance(result, str)
                    and result.startswith("Screenshot saved")
                )

                return {
                    "success": success,
                    "message": result
                }

            # WAIT
            elif action == "wait":

                seconds = int(target)

                if not 1 <= seconds <= 10:
                    raise ValueError(
                        "Wait must be between 1 and 10 seconds."
                    )

                time.sleep(seconds)

                return {
                    "success": True,
                    "message": f"Waited {seconds} seconds."
                }

        except Exception as error:

            return {
                "success": False,
                "message": f"Execution error: {error}"
            }

        return {
            "success": False,
            "message": "Action could not be executed."
        }

    # RESOLVE REFERENCES FROM PREVIOUS STEPS
    def resolve_references(self, target, previous_results):

        if not isinstance(target, str):
            return target

        def get_reference(match):

            step_number = int(match.group(1))

            if step_number < 1 or step_number > len(previous_results):
                raise ValueError(
                    f"Step {step_number} has not produced a result."
                )

            previous_step = previous_results[step_number - 1]

            if not previous_step.get("success"):
                raise ValueError(
                    f"Step {step_number} was not successful."
                )

            data = previous_step.get("data")

            if isinstance(data, list):

                if not data:
                    raise ValueError(
                        f"Step {step_number} returned no usable results."
                    )

                return str(data[0])

            if isinstance(data, str) and data:
                return data

            raise ValueError(
                f"Step {step_number} did not return usable data."
            )

        # Support a reference used as the entire target.
        direct_match = re.fullmatch(
            r"\{\{step(\d+)\.first\}\}",
            target.strip()
        )

        if direct_match:
            return get_reference(direct_match)

        # Resolve references inside JSON parameters.
        try:
            data = json.loads(target)

        except json.JSONDecodeError:
            return target

        def resolve_value(value):

            if isinstance(value, dict):

                return {
                    key: resolve_value(item)
                    for key, item in value.items()
                }

            if isinstance(value, list):

                return [
                    resolve_value(item)
                    for item in value
                ]

            if isinstance(value, str):

                match = re.fullmatch(
                    r"\{\{step(\d+)\.first\}\}",
                    value.strip()
                )

                if match:
                    return get_reference(match)

            return value

        resolved = resolve_value(data)

        return json.dumps(resolved)

    # EXECUTE MULTI-STEP PLAN
    def execute_plan(self, plan, stream_callback=None):

        results = []

        if not isinstance(plan, dict):
            return {
                "status": "failed",
                "goal": "",
                "message": "Invalid execution plan.",
                "results": []
            }

        if plan.get("clarification"):

            return {
                "status": "clarification_required",
                "goal": plan.get("goal", ""),
                "message": plan["clarification"],
                "results": []
            }

        steps = plan.get("steps", [])

        if not isinstance(steps, list) or not steps:

            return {
                "status": "failed",
                "goal": plan.get("goal", ""),
                "message": "The plan contains no executable steps.",
                "results": []
            }

        if len(steps) > 6:

            return {
                "status": "failed",
                "goal": plan.get("goal", ""),
                "message": "The plan exceeds the six-step limit.",
                "results": []
            }

        if not permissions.confirm_plan(plan):
            return {
                "status": "cancelled",
                "goal": plan.get("goal", ""),
                "message": "Cancelled. No file or folder changes were made.",
                "results": [],
            }

        def report(message):

            print(message)

            if stream_callback:
                stream_callback(message)

        for index, step in enumerate(steps, start=1):

            if not isinstance(step, dict):

                result = {
                    "success": False,
                    "message": "Invalid step format."
                }

                action = "unknown"

            else:

                action = step.get("action", "unknown")
                target = step.get("target", "")

                report(f"\nExecuting step {index}: {action}")

                try:

                    execution_step = step.copy()

                    execution_step["target"] = (
                        self.resolve_references(
                            target,
                            results
                        )
                    )

                    result = self.execute_step(execution_step, approved=True)

                except Exception as error:

                    result = {
                        "success": False,
                        "message": (
                            f"Reference resolution failed: {error}"
                        )
                    }

            step_result = {
                "step": index,
                "action": action,
                "success": result["success"],
                "message": result["message"]
            }

            if "data" in result:
                step_result["data"] = result["data"]

            results.append(step_result)

            report(result["message"])

            if not result["success"]:

                report("Task stopped because a step failed.")
                break

        completed = (
            len(results) == len(steps)
            and all(item["success"] for item in results)
        )

        return {
            "status": "completed" if completed else "failed",
            "goal": plan.get("goal", ""),
            "results": results
        }


executor = TaskExecutor()