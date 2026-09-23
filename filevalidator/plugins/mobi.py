from ..plug import Filetypes, ValidationMode, ValidationResult

PDB_HEADER_SIZE = 78
PDB_RECORD_ENTRY_SIZE = 8
PALMDOC_HEADER_SIZE = 16
MOBI_HEADER_MIN_SIZE = 24
PDB_IDENTIFIER_OFFSET = 60
PDB_IDENTIFIER = b"BOOKMOBI"
MOBI_IDENTIFIER = b"MOBI"


@Filetypes.plugin(["mobi"])
@Filetypes.plugin(["pdb", "prc"], sniff=True)
class MOBI:
    def __init__(self, allow_zero_length_records: bool = False) -> None:
        self.allow_zero_length_records = allow_zero_length_records

    @classmethod
    def sniff(cls, path: str, ext: str, file_size: int) -> bool:
        if file_size < PDB_IDENTIFIER_OFFSET + len(PDB_IDENTIFIER):
            return False
        with open(path, "rb") as fr:
            fr.seek(PDB_IDENTIFIER_OFFSET)
            return fr.read(len(PDB_IDENTIFIER)) == PDB_IDENTIFIER

    def validate(
        self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL
    ) -> ValidationResult:
        if file_size < PDB_HEADER_SIZE:
            return (1, f"MOBI/PDB header is truncated: expected at least {PDB_HEADER_SIZE} bytes, got {file_size}")

        with open(path, "rb") as fr:
            header = fr.read(PDB_HEADER_SIZE)
            if len(header) != PDB_HEADER_SIZE:
                return (1, "MOBI/PDB header is truncated")

            identifier = header[PDB_IDENTIFIER_OFFSET : PDB_IDENTIFIER_OFFSET + len(PDB_IDENTIFIER)]
            if identifier != PDB_IDENTIFIER:
                return (1, f"MOBI/PDB identifier is {identifier!r}, expected {PDB_IDENTIFIER!r}")

            record_count = int.from_bytes(header[76:78], "big")
            if record_count == 0:
                return (1, "MOBI/PDB record list is empty")

            record_list_end = PDB_HEADER_SIZE + record_count * PDB_RECORD_ENTRY_SIZE
            if record_list_end > file_size:
                return (1, "MOBI/PDB record list is truncated")

            record_table = fr.read(record_count * PDB_RECORD_ENTRY_SIZE)
            if len(record_table) != record_count * PDB_RECORD_ENTRY_SIZE:
                return (1, "MOBI/PDB record list is truncated")

            offsets = [
                int.from_bytes(record_table[i : i + 4], "big")
                for i in range(0, len(record_table), PDB_RECORD_ENTRY_SIZE)
            ]
            for index, offset in enumerate(offsets):
                if offset < record_list_end:
                    return (1, f"MOBI/PDB record {index} starts inside the header")
                if offset > file_size:
                    return (1, f"MOBI/PDB record {index} offset is outside the file")
                if index > 0:
                    previous_offset = offsets[index - 1]
                    if offset < previous_offset:
                        return (1, "MOBI/PDB record offsets are decreasing")

            record_sizes = [end_offset - offset for offset, end_offset in zip(offsets, offsets[1:] + [file_size])]

            record0_offset = offsets[0]
            record0_size = record_sizes[0]
            min_record0_size = PALMDOC_HEADER_SIZE + MOBI_HEADER_MIN_SIZE
            if record0_size < min_record0_size:
                return (1, f"MOBI record 0 is truncated: expected at least {min_record0_size} bytes")

            fr.seek(record0_offset)
            palmdoc_header = fr.read(PALMDOC_HEADER_SIZE)
            text_record_count = int.from_bytes(palmdoc_header[8:10], "big")
            if text_record_count > record_count - 1:
                return (1, "MOBI text record count exceeds PDB record list")
            if mode is ValidationMode.STRICT and not self.allow_zero_length_records:
                for index in range(1, text_record_count + 1):
                    if record_sizes[index] == 0:
                        return (1, f"MOBI text record {index} is zero-length")

            mobi_header = fr.read(MOBI_HEADER_MIN_SIZE)
            if len(mobi_header) != MOBI_HEADER_MIN_SIZE:
                return (1, "MOBI header is truncated")

            if mobi_header[:4] != MOBI_IDENTIFIER:
                return (1, f"MOBI header identifier is {mobi_header[:4]!r}, expected {MOBI_IDENTIFIER!r}")

            mobi_header_size = int.from_bytes(mobi_header[4:8], "big")
            if mobi_header_size < MOBI_HEADER_MIN_SIZE:
                return (1, f"MOBI header size is too small: {mobi_header_size}")
            if PALMDOC_HEADER_SIZE + mobi_header_size > record0_size:
                return (1, "MOBI header extends past record 0")

        return (0, "")
