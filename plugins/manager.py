import importlib.util
import inspect
import logging
import math
from pathlib import Path

from plugins.base import Plugin

logger = logging.getLogger(__name__)


class PluginExecutionError(RuntimeError):
    pass


class PluginManager:
    def __init__(self, plugin_dir=None, threshold=0.5):
        project_root = Path(__file__).resolve().parent.parent
        self.plugin_dir = Path(
            plugin_dir or project_root / "plugins" / "user_plugins"
        )
        self.threshold = threshold
        self.plugins = []
        self.load_errors = []
        self.load()

    def load(self):
        self.plugins = []
        self.load_errors = []
        if not self.plugin_dir.exists():
            return []

        for path in sorted(self.plugin_dir.glob("*_plugin.py")):
            module_name = f"advancedai_user_plugin_{path.stem}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec is None or spec.loader is None:
                    raise ImportError("Could not create a module loader.")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                for _, plugin_type in inspect.getmembers(module, inspect.isclass):
                    if (
                        plugin_type is not Plugin
                        and issubclass(plugin_type, Plugin)
                        and plugin_type.__module__ == module_name
                    ):
                        self.plugins.append(plugin_type())
            except Exception as error:
                message = f"{path.name}: {type(error).__name__}: {error}"
                self.load_errors.append(message)
                logger.exception("Could not load plugin %s", path)

        return list(self.plugins)

    def execute(self, query, context=None):
        candidates = []
        for plugin in self.plugins:
            try:
                score = float(plugin.can_handle(query, context))
            except Exception as error:
                logger.exception("Plugin %s failed to classify the request", plugin.name)
                continue
            if not math.isfinite(score):
                continue
            score = max(0.0, min(1.0, score))
            if score >= self.threshold:
                candidates.append((score, plugin.priority, plugin))

        if not candidates:
            return None

        _, _, selected = max(
            candidates,
            key=lambda item: (item[0], item[1], item[2].name),
        )
        try:
            answer = selected.run(query, context)
        except Exception as error:
            raise PluginExecutionError(
                f"Plugin '{selected.name}' failed: {error}"
            ) from error
        if not isinstance(answer, str) or not answer.strip():
            raise PluginExecutionError(
                f"Plugin '{selected.name}' returned an empty or invalid response."
            )
        return answer.strip()


plugin_manager = PluginManager()
