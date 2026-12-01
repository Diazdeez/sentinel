import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import BadZipFile


SOURCE_EXTENSIONS = {
    ".c", ".cc", ".cpp", ".cs", ".css", ".go", ".h", ".hpp", ".html",
    ".java", ".js", ".jsx", ".json", ".kt", ".md", ".php", ".py", ".rb",
    ".rs", ".toml", ".ts", ".tsx", ".vue", ".xml", ".yaml", ".yml",
}
USER_DOCUMENT_EXTENSIONS = {".csv", ".md", ".rst", ".txt"}
OFFICE_EXTENSIONS = {".docx", ".pdf", ".pptx", ".xlsx"}
IMAGE_EXTENSIONS = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
TEXT_READ_EXTENSIONS = {
    ".cfg", ".conf", ".ini", ".jsonl", ".log", ".sql",
} | USER_DOCUMENT_EXTENSIONS | SOURCE_EXTENSIONS

EXCLUDED_DIRECTORIES = {
    ".git", ".hg", ".svn", ".venv", "venv", "env",
    "node_modules", "__pycache__", ".pytest_cache", "build", "dist",
    "target", ".mypy_cache", ".ruff_cache", ".tox",
}
SENSITIVE_NAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "id_rsa", "id_ed25519", "id_ecdsa",
    ".git-credentials", ".npmrc", ".pypirc", ".netrc", "known_hosts",
}

MAX_CONTEXT_FILES = 10
MAX_CONTEXT_CHARS = 40_000
MAX_CHANGES = 5
MAX_CHANGE_CHARS = 60_000
MAX_TEST_SECONDS = 120
MAX_DIRECT_READ_CHARS = 2_000_000
MAX_DIRECT_READ_BYTES = 25 * 1024 * 1024
MAX_EDITOR_CHARS = 200_000
MAX_EDITOR_FILE_BYTES = 1_000_000
MAX_FILE_SEARCH_FILE_BYTES = 50 * 1024 * 1024

CONTEXT_EXCLUDED_DIRECTORIES = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", ".pytest_tmp", "build", "dist", "target",
    "vendor", "models", "logs", ".ssh", ".aws", ".azure",
    ".gnupg", ".config", "appdata", "credentials", "secrets",
}
CONTEXT_PREFERRED_NAMES = {
    "readme.md", "main.py", "desktop.py", "pyproject.toml",
    "requirements.txt", "requirements-voice.txt",
}


class ProjectWorkspaceError(ValueError):
    pass


def _decode_text_bytes(data):
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return data.decode("utf-32")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig")

    sample = data[:4096]
    if len(sample) >= 4 and b"\x00" in sample:
        even_nuls = sample[0::2].count(0)
        odd_nuls = sample[1::2].count(0)
        if even_nuls > len(sample) // 12:
            return data.decode("utf-16-be")
        if odd_nuls > len(sample) // 12:
            return data.decode("utf-16-le")

    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _read_text_with_size(path, max_bytes=None):
    with Path(path).open("rb") as source:
        data = source.read(max_bytes + 1 if max_bytes is not None else -1)
    if max_bytes is not None and len(data) > max_bytes:
        raise ValueError(f"File exceeds the {max_bytes}-byte read limit.")
    return _decode_text_bytes(data), len(data)


def _read_text_with_cancel(path, max_bytes, should_cancel):
    chunks = []
    total = 0
    with Path(path).open("rb") as source:
        while True:
            if should_cancel is not None and should_cancel():
                raise InterruptedError("Search cancelled by user.")
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"File exceeds the {max_bytes}-byte read limit.")
            chunks.append(chunk)
    return _decode_text_bytes(b"".join(chunks)), total


def read_text_preserving_newlines(path, max_bytes=None):
    content, _ = _read_text_with_size(path, max_bytes)
    return content


class ProjectWorkspace:
    def __init__(self, root):
        if not isinstance(root, (str, Path)) or not str(root).strip():
            raise ProjectWorkspaceError("Choose a project folder first.")

        try:
            resolved = Path(root).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise ProjectWorkspaceError(f"Could not resolve project folder: {error}") from error

        if not resolved.is_dir():
            raise ProjectWorkspaceError("The selected project path is not a folder.")
        if resolved.parent == resolved:
            raise ProjectWorkspaceError("Select a project folder, not a drive root.")
        if self._is_protected(resolved):
            raise ProjectWorkspaceError(
                "Refusing to use a protected system directory as a workspace."
            )

        self.root = resolved
        try:
            self.user_profile_workspace = resolved == Path.home().expanduser().resolve(strict=False)
        except (OSError, RuntimeError):
            self.user_profile_workspace = False

    @property
    def allowed_extensions(self):
        return SOURCE_EXTENSIONS | TEXT_READ_EXTENSIONS | OFFICE_EXTENSIONS | IMAGE_EXTENSIONS

    @staticmethod
    def _is_protected(path):
        protected_roots = (
            os.environ.get("WINDIR", "C:\\Windows"),
            os.environ.get("PROGRAMFILES", "C:\\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)"),
            os.environ.get("PROGRAMDATA", "C:\\ProgramData"),
        )
        for root in protected_roots:
            try:
                protected = Path(root).expanduser().resolve()
                path.relative_to(protected)
                return True
            except (OSError, RuntimeError, ValueError):
                continue
        return False

    @staticmethod
    def _is_sensitive(path):
        name = path.name.casefold()
        return (
            name in SENSITIVE_NAMES
            or name.startswith(".env.")
            or name.endswith((".pem", ".p12", ".pfx", ".key", ".kdbx", ".ppk", ".ovpn"))
            or any(k in name for k in ("credential", "secret", "password", "token"))
        )

    def _is_excluded_relative_path(self, relative_path):
        for part in relative_path.parts:
            low = part.casefold()
            if low in EXCLUDED_DIRECTORIES or low.startswith(".advancedai"):
                return True
            if self.user_profile_workspace and part.startswith("."):
                return True
            if self._is_sensitive(Path(part)):
                return True
        return False

    def _contains_link(self, path):
        relative = path.relative_to(self.root)
        current = self.root
        for part in relative.parts:
            current = current / part
            is_junction = getattr(current, "is_junction", None)
            if current.is_symlink() or (callable(is_junction) and is_junction()):
                return True
        return False

    def _eligible_files(self):
        files = []
        for current, directories, names in os.walk(self.root, followlinks=False):
            directories[:] = sorted(
                (d for d in directories if d.casefold() not in CONTEXT_EXCLUDED_DIRECTORIES),
                key=str.casefold,
            )
            for name in sorted(names, key=str.casefold):
                path = Path(current) / name
                try:
                    if path.is_file():
                        files.append(path)
                except OSError:
                    continue
        return files

    def list_readable_files(self, search=""):
        query = str(search or "").strip().casefold()
        results = []
        for current, directories, names in os.walk(self.root, followlinks=False):
            current_path = Path(current)
            directories[:] = [
                d for d in sorted(directories, key=str.casefold)
                if d.casefold() not in EXCLUDED_DIRECTORIES
                and not d.casefold().startswith(".advancedai")
            ]
            for name in sorted(names, key=str.casefold):
                path = current_path / name
                relative = path.relative_to(self.root)
                try:
                    if not path.is_file():
                        continue
                    size = path.stat().st_size
                except (OSError, RuntimeError, ValueError):
                    continue
                relative_text = relative.as_posix()
                if query and query not in relative_text.casefold():
                    continue
                if size < 1024:
                    size_text = f"{size} B"
                elif size < 1024 ** 2:
                    size_text = f"{size / 1024:.1f} KB"
                else:
                    size_text = f"{size / (1024 ** 2):.1f} MB"
                results.append({
                    "name": name,
                    "path": relative_text,
                    "extension": path.suffix.upper().lstrip("."),
                    "size": size,
                    "sizeText": size_text,
                    "overReadLimit": size > MAX_DIRECT_READ_BYTES,
                })
        return results

    def search_readable_files(self, query, entries=None, should_cancel=None):
        needle = str(query or "").strip().casefold()
        if not needle:
            return entries if entries is not None else self.list_readable_files(), 0, False

        files = entries if entries is not None else self.list_readable_files()
        matches = []
        scanned_files = 0
        incomplete = False

        for entry in files:
            if should_cancel is not None and should_cancel():
                break
            path_text = entry["path"]
            if needle in path_text.casefold():
                match = dict(entry)
                match["matchType"] = "Name"
                matches.append(match)
                continue
            size = entry["size"]
            if size > MAX_FILE_SEARCH_FILE_BYTES:
                incomplete = True
                continue
            scanned_files += 1
            try:
                candidate = self.root / Path(path_text)
                resolved = candidate.resolve(strict=True)
                resolved.relative_to(self.root)
                if not resolved.is_file():
                    incomplete = True
                    continue
                content, _ = _read_text_with_cancel(
                    resolved,
                    MAX_FILE_SEARCH_FILE_BYTES,
                    should_cancel,
                )
            except (ValueError, OSError, RuntimeError, UnicodeError, InterruptedError):
                incomplete = True
                continue
            if needle in content.casefold():
                match = dict(entry)
                match["matchType"] = "Contents"
                matches.append(match)

        return matches, scanned_files, incomplete

    def project_context(self, request, include_readable_inventory=False):
        if include_readable_inventory:
            entries = self.list_readable_files()
            relative_paths = [entry["path"] for entry in entries]
            files = [
                self.root / Path(entry["path"])
                for entry in entries
                if (self.root / Path(entry["path"])).is_file()
                and not any(
                    part.casefold() in CONTEXT_EXCLUDED_DIRECTORIES
                    for part in Path(entry["path"]).parts
                )
            ]
            file_list_truncated = False
            returned_paths = relative_paths
            source_file_count = len(entries)
        else:
            files = self._eligible_files()
            relative_paths = [p.relative_to(self.root).as_posix() for p in files]
            file_list_truncated = len(relative_paths) > 300
            returned_paths = relative_paths[:300]
            source_file_count = len(files)

        terms = {
            term.casefold()
            for term in re.findall(r"[A-Za-z0-9_]{3,}", request)
            if term.casefold() not in {
                "the", "and", "for", "with", "please", "change", "fix",
                "edit", "into", "from", "this", "that", "project", "code",
            }
        }

        def score(path):
            relative = path.relative_to(self.root).as_posix()
            name = path.name.casefold()
            extension = path.suffix.casefold()
            relevance = sum(term in relative.casefold() for term in terms)
            preferred = 2 if name in CONTEXT_PREFERRED_NAMES else 0
            text_file = 1 if extension in TEXT_READ_EXTENSIONS else 0
            source_file = 1 if extension in SOURCE_EXTENSIONS else 0
            return relevance, preferred, source_file, text_file

        selected = sorted(
            files,
            key=lambda p: (
                tuple(-v for v in score(p)),
                len(p.relative_to(self.root).parts),
                str(p).casefold(),
            ),
        )
        snippets = []
        used_chars = 0
        per_file_cap = MAX_CONTEXT_CHARS // max(1, MAX_CONTEXT_FILES)
        for path in selected:
            if len(snippets) >= MAX_CONTEXT_FILES or used_chars >= MAX_CONTEXT_CHARS:
                break
            try:
                resolved = path.resolve(strict=True)
                resolved.relative_to(self.root)
                if not resolved.is_file():
                    continue
                content = self._extract_file_content(resolved)
            except (OSError, UnicodeError, RuntimeError, ValueError, ImportError, ProjectWorkspaceError):
                continue
            remaining = min(per_file_cap, MAX_CONTEXT_CHARS - used_chars)
            content = content[:remaining]
            if not content:
                continue
            relative = resolved.relative_to(self.root).as_posix()
            snippets.append({"path": relative, "content": content})
            used_chars += len(content)

        return {
            "root": str(self.root),
            "files": returned_paths,
            "file_list_truncated": file_list_truncated,
            "source_file_count": source_file_count,
            "source": snippets,
        }

    def read_file(self, relative_path):
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise ProjectWorkspaceError("Specify a file path inside the selected workspace.")
        candidate = Path(relative_path.strip())
        if candidate.is_absolute():
            try:
                candidate = Path(os.path.abspath(candidate)).relative_to(self.root)
            except ValueError as error:
                raise ProjectWorkspaceError("The file must be inside the selected workspace.") from error
        if (candidate.is_absolute() or candidate.drive
                or any(part in {"..", ""} for part in candidate.parts)):
            raise ProjectWorkspaceError("The path is outside the selected workspace.")

        path = self.root / candidate
        if self._contains_link(path):
            raise ProjectWorkspaceError("Linked files are not readable from the workspace.")
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(self.root)
            if not resolved.is_file():
                raise ProjectWorkspaceError("The selected path is not a file.")
            if resolved.stat().st_size > MAX_DIRECT_READ_BYTES:
                raise ProjectWorkspaceError(
                    f"The file is larger than the {MAX_DIRECT_READ_BYTES // (1024 * 1024)} MB read limit."
                )
            content = self._extract_file_content(resolved)
        except ProjectWorkspaceError:
            raise
        except (OSError, UnicodeError, RuntimeError, ValueError) as error:
            raise ProjectWorkspaceError(f"Could not read the selected file: {error}") from error
        if not content:
            return ""
        if len(content) > MAX_DIRECT_READ_CHARS:
            return content[:MAX_DIRECT_READ_CHARS] + (
                f"\n[Content truncated at {MAX_DIRECT_READ_CHARS:,} characters.]"
            )
        return content

    def is_editable_file(self, relative_path):
        if not isinstance(relative_path, str) or not relative_path.strip():
            return False
        candidate = Path(relative_path.strip())
        if (candidate.is_absolute() or candidate.drive
                or any(part in {"..", ""} for part in candidate.parts)
                or candidate.suffix.casefold() not in self.allowed_extensions
                or candidate.suffix.casefold() not in TEXT_READ_EXTENSIONS
                or self._is_excluded_relative_path(candidate)):
            return False
        path = self.root / candidate
        try:
            if self._contains_link(path):
                return False
            resolved = path.resolve(strict=True)
            resolved.relative_to(self.root)
            return resolved.is_file() and resolved.stat().st_size <= MAX_EDITOR_FILE_BYTES
        except (OSError, RuntimeError, ValueError):
            return False

    def read_editable_file(self, relative_path):
        if not self.is_editable_file(relative_path):
            raise ProjectWorkspaceError("This file type or path is not available for direct editing.")
        candidate = Path(relative_path.strip())
        try:
            resolved = (self.root / candidate).resolve(strict=True)
            resolved.relative_to(self.root)
            if resolved.stat().st_size > MAX_EDITOR_CHARS:
                raise ProjectWorkspaceError(
                    f"Direct editing is limited to {MAX_EDITOR_CHARS:,} characters."
                )
            content = read_text_preserving_newlines(resolved, MAX_EDITOR_FILE_BYTES)
        except ProjectWorkspaceError:
            raise
        except (OSError, RuntimeError, UnicodeError, ValueError) as error:
            raise ProjectWorkspaceError(f"Could not load the file for editing: {error}") from error
        if len(content) > MAX_EDITOR_CHARS:
            raise ProjectWorkspaceError(
                f"Direct editing is limited to {MAX_EDITOR_CHARS:,} characters."
            )
        return content

    def replace_text_file(self, relative_path, expected_content, new_content):
        if not isinstance(expected_content, str) or not isinstance(new_content, str):
            raise ProjectWorkspaceError("File contents must be text.")
        if max(len(expected_content), len(new_content)) > MAX_EDITOR_CHARS:
            raise ProjectWorkspaceError(
                f"Edited content exceeds the {MAX_EDITOR_CHARS:,}-character limit."
            )
        if not self.is_editable_file(relative_path):
            raise ProjectWorkspaceError("This file type or path is not allowed for direct editing.")

        candidate = Path(relative_path.strip())
        path = self.root / candidate
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(self.root)
            current = read_text_preserving_newlines(resolved, MAX_EDITOR_FILE_BYTES)
            normalize = lambda v: v.replace("\r\n", "\n").replace("\r", "\n")
            if current != expected_content and normalize(current) != normalize(expected_content):
                raise ProjectWorkspaceError(
                    "The file changed after it was opened. Refresh it before saving."
                )
            normalized_new = normalize(new_content)
            normalized_current = normalize(current)
            if normalized_current == normalized_new:
                return relative_path
            if "\r\n" in current:
                new_content = normalized_new.replace("\n", "\r\n")
            elif "\r" in current and "\n" not in current:
                new_content = normalized_new.replace("\n", "\r")
            else:
                new_content = normalized_new

            mode = resolved.stat().st_mode
            temporary_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", newline="",
                    dir=resolved.parent, prefix=f".{resolved.name}.",
                    suffix=".sentinel-tmp", delete=False,
                ) as temporary:
                    temporary.write(new_content)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                    temporary_path = Path(temporary.name)
                os.chmod(temporary_path, mode)
                os.replace(temporary_path, resolved)
            finally:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)
        except ProjectWorkspaceError:
            raise
        except (OSError, RuntimeError, UnicodeError, ValueError) as error:
            raise ProjectWorkspaceError(f"Could not save the edited file: {error}") from error
        return relative_path

    @staticmethod
    def _extract_file_content(path):
        extension = path.suffix.casefold()
        if extension in TEXT_READ_EXTENSIONS:
            return read_text_preserving_newlines(path, MAX_DIRECT_READ_BYTES)

        if extension == ".pdf":
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
            try:
                reader = PdfReader(str(path))
            except (OSError, ValueError, PdfReadError) as error:
                raise ProjectWorkspaceError(f"Could not parse PDF: {error}") from error
            if reader.is_encrypted:
                raise ProjectWorkspaceError("Encrypted PDF files cannot be read.")
            return "\n\n".join(
                f"Page {i}: {page.extract_text() or ''}"
                for i, page in enumerate(reader.pages, start=1)
            )

        if extension == ".docx":
            from docx import Document
            from docx.opc.exceptions import PackageNotFoundError
            try:
                document = Document(str(path))
            except (BadZipFile, OSError, ValueError, PackageNotFoundError) as error:
                raise ProjectWorkspaceError(f"Could not parse DOCX file: {error}") from error
            parts = [p.text for p in document.paragraphs]
            for table in document.tables:
                parts.extend(" | ".join(c.text for c in row.cells) for row in table.rows)
            return "\n".join(p for p in parts if p)

        if extension == ".xlsx":
            from openpyxl import load_workbook
            from openpyxl.utils.exceptions import InvalidFileException
            try:
                workbook = load_workbook(path, read_only=True, data_only=True)
            except (BadZipFile, OSError, ValueError, InvalidFileException) as error:
                raise ProjectWorkspaceError(f"Could not parse XLSX file: {error}") from error
            try:
                parts = []
                for sheet in workbook.worksheets:
                    parts.append(f"Sheet: {sheet.title}")
                    for row in sheet.iter_rows(values_only=True):
                        cells = [str(v) for v in row if v is not None]
                        if cells:
                            parts.append(" | ".join(cells))
                return "\n".join(parts)
            finally:
                workbook.close()

        if extension == ".pptx":
            from pptx import Presentation
            from pptx.exc import PackageNotFoundError
            try:
                presentation = Presentation(str(path))
            except (BadZipFile, OSError, ValueError, PackageNotFoundError) as error:
                raise ProjectWorkspaceError(f"Could not parse PPTX file: {error}") from error
            parts = []
            for i, slide in enumerate(presentation.slides, start=1):
                parts.append(f"Slide {i}")
                parts.extend(
                    s.text for s in slide.shapes
                    if getattr(s, "has_text_frame", False) and s.text.strip()
                )
            return "\n".join(parts)

        if extension in IMAGE_EXTENSIONS:
            from PIL import Image
            from computer.ocr import OcrError, extract_text
            try:
                with Image.open(path) as image:
                    return extract_text(image)
            except OcrError as error:
                raise ProjectWorkspaceError(f"Could not read text from image: {error}") from error

        try:
            data = path.read_bytes()
        except OSError as error:
            raise ProjectWorkspaceError(f"Could not read the file: {error}") from error
        try:
            text = _decode_text_bytes(data)
            if text and "\x00" not in text:
                return text
        except (UnicodeDecodeError, UnicodeError):
            pass

        # Cap binary base64 at 1 MB to avoid blowing up the prompt.
        BINARY_B64_CAP = 1024 * 1024
        if len(data) > BINARY_B64_CAP:
            import base64
            return (
                f"[Binary file truncated at {BINARY_B64_CAP:,} bytes; "
                f"original size {len(data):,} bytes]\n"
                + base64.b64encode(data[:BINARY_B64_CAP]).decode("ascii")
            )
        import base64
        return "[Binary file content encoded in Base64]\n" + base64.b64encode(data).decode("ascii")

    def validate_changes(self, changes):
        if not isinstance(changes, list) or not changes:
            raise ProjectWorkspaceError("The coding agent did not propose any file changes.")
        if len(changes) > MAX_CHANGES:
            raise ProjectWorkspaceError(f"The proposed change touches more than {MAX_CHANGES} files.")

        validated = []
        total_chars = 0
        seen = set()
        for change in changes:
            if not isinstance(change, dict):
                raise ProjectWorkspaceError("A proposed file change is malformed.")
            relative = change.get("path")
            old_text = change.get("old_text")
            new_text = change.get("new_text")
            if not all(isinstance(v, str) for v in (relative, old_text, new_text)):
                raise ProjectWorkspaceError("File changes need text path, old_text, and new_text fields.")
            relative = relative.strip()
            candidate = Path(relative)
            if (not relative or candidate.is_absolute() or candidate.drive
                    or any(part in {"..", ""} for part in candidate.parts)
                    or candidate.suffix.casefold() not in self.allowed_extensions
                    or self._is_excluded_relative_path(candidate)):
                raise ProjectWorkspaceError(f"Unsafe or unsupported project path: {relative}")
            path = self.root / candidate
            try:
                resolved = path.resolve()
                resolved.relative_to(self.root)
            except (OSError, RuntimeError, ValueError) as error:
                raise ProjectWorkspaceError(f"Proposed path escapes the selected project: {relative}") from error
            if self._contains_link(path):
                raise ProjectWorkspaceError(f"Editing this sensitive or linked file is not allowed: {relative}")

            key = str(resolved).casefold()
            if key in seen:
                raise ProjectWorkspaceError(f"The same file was proposed more than once: {relative}")
            seen.add(key)

            if old_text:
                if not path.is_file():
                    raise ProjectWorkspaceError(f"The source file does not exist: {relative}")
                try:
                    current = read_text_preserving_newlines(path)
                except (OSError, UnicodeError) as error:
                    raise ProjectWorkspaceError(f"Could not read {relative}: {error}") from error
                if current.count(old_text) != 1:
                    raise ProjectWorkspaceError(f"Expected text in {relative} must match exactly once.")
            elif path.exists():
                raise ProjectWorkspaceError(f"Cannot create {relative} because that file already exists.")
            elif not new_text:
                raise ProjectWorkspaceError(f"Cannot create an empty file: {relative}")
            if old_text == new_text:
                raise ProjectWorkspaceError(f"The proposed change does not modify {relative}.")

            total_chars += len(old_text) + len(new_text)
            validated.append({"path": relative, "old_text": old_text, "new_text": new_text})

        if total_chars > MAX_CHANGE_CHARS:
            raise ProjectWorkspaceError("The proposed change is too large to apply safely.")
        return validated

    def apply_changes(self, changes):
        validated = self.validate_changes(changes)
        originals = {}
        updates = []
        for change in validated:
            path = self.root / change["path"]
            if path.exists():
                originals[path] = read_text_preserving_newlines(path)
                content = originals[path]
                updates.append((path, content.replace(change["old_text"], change["new_text"], 1)))
            else:
                originals[path] = None
                updates.append((path, change["new_text"]))

        written = []
        temp_paths = []
        try:
            for path, content in updates:
                path.parent.mkdir(parents=True, exist_ok=True)
                mode = path.stat().st_mode if path.exists() else None
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", newline="",
                    dir=path.parent, prefix=f".{path.name}.",
                    suffix=".advancedai-tmp", delete=False,
                ) as temporary:
                    temporary.write(content)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                    temporary_path = Path(temporary.name)
                temp_paths.append(temporary_path)
                if mode is not None:
                    os.chmod(temporary_path, mode)
                os.replace(temporary_path, path)
                written.append(path)
        except OSError as error:
            for path in reversed(written):
                original = originals[path]
                if original is None:
                    path.unlink(missing_ok=True)
                else:
                    with path.open("w", encoding="utf-8", newline="") as target:
                        target.write(original)
            raise ProjectWorkspaceError(f"Could not apply the complete change: {error}") from error
        finally:
            for tmp in temp_paths:
                tmp.unlink(missing_ok=True)

        return [change["path"] for change in validated]

    def test_command(self):
        if self.user_profile_workspace:
            return None
        package_file = self.root / "package.json"
        if package_file.is_file():
            try:
                package = json.loads(package_file.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                package = {}
            scripts = package.get("scripts", {}) if isinstance(package, dict) else {}
            if isinstance(scripts, dict) and isinstance(scripts.get("test"), str):
                return ["npm", "test"]
        if (self.root / "Cargo.toml").is_file():
            return ["cargo", "test"]
        if (self.root / "go.mod").is_file():
            return ["go", "test", "./..."]
        if list(self.root.glob("*.sln")) or list(self.root.glob("*.csproj")):
            return ["dotnet", "test"]
        if ((self.root / "pytest.ini").exists()
                or (self.root / "tox.ini").exists()
                or any(self.root.glob("test_*.py"))
                or (self.root / "tests").is_dir()):
            venv_python = self.root / ".venv" / "Scripts" / "python.exe"
            if not venv_python.is_file():
                venv_python = self.root / "venv" / "Scripts" / "python.exe"
            python = str(venv_python) if venv_python.is_file() else sys.executable
            return [python, "-m", "pytest", "-q"]
        return None

    def run_tests(self, command):
        expected = self.test_command()
        if expected is None or not isinstance(command, list) or command != expected:
            raise ProjectWorkspaceError(
                "Only the selected project's recognized test command can be run."
            )
        try:
            result = subprocess.run(
                command, cwd=self.root, capture_output=True, text=True,
                timeout=MAX_TEST_SECONDS, shell=False, check=False,
            )
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout or ""
            stderr = error.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            return {
                "success": False,
                "message": f"Tests exceeded the {MAX_TEST_SECONDS}-second time limit.\n"
                           + (stdout + stderr)[-10_000:],
            }
        except OSError as error:
            raise ProjectWorkspaceError(f"Could not start the recognized test command: {error}") from error
        output = (result.stdout or "") + (result.stderr or "")
        return {
            "success": result.returncode == 0,
            "message": f"Test command exited with code {result.returncode}.\n" + output[-10_000:],
        }