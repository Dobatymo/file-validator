from typing import Dict, Optional

from genutility.json import read_json

from ..limits import DEFAULT_MAX_FILE_SIZE, check_file_size
from ..plug import Filetypes, ValidationMode, ValidationResult


@Filetypes.plugin(["json", "dtrashinfo"])
class JSON:
    def __init__(
        self,
        max_file_size: Optional[int] = DEFAULT_MAX_FILE_SIZE,
        max_file_size_by_extension: Optional[Dict[str, Optional[int]]] = None,
    ) -> None:
        self.max_file_size = max_file_size
        self.max_file_size_by_extension = max_file_size_by_extension

    def validate(
        self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL
    ) -> ValidationResult:
        size_result = check_file_size(file_size, ext, self.max_file_size, self.max_file_size_by_extension)
        if size_result:
            return size_result

        try:
            read_json(path)
            return (0, "")
        except OSError:
            raise
        except Exception as e:
            return (1, str(e))
