from ..plug import Filetypes, ValidationMode, ValidationResult


@Filetypes.plugin(["m3u8"])
class M3U8:
    def __init__(self) -> None:
        pass

    def validate(
        self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL
    ) -> ValidationResult:
        try:
            with open(path, encoding="utf-8") as fr:
                for _line in fr:
                    pass
            return (0, "")
        except UnicodeDecodeError as e:
            return (1, f"UnicodeDecodeError: {e}")
