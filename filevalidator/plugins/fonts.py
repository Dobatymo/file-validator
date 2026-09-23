from typing import Dict, Optional

from fontTools.ttLib import TTCollection, TTFont, TTLibError

from ..limits import DEFAULT_MAX_FILE_SIZE, check_file_size
from ..plug import Filetypes, ValidationMode, ValidationResult


@Filetypes.plugin(["ttf", "otf", "ttc", "otc", "woff", "woff2"])
class Fonts:
    def __init__(
        self,
        max_file_size: Optional[int] = DEFAULT_MAX_FILE_SIZE,
        max_file_size_by_extension: Optional[Dict[str, Optional[int]]] = None,
    ) -> None:
        self.max_file_size = max_file_size
        self.max_file_size_by_extension = max_file_size_by_extension

    @staticmethod
    def _validate_font(path: str, mode: ValidationMode) -> None:
        font = TTFont(path, lazy=False, checkChecksums=2 if mode is ValidationMode.STRICT else 0)
        try:
            font.ensureDecompiled()
        finally:
            font.close()

    @staticmethod
    def _validate_collection(path: str, mode: ValidationMode) -> None:
        collection = TTCollection(path, lazy=False, checkChecksums=2 if mode is ValidationMode.STRICT else 0)
        try:
            if not collection.fonts:
                raise TTLibError("Font collection is empty")
            for font in collection.fonts:
                font.ensureDecompiled()
        finally:
            close = getattr(collection, "close", None)
            if close is not None:
                close()
            else:
                for font in collection.fonts:
                    font.close()

    def validate(
        self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL
    ) -> ValidationResult:
        size_result = check_file_size(file_size, ext, self.max_file_size, self.max_file_size_by_extension)
        if size_result:
            return size_result

        try:
            if ext in {"ttc", "otc"}:
                self._validate_collection(path, mode)
            else:
                self._validate_font(path, mode)
            return (0, "")
        except OSError:
            raise
        except ImportError as e:
            return (-1, str(e))
        except Exception as e:  # noqa: BLE001 - font parsers expose format-specific exceptions
            return (1, str(e))
