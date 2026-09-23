from enum import Enum
from typing import ClassVar, Dict, Protocol, Set, Tuple

ValidationResult = Tuple[int, str]


class ValidationMode(str, Enum):
    NORMAL = "normal"
    RECOVERY = "recovery"
    STRICT = "strict"


class Plugin(Protocol):
    def validate(
        self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL
    ) -> ValidationResult: ...


class PluginError(Exception):
    pass


class Filetypes:
    PLUGINS: ClassVar[Dict[type, Set[str]]] = {}
    SNIFF_PLUGINS: ClassVar[Dict[type, Set[str]]] = {}

    @classmethod
    def plugin(cls, extensions, sniff: bool = False):
        def register(plugin):
            extensions_lower = {x.lower() for x in extensions}
            cls.PLUGINS.setdefault(plugin, set()).update(extensions_lower)
            if sniff:
                cls.SNIFF_PLUGINS.setdefault(plugin, set()).update(extensions_lower)
            return plugin

        return register
