from typing import Dict, Optional

import rawpy

from ..limits import DEFAULT_MAX_FILE_SIZE, check_file_size
from ..plug import Filetypes, ValidationMode, ValidationResult


@Filetypes.plugin(["dng", "nef", "cr2", "cr3", "arw"])
class RawImages:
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
            with rawpy.imread(path):
                pass
            return (0, "")
        except rawpy.LibRawError as e:
            return (1, str(e))
        except rawpy.NotSupportedError as e:
            return (-1, str(e))
