import ctypes
import ctypes.wintypes as wintypes
import datetime
import json
import os
import shutil
import zipfile
from pathlib import Path

import winreg
from send2trash import send2trash


class FileShellError(Exception):
    pass


shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

FILE_ATTRIBUTE_HIDDEN = 0x02
FILE_ATTRIBUTE_SYSTEM = 0x04
FILE_ATTRIBUTE_READONLY = 0x01
FILE_ATTRIBUTE_ARCHIVE = 0x20


class FileShell:

    def __init__(self):
        pass

    # ======================================
    # RECYCLE BIN
    # ==================================____

    def recycle_bin_list(self, limit=50):
        try:
            from winshell import recycle_bin
            items = []
            for item in recycle_bin():
                items.append({
                    "name": item.name,
                    "original_path": item.original_path(),
                    "recycle_path": item.filename,
                })
                if len(items) >= limit:
                    break
            return items
        except ImportError:
            return "winshell not installed. Install with: pip install winshell"
        except Exception as error:
            raise FileShellError(f"Could not list Recycle Bin: {error}")

    def recycle_bin_empty(self, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to empty the Recycle Bin."
        try:
            from winshell import recycle_bin
            recycle_bin().empty()
            return "Recycle Bin emptied."
        except ImportError:
            return "winshell not installed. Install with: pip install winshell"
        except Exception as error:
            raise FileShellError(f"Could not empty Recycle Bin: {error}")

    def recycle_bin_restore(self, name, confirmed=False):
        if not confirmed:
            return f"APPROVAL REQUIRED: Type YES to restore '{name}' from Recycle Bin."
        try:
            from winshell import recycle_bin
            for item in recycle_bin():
                if item.name == name:
                    item.restore()
                    return f"Restored {name} from Recycle Bin."
            return f"Item '{name}' not found in Recycle Bin."
        except ImportError:
            return "winshell not installed. Install with: pip install winshell"
        except Exception as error:
            raise FileShellError(f"Could not restore from Recycle Bin: {error}")

    # ======================================
    # FILE ATTRIBUTES
    # ==================================____

    def file_attributes(self, path):
        try:
            target = Path(path).expanduser().resolve()
            if not target.exists():
                return f"Path does not exist: {target}"
            attrs = kernel32.GetFileAttributesW(str(target))
            if attrs == -1:
                return f"Could not read attributes: {ctypes.get_last_error()}"
            flags = []
            if attrs & FILE_ATTRIBUTE_READONLY:
                flags.append("read-only")
            if attrs & FILE_ATTRIBUTE_HIDDEN:
                flags.append("hidden")
            if attrs & FILE_ATTRIBUTE_SYSTEM:
                flags.append("system")
            if attrs & FILE_ATTRIBUTE_ARCHIVE:
                flags.append("archive")
            return {
                "path": str(target),
                "attributes": flags,
                "raw": attrs,
            }
        except Exception as error:
            raise FileShellError(f"Could not read file attributes: {error}")

    def file_attributes_set(self, path, hidden=None, readonly=None, system=None, confirmed=False):
        if not confirmed:
            return "APPROVAL REQUIRED: Type YES to change file attributes."
        try:
            target = Path(path).expanduser().resolve()
            if not target.exists():
                return f"Path does not exist: {target}"
            attrs = kernel32.GetFileAttributesW(str(target))
            if attrs == -1:
                return f"Could not read attributes: {ctypes.get_last_error()}"
            if hidden is not None:
                attrs = attrs | FILE_ATTRIBUTE_HIDDEN if hidden else attrs & ~FILE_ATTRIBUTE_HIDDEN
            if readonly is not None:
                attrs = attrs | FILE_ATTRIBUTE_READONLY if readonly else attrs & ~FILE_ATTRIBUTE_READONLY
            if system is not None:
                attrs = attrs | FILE_ATTRIBUTE_SYSTEM if system else attrs & ~FILE_ATTRIBUTE_SYSTEM
            if not kernel32.SetFileAttributesW(str(target), attrs):
                return f"Could not set attributes: {ctypes.get_last_error()}"
            return f"Attributes updated for {target}"
        except Exception as error:
            raise FileShellError(f"Could not set file attributes: {error}")

    # ======================================
    # KNOWN FOLDERS / LIBRARIES
    # ==================================____

    _KNOWN_FOLDERS = {
        "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
        "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
        "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
        "pictures": "{33E28130-4E1E-4676-835A-98695FB8A4C3}",
        "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
        "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
    }

    def known_folder_path(self, folder_name):
        try:
            from comtypes import CLSCTX_ALL
            from comtypes.gen import Shell32
            folder_guid = self._KNOWN_FOLDERS.get(folder_name.casefold())
            if not folder_guid:
                return f"Unknown folder: {folder_name}. Known: {', '.join(self._KNOWN_FOLDERS)}"
            # Use SHGetKnownFolderPath via shell32 fallback to registry
            import winreg
            registry_names = {
                "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
                "documents": "Personal",
                "desktop": "Desktop",
                "pictures": "My Pictures",
                "music": "My Music",
                "videos": "My Video",
            }
            value_name = registry_names.get(folder_name.casefold())
            if value_name:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                    r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                    value, _ = winreg.QueryValueEx(key, value_name)
                return {"folder": folder_name, "path": os.path.expandvars(value)}
            return {"folder": folder_name, "path": None}
        except Exception as error:
            raise FileShellError(f"Could not resolve known folder: {error}")

    # ======================================
    # ZIP ARCHIVES
    # ==================================____

    def zip_create(self, source, destination):
        try:
            src = Path(source).expanduser().resolve()
            dst = Path(destination).expanduser().resolve()
            if not src.exists():
                return f"Source does not exist: {src}"
            dst.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zf:
                if src.is_dir():
                    for file in src.rglob("*"):
                        zf.write(file, file.relative_to(src))
                else:
                    zf.write(src, src.name)
            return f"Created archive: {dst}"
        except Exception as error:
            raise FileShellError(f"Could not create archive: {error}")

    def zip_extract(self, archive, destination):
        try:
            src = Path(archive).expanduser().resolve()
            dst = Path(destination).expanduser().resolve()
            if not src.exists():
                return f"Archive does not exist: {src}"
            dst.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(src, "r") as zf:
                zf.extractall(dst)
            return f"Extracted archive to: {dst}"
        except Exception as error:
            raise FileShellError(f"Could not extract archive: {error}")

    # ======================================
    # FOLDER WATCHER
    # ==================================____

    def watch_folder(self, path, duration_seconds=10):
        """Poll a folder for changes and return a summary of changes detected."""
        try:
            target = Path(path).expanduser().resolve()
            if not target.is_dir():
                return f"Not a directory: {target}"

            before = {}
            for item in target.rglob("*"):
                try:
                    before[str(item)] = item.stat().st_mtime_ns
                except OSError:
                    continue

            time.sleep(max(1, min(duration_seconds, 60)))

            after = {}
            for item in target.rglob("*"):
                try:
                    after[str(item)] = item.stat().st_mtime_ns
                except OSError:
                    continue

            before_set = set(before)
            after_set = set(after)
            created = after_set - before_set
            deleted = before_set - after_set
            modified = {p for p in (before_set & after_set) if before[p] != after[p]}

            return {
                "folder": str(target),
                "created": sorted(created),
                "deleted": sorted(deleted),
                "modified": sorted(modified),
                "count": len(created) + len(deleted) + len(modified),
            }
        except Exception as error:
            raise FileShellError(f"Folder watch failed: {error}")


filesystem = FileShell()
