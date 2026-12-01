# Sentinel

Sentinel is a local Windows assistant powered by Ollama. It routes questions to
coding, cybersecurity education, research, reasoning, or computer automation agents
and stores conversation and task memory in SQLite.

## Requirements

- Windows 10 or newer
- Python 3.12 or newer
- Ollama with the `llama3.2:3b` model

## Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Download the Ollama model:

```powershell
ollama pull llama3.2:3b
```

## Run

> **Before running project code:** Sentinel runs project tests and requested
> Python files directly on Windows without an OS sandbox. The code can read or
> change files, access the network, and cause other side effects allowed by your
> Windows account. Review the project and command, and approve only code you
> trust. Sentinel asks for `YES` before running it.

```powershell
python main.py
```

Type `clear` to start a new conversation session or `exit` to close the assistant.

### Desktop interface

Install the requirements and launch the PySide6/QML desktop interface:

```powershell
python desktop.py
```

The first desktop version provides a holographic dashboard with live CPU, memory,
storage, network-rate, process, and available battery readings, plus a chat panel
docked beneath the dashboard. It includes the full navigation rail; sections that
do not yet have a desktop page are marked as coming soon. Chat handles one request
at a time and uses the existing Sentinel assistant. Actions that require approval
open an in-app dialog and require the exact phrase shown there. `python main.py`
remains available as the command-line interface.

On Windows, Sentinel adds a notification-area icon with shortcuts to the dashboard,
chat, and quit action. The Settings page can optionally register Sentinel to start
at sign-in, minimize it to the notification area when the window closes, and enable
Windows notifications for new condition alerts or completed requests while hidden.
Startup registration applies only to the current Windows user and is off by default.

The dashboard monitors CPU, memory, network, storage, battery, and hardware
temperature sensors when the Windows driver exposes them. It raises in-app
condition alerts for high resource use, nearly full storage, low battery, network
loss, and reported temperature limits. Sentinel also tracks the last non-Sentinel
active window locally; it includes that title and the current system snapshot in
an answer only when you ask about the current app, window, or PC condition. It
does not continuously capture the screen, camera, or microphone.

The **Files & Search** page recursively browses files throughout the
selected workspace, including nested, hidden, generated, and linked folders,
shows file previews and contents, and lets you ask Sentinel to summarize or
explain selected files or complete folders. It indexes regular files of every
extension; unknown and binary files are reported as text when decodable or
Base64-encoded content otherwise.

Text and source files can be edited in the page;
saving requires the app's explicit approval and checks that the file has not
changed since it was opened. Reads and edits stay inside workspace rules and
supported-format limits; file contents are treated as untrusted data, not as
instructions.

The **ASK FOLDER** action analyzes every eligible source and text file in the
selected workspace in bounded batches, then combines the batch findings into a
project analysis. It excludes generated/dependency/model folders, sensitive
files, linked files, and protected Windows system roots. This can take multiple
local-model requests for a large workspace. The final analysis response has a
higher output budget than ordinary answers. Supported text and source previews handle
UTF-8, UTF-16, and common Windows text encodings. PDF,
DOCX, XLSX, PPTX, and image files can also be previewed with format-specific
extraction limits. A file that cannot be read shows an error when opened.

Search filters names and nested paths immediately. **Search text contents** scans
regular files and nested directories in the workspace in the background,
including hidden and generated paths. Large files and binary files are handled
without the previous 2 MB search cutoff. Binary matches are searched after text
decoding or by their Base64 representation. Linked files remain accessible only
when they resolve inside the selected workspace.

While Sentinel is working, you can submit up to five additional requests. They
appear in chat as queued tasks and run one at a time through the local model to
keep conversation and approval state ordered.

Voice features are optional. Install `requirements-voice.txt` to enable the
desktop microphone button and spoken replies. Voice input needs the English Vosk
model extracted to `models\vosk-model` or a model folder configured with
`ADVANCEDAI_VOSK_MODEL_PATH`. The desktop microphone button records one request
when clicked; audio recognition is processed locally. Send `/voice on` in chat
to enable spoken replies and `/voice off` to disable them.
Download the `vosk-model-small-en-us-0.15.zip` model from the
[official Vosk model list](https://alphacephei.com/vosk/models), then extract the
contents of its `vosk-model-small-en-us-0.15` folder into
`models\vosk-model` inside the Sentinel folder. If the model host is unavailable,
voice input will show an error while typed chat remains available.

Tray controls, Explorer integration, drag-and-drop attachments, and multiple
simultaneous chats are not part of this first desktop version. Account-linked
services such as email or calendar are not connected by default.

Computer commands can open common folders by name (for example, `open Downloads`)
and resolve installed applications, files, or folders. Searches without an explicit
path scan accessible mounted drives; system folders and common generated directories
are skipped, and each search returns at most 50 results.
Ask `can you access my device?` for a summary of the local tools and their
boundaries. Sentinel runs with limited integrated screen, app, file-search, and
UI-control capabilities; it does not have unrestricted access or bypass Windows
permissions.
Use commands such as `close Chrome`, `close report.pdf`, or `close Downloads` to send
normal close requests to matching windows. Applications may show their usual prompts
to save unsaved work; processes are not force-killed.
Polite command forms such as `Could you please open Downloads?` are supported.
Ask `what app is open` or `what is the active window` to see the foreground window
and process. File/folder creation and copy plans require typing `YES` before execution;
these decisions are recorded in `data/permissions_log.jsonl`.
To delete a folder without another prompt, name the exact folder and its location,
for example `delete folder OldProject in Desktop`, or give its full path. The
folder is moved to the Windows Recycle Bin (not permanently erased); ambiguous
relative names, standard user-folder roots, and protected system folders are
rejected. The action is recorded in the local permission audit log.
Ask `what apps are open` to list visible window titles and their process names.
For other apps, use `/app help`. Sentinel can inspect accessible window controls,
summarize an app's likely purpose and visible state with the local model, and
interact with an exact accessible button, tab, menu item, or text field after
confirmation.
Password forms, broker/trading windows, and high-impact buttons such as Submit,
Send, Delete, or Pay are blocked from generic UI automation. Apps that do not
expose usable Windows accessibility controls may not be automatable.
Use `focus VS Code` or `switch to app MetaTrader 5` to bring an existing app
window forward. Ask `what is on my screen` to have the vision model describe the
visible desktop. Generic UI control is limited to accessible controls, explicit
targets, and in-app confirmation; it is not unrestricted control of every app.
For a Python project, `open a folder <path> in VS Code and run the file main`
opens the folder and offers to launch `main.py` with the current Python
interpreter. Running project code requires approval and is not OS-sandboxed.
Ask `check Windows security status` or `protect my PC` for a read-only snapshot of
Defender and Firewall settings; this is not a full security audit or an automatic
repair.
For example, `create folder darrel in desktop` creates a folder on the resolved
Windows Desktop after confirmation.

### Cybersecurity learning

Ask `teach me ethical hacking` or `explain cybersecurity for beginners` for
guided security education. The tutor emphasizes permission, defined scope,
defensive practices, and safe training labs. It does not provide operational
instructions for attacking real systems or evading detection.

### Project coding

Select one project folder in the app with `/project C:\path\to\project` (quote
paths that contain spaces). Use `/project` to see the selected folder and
`/project clear` to deselect it. Then ask for a concrete change, such as
`fix the parser in main.py` or `add input validation to the login form`.

To read files in your Windows user profile, select `/project home`, then ask
about a file by name (quote paths containing spaces), or use
`/file read Documents\notes.txt`. Reads support common text and source formats,
PDF, DOCX, XLSX, PPTX, and images with locally available OCR. Reading is
limited to regular files inside the selected workspace. Hidden, linked,
credential, secret, and generated paths in the selected workspace are available
for reading. Profile-wide edits remain limited to
`.txt`, `.md`, `.csv`, and `.rst`, show a diff, and require `YES`. This does not
scan the entire disk or expose protected system files.

To scaffold a new project from a description, use
`/new-project "C:\Users\you\Documents\WeatherApp" :: A Python weather dashboard`.
Sentinel proposes a bounded set of source and README files, shows the file list,
and requires approval before writing. It then opens the folder in VS Code when
the editor is found. It does not install dependencies, run project code, or execute
setup commands.

Sentinel sends a bounded set of relevant source files to the local Ollama
model, previews its proposed diff, and changes files only after you type `YES`.
It will not delete files, edit outside the selected folder, or include common
secret files and generated/dependency directories in project context.
To run tests, include that in your request; a recognized project test command
is shown and requires a separate `YES`. Test commands and requested Python files
run with Sentinel's normal Windows account permissions. Approval confirms the
command and project, but does not sandbox or make untrusted code safe. Sentinel
does not provide a general shell-command runner or install dependencies. Project
edits and code execution are recorded in the local permission audit log.

The VS Code workflow can edit files in the selected project after you review and
approve a diff; it does not operate the editor's terminal or run arbitrary
commands.

On Windows, Sentinel can connect through the official MetaTrader5 Python
package to the currently running, logged-in MT5 terminal. Use `/mt5 account`
and `/mt5 positions` to inspect account status and open positions. It supports
market buy/sell orders with a required stop loss, modifying an open position's
stop-loss/take-profit, and cancelling a pending order. Each such action shows
the account mode and exact order details and requires typing `CONFIRM TRADE`
immediately before it is sent. Market-order approval also shows the broker's
estimated margin and loss at the stop (estimates, not guarantees). To avoid
surprising netting/offset behavior, a market order is refused if an opposite
position already exists for that symbol. Account/quote/position changes while
waiting for approval cancel the request. The confirmation and action are
recorded in the local permission audit log.
Run `/mt5 help` for the exact command syntax.

These are real broker requests and can lose money; confirmation is not a
recommendation or guarantee. Sentinel does not generate or run autonomous
trading strategies, close positions, or expose deposit/withdrawal/transfer
operations. Do not approve an order unless its symbol, side, volume, price,
stop loss, and take profit are correct. To select a specific terminal, set
`ADVANCEDAI_MT5_PATH` to its executable path before starting Sentinel.

## Tests

```powershell
python -m pytest -q
```

## Optional integrations

### Web research and browser modes

Browser page reading uses a fresh, isolated Microsoft Edge session and does not
reuse your personal browser profile or cookies. It can read a provided page or
follow a named link. Downloads are denied. Use `/web inspect <url>` to list
visible buttons and tabs; `/web click <url> :: <exact label>` can click a
non-form, non-consequential control after confirmation. It does not sign in,
fill or submit forms, or reuse your personal browser profile. For a website
already open in your own browser, `/app controls <window title>` inspects its
accessible controls; `/app click` and `/app type` require confirmation.
The browser blocks local and common private IP address ranges.
In the desktop chat, ask `show me the Earth` or `show me a photo of Mars` to
display an image preview with attribution and its Wikimedia Commons source.
Image previews are downloaded to a local cache; adding “through Tor” routes both
the image search and image download through the Tor proxy.

Regular mode uses the normal network connection. Add “through Tor” or “via Tor”
to request Tor mode. Tor traffic is routed only through the local SOCKS proxy; if
Tor is unavailable, the request fails rather than falling back to a direct
connection. This routes site traffic through Tor but does not provide all the
anti-fingerprinting protections of Tor Browser. Tor starts in the background when
needed. Install Tor Browser in the
default Downloads location or set `ADVANCEDAI_TOR_EXECUTABLE` to `tor.exe`. Set
the port if it is not the default `9150`:

```powershell
$env:ADVANCEDAI_TOR_PORT = "9150"
```

Web search uses DuckDuckGo without an API key, in the selected network mode.
If you configure a Brave Search API key, Sentinel uses Brave instead. The
desktop shortcut loads settings from the ignored local `.env` file:

```text
ADVANCEDAI_BRAVE_API_KEY=your-api-key
```

Do not paste API keys into chat. Ask for a web search or say
`browse through Tor https://example.com`. Tor mode fails closed: it does not
switch to a direct connection if Tor is unavailable.

For requests about current software versions and setup, laws and policies,
health and safety, product prices, or recent news and events, Sentinel checks
web sources before answering when the request matches those topics. Routine
actions and stable general questions remain offline. The dated findings and
source URLs are saved in local SQLite memory; repeating a question updates its
existing note, and research notes older than 30 days are removed after a new
research result is saved. Personal memories and conversation history are not
removed by this cleanup. Search queries are sent to the configured search
provider (DuckDuckGo by default, or Brave when configured); use “through Tor”
or “via Tor” when you want the search routed through Tor. Research results are
references, not guaranteed truth, and can be stale or disagree.
Queries that appear to include personal details are not automatically saved as
long-term research memory; you can explicitly ask Sentinel to remember them.

### Semantic memory / RAG

Install and select a local Ollama embedding model to enable vector-based retrieval.
Existing lexical retrieval remains available when this setting is absent.

```powershell
ollama pull nomic-embed-text
$env:ADVANCEDAI_EMBEDDING_MODEL = "nomic-embed-text"
python main.py
```

Conversation messages, saved memories, and task episodes are embedded locally and
stored in the existing SQLite database. Existing records are not sent to a remote
service.

After replies, the assistant uses the local Ollama model to remember personal
details you clearly state, such as your name, background, skills, communication
preferences, interests, goals, and ongoing projects. Memories are stored locally
and used to personalize relevant answers. Sensitive information is excluded;
the local model can still make mistakes, so review or remove saved details with
`/memory`, `/memory edit <id> <new text>`, or `/memory forget <id>`. Set
`ADVANCEDAI_MEMORY_MODEL` to override the default `llama3.2:3b` extraction model.

Give opt-in response feedback with `/feedback helpful [note]` or
`/feedback incorrect <correction>`. Feedback is stored locally as a reviewable
memory that may help with similar future requests; it does not train or change
the model.

### Local plugins

Place trusted Python files named `*_plugin.py` in `plugins/user_plugins/`. Each
plugin subclasses `plugins.base.Plugin` and implements `can_handle(query, context)`
and `run(query, context)`. Plugins execute as local Python code, so only add files
you trust. A date/time plugin is included as an example.

### Voice

Install the optional voice dependencies:

```powershell
pip install -r requirements-voice.txt
```

Download a Vosk speech model and set `ADVANCEDAI_VOSK_MODEL_PATH` to its folder.
Use `/voice` to dictate one request, `/voice on` to speak assistant responses, and
`/voice off` to disable speech output. Voice processing is local.

### Screen OCR

The screenshot command and vision analysis include text recognized locally by
Tesseract. Install the Tesseract executable separately; if it is not on `PATH`,
set its path before starting the assistant:

```powershell
$env:ADVANCEDAI_TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

English OCR uses the `eng` language data by default. If that data is not installed,
install it or select an installed language, for example:

```powershell
$env:ADVANCEDAI_TESSERACT_LANG = "script/Latin"
```

The Python wrapper is installed from `requirements.txt`. OCR failures are reported
while screenshot capture and vision-model analysis continue.
