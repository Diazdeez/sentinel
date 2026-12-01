import os
import psutil
import re
import shutil

from pathlib import Path

from security.windows_health import get_windows_security_status


class WindowsControl:

    def __init__(self):

        self.app_cache = {}

        self.start_menu_paths = [
            Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
            / "Microsoft/Windows/Start Menu/Programs",

            Path(os.environ.get("APPDATA", ""))
            / "Microsoft/Windows/Start Menu/Programs"
        ]

        self.protected_paths = [
            Path(os.environ.get("WINDIR", "C:/Windows")),
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files")),
            Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")),
            Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")),
        ]

        self.excluded_search_directories = {
            "venv",
            ".venv",
            "__pycache__",
            ".git",
            "node_modules",
            "$recycle.bin",
            "system volume information",
            "windows",
            "program files",
            "program files (x86)",
        }

    @staticmethod
    def common_folder_paths():
        folders = {
            "downloads": Path.home() / "Downloads",
            "documents": Path.home() / "Documents",
            "desktop": Path.home() / "Desktop",
            "pictures": Path.home() / "Pictures",
            "music": Path.home() / "Music",
            "videos": Path.home() / "Videos",
        }

        if os.name == "nt":
            import winreg

            registry_names = {
                "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
                "documents": "Personal",
                "desktop": "Desktop",
                "pictures": "My Pictures",
                "music": "My Music",
                "videos": "My Video",
            }
            registry_path = (
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            )
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, registry_path) as key:
                    for name, value_name in registry_names.items():
                        try:
                            value, _ = winreg.QueryValueEx(key, value_name)
                        except OSError:
                            continue
                        expanded = os.path.expandvars(value)
                        if expanded:
                            folders[name] = Path(expanded)
            except OSError:
                pass

        return folders

    def _search_roots(self, location=None):
        if location:
            root = self.validate_path(location)
            if not root.is_dir():
                raise NotADirectoryError(f"Search location is not a folder: {root}")
            return [root]

        roots = []
        seen = set()
        for partition in psutil.disk_partitions(all=False):
            if "cdrom" in partition.opts.lower():
                continue
            mount = Path(partition.mountpoint)
            key = str(mount).casefold()
            if mount.is_dir() and key not in seen:
                roots.append(mount)
                seen.add(key)

        if not roots:
            roots.append(Path.home())
        return roots

    def find_items(
        self,
        search_name,
        location=None,
        item_type="both",
        exact_match=False,
        max_results=50,
        extension=None,
    ):
        if not isinstance(max_results, int) or not 1 <= max_results <= 200:
            return "Maximum results must be between 1 and 200."
        if item_type not in {"file", "folder", "both"}:
            return "Item type must be file, folder, or both."
        if not isinstance(search_name, str) or not search_name.strip():
            return "Provide a filename or folder name to search for."
        if extension is not None and not isinstance(extension, str):
            return "File extension must be text."
        extension = (extension or "").strip().casefold()
        if extension and not extension.startswith("."):
            extension = "." + extension
        if extension and item_type == "folder":
            return "A file extension cannot be used for a folder search."

        name = search_name.strip().casefold()
        results = []

        try:
            roots = self._search_roots(location)
            for root in roots:
                for current, dirs, files in os.walk(root, onerror=lambda _: None):
                    dirs[:] = sorted(
                        (
                            directory for directory in dirs
                            if directory.casefold() not in self.excluded_search_directories
                            and not directory.startswith("$")
                        ),
                        key=str.casefold,
                    )

                    if item_type in {"folder", "both"}:
                        for directory in dirs:
                            matches = directory.casefold() == name if exact_match else name in directory.casefold()
                            if matches:
                                results.append(str(Path(current) / directory))
                                if len(results) >= max_results:
                                    return results

                    if item_type in {"file", "both"}:
                        for filename in sorted(files, key=str.casefold):
                            matches = filename.casefold() == name if exact_match else name in filename.casefold()
                            matches = matches and (
                                not extension
                                or Path(filename).suffix.casefold() == extension
                            )
                            if matches:
                                results.append(str(Path(current) / filename))
                                if len(results) >= max_results:
                                    return results

        except (OSError, ValueError) as error:
            return f"Search failed: {error}"

        return results

    def open_target(self, name):
        target_name = name.strip().strip('"')
        normalized = target_name.casefold()
        normalized = re.sub(r"\s+(folder|directory)$", "", normalized).strip()
        normalized = re.sub(r"^my\s+", "", normalized)

        common_folders = self.common_folder_paths()
        folder = common_folders.get(normalized)
        if folder and folder.exists():
            return self.open_path(str(folder))

        candidate = Path(target_name).expanduser()
        if candidate.exists():
            return self.open_path(str(candidate))

        app_result = self.open_app(target_name)
        if not app_result.startswith("I couldn't find"):
            return app_result

        matches = self.find_items(
            target_name,
            item_type="both",
            exact_match=False,
            max_results=10,
        )
        if isinstance(matches, str):
            return matches
        if len(matches) == 1:
            return self.open_path(matches[0])
        if len(matches) > 1:
            return "Several files or folders match:\n" + "\n".join(matches[:10])

        return app_result

    # ======================================
    # PATH VALIDATION
    # ======================================

    def validate_path(self, path):

        target = Path(path).expanduser().resolve()

        if not target.exists():
            raise FileNotFoundError(f"Path does not exist: {target}")

        return target

    def is_protected(self, path):

        target = Path(path).resolve()

        for protected in self.protected_paths:

            protected = protected.resolve()

            if target == protected or protected in target.parents:
                return True

        return False

    # ======================================
    # DISCOVER INSTALLED APPLICATIONS
    # ======================================

    def discover_apps(self):

        if self.app_cache:
            return self.app_cache

        discovered = {}

        for folder in self.start_menu_paths:

            if not folder.exists():
                continue

            try:

                for shortcut in folder.rglob("*.lnk"):

                    name = shortcut.stem.lower().strip()

                    if name:
                        discovered[name] = shortcut

            except PermissionError:
                continue

        self.app_cache = discovered

        return discovered

    # ======================================
    # FIND APPLICATION
    # ======================================

    def find_app(self, name):

        name = name.lower().strip()

        apps = self.discover_apps()

        if name in apps:
            return apps[name]

        matches = [
            app for app in apps
            if name in app
        ]

        if len(matches) == 1:
            return apps[matches[0]]

        if len(matches) > 1:
            return {"multiple": matches}

        executable = shutil.which(name)

        if executable:
            return Path(executable)

        if not name.endswith(".exe"):

            executable = shutil.which(name + ".exe")

            if executable:
                return Path(executable)

        return None

    # ======================================
    # OPEN APPLICATION
    # ======================================

    def open_app(self, name):

        name = name.strip()

        target = self.find_app(name)

        if target is None:

            return f"I couldn't find '{name}'. Check that it is installed."

        if isinstance(target, dict):

            matches = "\n".join(target["multiple"][:10])

            return (
                f"Several applications match '{name}':\n"
                f"{matches}\nPlease specify which one."
            )

        try:

            os.startfile(str(target))

            return f"Opening {name}."

        except Exception as error:

            return f"Could not open {name}: {error}"

    # ======================================
    # LIST INSTALLED APPLICATIONS
    # ======================================

    def installed_apps(self):

        return sorted(self.discover_apps().keys())

    # ======================================
    # SYSTEM STATUS
    # ======================================

    def system_status(self):
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("C:\\")
        return {
            "cpu_usage": psutil.cpu_percent(interval=1),
            "ram_usage": memory.percent,
            "ram_available_gb": round(memory.available / (1024 ** 3), 2),
            "running_processes": len(psutil.pids()),
            "disk_usage": disk.percent,
            "disk_free_gb": round(disk.free / (1024 ** 3), 2),
            "boot_time": psutil.boot_time(),
        }

    def security_status(self):
        return get_windows_security_status()

    # ======================================
    # RUNNING APPLICATIONS
    # ======================================

    def running_apps(self):

        applications = []

        for process in psutil.process_iter(["name"]):

            try:

                name = process.info["name"]

                if name:
                    applications.append(name)

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied
            ):
                continue

        return sorted(set(applications))

    # ======================================
    # OPEN FILE OR FOLDER
    # ======================================

    def open_path(self, path):

        try:

            target = self.validate_path(path)

            os.startfile(str(target))

            return f"Opening {target}"

        except Exception as error:

            return f"Could not open path: {error}"

    # ======================================
    # LIST FOLDER CONTENTS
    # ======================================

    def list_directory(self, path):

        try:

            folder = self.validate_path(path)

            if not folder.is_dir():
                return "The specified path is not a folder."

            items = []

            for item in sorted(
                folder.iterdir(),
                key=lambda x: (not x.is_dir(), x.name.lower())
            ):

                item_type = "FOLDER" if item.is_dir() else "FILE"

                items.append({
                    "name": item.name,
                    "type": item_type,
                    "path": str(item),
                    "size": item.stat().st_size if item.is_file() else None
                })

            return items

        except Exception as error:

            return f"Could not list folder: {error}"

    # ======================================
    # SEARCH FOR FILES
    # ======================================

    def find_files(
        self,
        search_name="",
        location=None,
        extension=None,
        max_results=50
    ):
        if not isinstance(max_results, int) or not 1 <= max_results <= 200:
            return "Maximum results must be between 1 and 200."
        if not isinstance(search_name, str):
            return "Search name must be text."
        if extension is not None and not isinstance(extension, str):
            return "File extension must be text."

        search_name = search_name.strip()
        extension = (extension or "").strip().lower()
        if extension and not extension.startswith("."):
            extension = "." + extension
        if not search_name and not extension:
            return "Provide a filename or file extension to search for."

        if search_name:
            return self.find_items(
                search_name,
                location=location,
                item_type="file",
                max_results=max_results,
                extension=extension,
            )

        try:
            results = []
            for root in self._search_roots(location):
                for current, dirs, files in os.walk(root, onerror=lambda _: None):
                    dirs[:] = sorted(
                        (
                            directory for directory in dirs
                            if directory.casefold() not in self.excluded_search_directories
                            and not directory.startswith("$")
                        ),
                        key=str.casefold,
                    )
                    for filename in files:
                        if Path(filename).suffix.lower() == extension:
                            results.append(str(Path(current) / filename))
                            if len(results) >= max_results:
                                return results
            return results
        except (OSError, ValueError) as error:
            return f"Search failed: {error}"

    def find_folders(self, search_name, location=None, max_results=50):
        return self.find_items(
            search_name,
            location=location,
            item_type="folder",
            max_results=max_results,
        )

    # ======================================
    # CREATE FOLDER
    # ======================================

    def create_folder(self, path):

        try:

            target = Path(path).expanduser().resolve()

            if self.is_protected(target):
                return "Creating folders in protected system locations is not permitted."

            if target.exists():
                return "A file or folder with that name already exists."

            if not target.parent.is_dir():
                return "The parent folder does not exist."

            target.mkdir()

            return f"Folder created: {target}"

        except Exception as error:

            return f"Could not create folder: {error}"

    # ======================================
    # CREATE TEXT FILE
    # ======================================

    def create_file(self, path, content=""):

        try:

            target = Path(path).expanduser().resolve()

            if self.is_protected(target):
                return "Creating files in protected system locations is not permitted."

            if target.exists():
                return "A file or folder with that name already exists."

            if not target.parent.is_dir():
                return "The parent folder does not exist."

            with target.open("x", encoding="utf-8") as file:
                file.write(content)

            return f"File created: {target}"

        except Exception as error:

            return f"Could not create file: {error}"

    # ======================================
    # COPY FILE OR FOLDER
    # ======================================

    def copy_path(self, source, destination):

        try:

            src = self.validate_path(source)

            dest = Path(destination).expanduser().resolve()

            if self.is_protected(dest):
                return "Copying into protected system folders is not permitted."

            if not dest.parent.is_dir():
                return "Destination parent folder does not exist."

            if dest.exists():
                return "Destination already exists. Nothing was overwritten."

            if src.is_dir() and (
                dest == src or src in dest.parents
            ):
                return "Cannot copy a folder into itself."

            if src.is_dir():
                shutil.copytree(src, dest)

            else:
                created_destination = False
                try:
                    with src.open("rb") as source_file:
                        with dest.open("xb") as destination_file:
                            created_destination = True
                            shutil.copyfileobj(source_file, destination_file)
                    shutil.copystat(src, dest)
                except Exception:
                    if created_destination and dest.is_file():
                        dest.unlink()
                    raise

            return f"Copied successfully to: {dest}"

        except Exception as error:

            return f"Copy failed: {error}"

    # ======================================
    # MOVE FILE OR FOLDER
    # ======================================

    def move_path(self, source, destination):

        try:

            src = self.validate_path(source)

            dest = Path(destination).expanduser().resolve()

            if self.is_protected(src) or self.is_protected(dest):
                return "Moving protected system files is not permitted."

            if not dest.parent.is_dir():
                return "Destination parent folder does not exist."

            if dest.exists():
                return "Destination already exists. Nothing was overwritten."

            if src.is_dir() and (
                dest == src or src in dest.parents
            ):
                return "Cannot move a folder into itself."

            shutil.move(str(src), str(dest))

            return f"Moved successfully to: {dest}"

        except Exception as error:

            return f"Move failed: {error}"

    # ======================================
    # RENAME FILE OR FOLDER
    # ======================================

    def rename_path(self, source, new_name):

        try:

            src = self.validate_path(source)

            if self.is_protected(src):
                return "Renaming protected system files is not permitted."

            new_name = new_name.strip()

            if (
                not new_name
                or new_name in (".", "..")
                or Path(new_name).name != new_name
                or "/" in new_name
                or "\\" in new_name
            ):
                return "Invalid new name."

            destination = src.with_name(new_name)

            if destination.exists():
                return "A file or folder with that name already exists."

            src.rename(destination)

            return f"Renamed successfully: {destination}"

        except Exception as error:

            return f"Rename failed: {error}"

    # ======================================
    # DELETE FILE OR FOLDER
    # ======================================

    def delete_path(self, path, confirmed=False):

        if not confirmed:
            return "APPROVAL REQUIRED: Confirm deletion before proceeding."

        try:

            target = self.validate_path(path)

            if self.is_protected(target):
                return "Deleting protected system files is not permitted."

            if target.is_dir():
                shutil.rmtree(target)

            else:
                target.unlink()

            return f"Deleted successfully: {target}"

        except Exception as error:

            return f"Deletion failed: {error}"

    def validate_recycle_bin_folder(self, path):
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            raise ValueError(
                "Use an absolute folder path or specify a named folder location."
            )
        if candidate.is_symlink():
            raise ValueError("Symbolic links and junctions are not deleted.")
        is_junction = getattr(candidate, "is_junction", None)
        if callable(is_junction) and is_junction():
            raise ValueError("Symbolic links and junctions are not deleted.")

        target = candidate.resolve(strict=True)
        if not target.is_dir():
            raise NotADirectoryError(f"The specified path is not a folder: {target}")
        if self.is_protected(target):
            raise ValueError("Deleting protected system folders is not permitted.")
        if target == Path(target.anchor) or target == Path.home().resolve():
            raise ValueError("Deleting a drive root or user profile is not permitted.")
        for common_folder in self.common_folder_paths().values():
            try:
                if target == Path(common_folder).expanduser().resolve():
                    raise ValueError(
                        "Deleting a standard user folder itself is not permitted."
                    )
            except OSError:
                continue
        return target

    def move_folder_to_recycle_bin(self, path):
        try:
            target = self.validate_recycle_bin_folder(path)
            from send2trash import send2trash

            send2trash(str(target))
            return f"Moved folder to Recycle Bin: {target}"
        except Exception as error:
            return f"Could not move folder to Recycle Bin: {error}"


pc = WindowsControl()
