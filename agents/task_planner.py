import json
import re
from ollama import chat

MODEL = "llama3.2:3b"

MAX_STEPS = 6

# Only actions supported by the current TaskExecutor.
ALLOWED_ACTIONS = {
    "open_app", "open_website", "open_path", "list_directory", "find_files",
    "find_folders", "find_items",
    "create_folder", "create_file", "copy_path", "system_status",
    "running_apps", "installed_apps", "screenshot", "wait",
    "security_status",
}

# These actions currently return data that later steps can use.
ACTIONS_WITH_DATA = {
    "find_files",
    "find_folders",
    "find_items",
    "copy_path"
}

# Supported dynamic reference format:
# {{step1.first}}
REFERENCE_PATTERN = re.compile(
    r"\{\{step(\d+)\.first\}\}"
)


SYSTEM_PROMPT = """
You are the intelligent task planning engine of an advanced Windows AI assistant.

Your responsibility is to understand the user's actual intention
and convert it into accurate, executable steps.

You must think about the complete task before generating the plan.

Interpret natural language by meaning, not exact command wording. Support
polite and indirect requests, common synonyms, contractions, and requests
that combine multiple actions. For example, "would you mind opening my
downloads?" means open the Downloads folder, and "could you find the latest
invoice and show me its folder?" means find the invoice, then open its parent
folder only if the existing actions and exact path make that unambiguous.
Ignore conversational filler, but preserve filenames, paths, extensions,
sequence, and constraints exactly. If multiple interpretations would cause
different actions, ask a concise clarification instead of guessing.

Never infer permission from phrasing. Creating, copying, editing, changing
settings, interacting with another app, or executing project code still
requires the existing approval flow. Use only the actions listed below; do not
invent shell commands or bypass permission checks.

AVAILABLE ACTIONS:

1. open_app
   target = application name

2. open_website
   target = complete HTTP or HTTPS URL

3. open_path
   target = existing file or folder path

4. list_directory
   target = folder path

5. find_files
   target = JSON string:
   {"name":"filename or keyword","location":"folder path","extension":".py"}

   If location is empty, search the whole computer. Only set a location
   when the user explicitly names a folder or path.

6. find_folders
   target = JSON string:
   {"name":"folder name","location":"optional folder path"}

7. find_items
   target = JSON string:
   {"name":"file or folder name","location":"optional folder path"}

8. create_folder
   target = complete new folder path

9. create_file
   target = JSON string:
   {"path":"complete file path","content":"file contents"}

10. copy_path
   target = JSON string:
   {"source":"existing path","destination":"new path"}

11. system_status
   target = ""

12. running_apps
    target = ""

13. installed_apps
    target = ""

14. screenshot
    target = ""

15. wait
    target = number of seconds

16. security_status
   target = ""
   Read Windows Defender and Firewall status without changing settings.

IMPORTANT INTENT DISTINCTIONS:

LISTING:

If the user asks:
- Show what is inside a folder.
- List files in Downloads.
- Display folder contents.

Use list_directory.

SEARCHING:

If the user asks:
- Find Python files.
- Search for a PDF.
- Locate a file named report.
- Find all images in a folder.

Use find_files.

If the user asks for a folder by name, use find_folders.
If the user does not specify whether the named item is a file or folder,
use find_items.

Never use list_directory when the user explicitly asks to find or
search for files.


DEPENDENT TASKS:

You can create plans where later steps depend on earlier steps.

Use this reference format:

{{step1.first}}

It means the first item returned in the data from step 1.

Supported examples:

- find_files returns matching file paths.
- copy_path returns the destination path.

You may reference these results in later steps.

IMPORTANT REFERENCE RULES:

1. Only reference a step that appears earlier in the plan.

2. Never reference the current step or a future step.

3. Only use {{stepN.first}} when the referenced action returns data.

4. find_files, find_folders, find_items and copy_path return usable data.

5. create_folder does not currently return data.
   Do not reference its result.

6. Do not invent paths, filenames or extensions.

7. When copying a file found in an earlier step, use the reference
   instead of guessing the source path.

8. When opening a file copied in an earlier step, use the reference
   to the copy_path result.

9. Preserve the exact execution order required by the user.

10. If a required location or filename cannot reasonably be determined,
    ask the user for clarification.


DEPENDENT TASK EXAMPLE:

User:

Find main.py inside C:/C/AdvancedAI,
copy it to C:/AdvancedAI/backup/main.py,
then open the copied file.

Correct plan:

{
    "goal": "Find main.py, copy it to the backup folder and open the copy.",
    "clarification": "",
    "steps": [
        {
            "action": "find_files",
            "target": "{\"name\":\"main.py\",\"location\":\"C:/AdvancedAI\",\"extension\":\".py\"}"
        },
        {
            "action": "copy_path",
            "target": "{\"source\":\"{{step1.first}}\",\"destination\":\"C:/AdvancedAI/backup/main.py\"}"
        },
        {
            "action": "open_path",
            "target": "{{step2.first}}"
        }
    ]
}

The second step uses the file found by the first step.

The third step uses the copied file returned by the second step.


MORE EXAMPLES:

User: Find Python files inside C:/AdvancedAI

{
    "goal": "Find Python files inside AdvancedAI.",
    "clarification": "",
    "steps": [
        {
            "action": "find_files",
            "target": "{\"name\":\"\",\"location\":\"C:/AdvancedAI\",\"extension\":\".py\"}"
        }
    ]
}

User: Show everything inside Downloads

{
    "goal": "Display the contents of Downloads.",
    "clarification": "",
    "steps": [
        {
            "action": "list_directory",
            "target": "C:/Users/USER/Downloads"
        }
    ]
}

User: Open my CV at C:/Users/USER/Documents/CV.pdf

{
    "goal": "Open the CV.",
    "clarification": "",
    "steps": [
        {
            "action": "open_path",
            "target": "C:/Users/USER/Documents/CV.pdf"
        }
    ]
}

User: Create a folder called Projects inside Documents

{
    "goal": "Create the Projects folder.",
    "clarification": "",
    "steps": [
        {
            "action": "create_folder",
            "target": "C:/Users/USER/Documents/Projects"
        }
    ]
}

User: Copy C:/AdvancedAI/main.py to C:/AdvancedAI/backup/main.py

{
    "goal": "Copy main.py into the backup folder.",
    "clarification": "",
    "steps": [
        {
            "action": "copy_path",
            "target": "{\"source\":\"C:/AdvancedAI/main.py\",\"destination\":\"C:/AdvancedAI/backup/main.py\"}"
        }
    ]
}


GENERAL RULES:

- Return valid JSON only.
- Maximum 6 steps.
- Preserve execution order.
- Interpret the user's intended outcome across natural paraphrases, polite
  wording, synonyms, and different word order. Do not depend on one exact verb.
- Treat "could you" or "would you mind" as a request when the user is asking
  Sentinel to perform an action. Treat how-to, capability, and explanation
  questions as questions, not permission to act.
- Respect negation, cancellation, and hypothetical wording. Do not plan an
  action that the user says not to perform or has cancelled.
- If the requested effect, item, or destination is unclear, ask for clarification
  instead of guessing.
- Never invent unknown paths.
- Never invent file names.
- Do not use list_directory for explicit file searches.
- Do not use find_files when the user only wants folder contents.
- Use an empty name when searching by extension alone.
- Leave search location empty to search every accessible local drive.
- Only restrict a search location when the user provides a specific path.
- Use complete paths when the user supplies them.
- If a required detail is missing, ask for clarification.
- Do not generate shell commands or Python code.
- Do not generate delete, move or rename actions.
- Never claim that an action has succeeded.
- Use only the available actions.
- Do not include explanations outside the JSON.


OUTPUT FORMAT:

{
    "goal": "Description of the task",
    "clarification": "",
    "steps": [
        {
            "action": "find_files",
            "target": "..."
        }
    ]
}

If clarification is required:

{
    "goal": "Description of the task",
    "clarification": "The question that needs to be asked.",
    "steps": []
}
"""


def validate_references(target, current_step, previous_actions):

    references = REFERENCE_PATTERN.findall(target)

    for reference in references:

        step_number = int(reference)

        if step_number < 1:
            raise ValueError("Invalid step reference.")

        if step_number >= current_step:
            raise ValueError(
                f"Step {current_step} cannot reference "
                f"step {step_number}. Only earlier steps are allowed."
            )

        referenced_action = previous_actions[step_number - 1]

        if referenced_action not in ACTIONS_WITH_DATA:
            raise ValueError(
                f"Step {step_number} does not return usable data. "
                f"Cannot reference its result."
            )


def validate_step(step, index, previous_actions):

    if not isinstance(step, dict):
        raise ValueError(
            f"Invalid task step at position {index}."
        )

    action = step.get("action")
    target = step.get("target", "")

    if action not in ALLOWED_ACTIONS:
        raise ValueError(
            f"Unsupported action at step {index}: {action}"
        )

    if not isinstance(target, str):
        raise ValueError(
            f"Invalid target at step {index}."
        )

    target = target.strip()

    # Validate any dynamic references before execution.
    validate_references(
        target,
        index,
        previous_actions
    )

    if action in {"find_files", "find_folders", "find_items"}:

        try:
            search = json.loads(target)

        except json.JSONDecodeError:
            raise ValueError(
                f"Invalid file search parameters at step {index}."
            )

        if not isinstance(search, dict):
            raise ValueError(
                "File search parameters must be an object."
            )

        name = search.get("name", "")
        location = search.get("location", "")
        extension = search.get("extension", "")

        if not all(
            isinstance(value, str)
            for value in (name, location, extension)
        ):
            raise ValueError(
                "Invalid file search parameter types."
            )

        if not name.strip() and not extension.strip():
            raise ValueError(
                "File search requires a filename or extension."
            )

        if action == "find_folders" and extension.strip():
            raise ValueError("Folder searches do not accept a file extension.")

        if extension and not extension.startswith("."):
            extension = "." + extension

        parameters = {"name": name, "location": location}
        if action != "find_folders":
            parameters["extension"] = extension
        target = json.dumps(parameters)

    elif action == "create_file":

        try:
            data = json.loads(target)

        except json.JSONDecodeError:
            raise ValueError(
                "Invalid file creation parameters."
            )

        if not isinstance(data, dict):
            raise ValueError(
                "File creation parameters must be an object."
            )

        if not isinstance(data.get("path"), str):
            raise ValueError(
                "File creation requires a valid path."
            )

        if not data["path"].strip():
            raise ValueError(
                "File creation requires a non-empty path."
            )

        if not isinstance(data.get("content", ""), str):
            raise ValueError(
                "File content must be text."
            )

        target = json.dumps(data)

    elif action == "copy_path":

        try:
            data = json.loads(target)

        except json.JSONDecodeError:
            raise ValueError(
                "Invalid copy parameters."
            )

        if not isinstance(data, dict):
            raise ValueError(
                "Copy parameters must be an object."
            )

        if not all(
            isinstance(data.get(key), str) and data[key].strip()
            for key in ("source", "destination")
        ):
            raise ValueError(
                "Copy requires a source and destination."
            )

        target = json.dumps(data)

    elif action == "wait":

        if not re.fullmatch(r"\d+", target):
            raise ValueError(
                "Wait target must be a whole number."
            )

        seconds = int(target)

        if not 1 <= seconds <= 10:
            raise ValueError(
                "Wait must be between 1 and 10 seconds."
            )

    elif action in {
        "open_app", "open_website", "open_path", "list_directory", "create_folder"
    }:

        if not target:
            raise ValueError(
                f"{action} requires a target."
            )

    return {
        "action": action,
        "target": target
    }


def create_plan(question):

    if not isinstance(question, str) or not question.strip():
        raise ValueError(
            "A valid user request is required."
        )

    response = chat(
        model=MODEL,
        think=False,
        keep_alive="10m",
        format="json",
        options={
            "num_predict": 1200,
            "temperature": 0.1
        },
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": "/no_think\n" + question.strip()
            }
        ]
    )

    content = response.message.content or ""

    if not content.strip():
        raise ValueError(
            "Planner returned an empty response."
        )

    try:
        plan = json.loads(content)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Planner returned invalid JSON: {error}"
        )

    if not isinstance(plan, dict):
        raise ValueError(
            "Invalid plan format."
        )

    goal = plan.get("goal", "")
    clarification = plan.get("clarification", "")
    steps = plan.get("steps", [])

    if not isinstance(goal, str):
        raise ValueError("Invalid goal.")

    if not isinstance(clarification, str):
        raise ValueError("Invalid clarification.")

    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ValueError(
            f"Invalid number of task steps. Maximum: {MAX_STEPS}."
        )

    # If more information is required, do not execute anything.
    if clarification.strip():

        return {
            "goal": goal,
            "clarification": clarification,
            "steps": []
        }

    if not steps:
        raise ValueError(
            "Planner did not generate any executable steps."
        )

    validated = []
    previous_actions = []

    for index, step in enumerate(steps, start=1):

        validated_step = validate_step(
            step,
            index,
            previous_actions
        )

        validated.append(validated_step)

        previous_actions.append(
            validated_step["action"]
        )

    # Safeguard against obvious search/listing mistakes.
    search_words = ("find ", "search for ", "locate ", "look for ")

    listing_words = (
        "list ",
        "show contents", "show everything inside", "what is inside"
    )

    question_lower = question.lower()

    explicitly_searching = any(
        word in question_lower
        for word in search_words
    )

    explicitly_listing = any(
        word in question_lower
        for word in listing_words
    )

    if explicitly_searching and not explicitly_listing:

        for step in validated:

            if step["action"] == "list_directory":

                location = step["target"]

                step["action"] = "find_files"

                step["target"] = json.dumps({
                    "name": "",
                    "location": location,
                    "extension": ""
                })

                # The executor requires either a name or extension.
                raise ValueError(
                    "The planner confused a file search with "
                    "a folder listing. Please specify a filename "
                    "or file extension."
                )

    return {
        "goal": goal,
        "clarification": "",
        "steps": validated
    }
