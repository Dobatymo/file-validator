import sqlite3
import struct
import wave
import zlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

TEST_FILES = Path("test-files")
PDB_HEADER_SIZE = 78
PDB_RECORD_ENTRY_SIZE = 8
GOOD_SQLITE = TEST_FILES / "sqlite" / "good.sqlite"
GOOD_WAVE = TEST_FILES / "wave" / "good.wav"
BAD_TRUNCATED_WAVE = TEST_FILES / "wave" / "bad.truncated-data.wav"
GOOD_ANIMATED_GIF = TEST_FILES / "images" / "good.animated.gif"
BAD_TRUNCATED_ANIMATED_GIF = TEST_FILES / "images" / "bad.truncated-later-frame.gif"
BAD_PDF_STREAM = TEST_FILES / "pdf" / "bad.stream.badtest.pdf"
GOOD_JSONLZ4 = TEST_FILES / "jsonlz4" / "good.jsonlz4"
BAD_JSONLZ4_MAGIC = TEST_FILES / "jsonlz4" / "bad.magic.jsonlz4"
BAD_JSONLZ4_JSON = TEST_FILES / "jsonlz4" / "bad.json.jsonlz4"
BAD_JSONLZ4_TRUNCATED = TEST_FILES / "jsonlz4" / "bad.truncated.jsonlz4"
BAD_INVALID_UTF8_M3U8 = TEST_FILES / "m3u8" / "bad.invalid-utf8.m3u8"
BAD_CONTROL_CHARS_NFO = TEST_FILES / "nfo" / "bad.control-chars.nfo"
GOOD_VOBSUB_IDX = TEST_FILES / "vobsub" / "good.idx"
BAD_VOBSUB_IDX = TEST_FILES / "vobsub" / "bad.timestamp.idx"
GOOD_VOBSUB_SUB = TEST_FILES / "vobsub" / "good.sub"
BAD_VOBSUB_SUB = TEST_FILES / "vobsub" / "bad.not-vobsub.sub"
BAD_TRUNCATED_VOBSUB_SUB = TEST_FILES / "vobsub" / "bad.truncated.sub"
GOOD_MOBI = TEST_FILES / "mobi" / "good.mobi"
BAD_NOT_MOBI = TEST_FILES / "mobi" / "bad.not-mobi.mobi"
BAD_TRUNCATED_MOBI = TEST_FILES / "mobi" / "bad.truncated.mobi"
BAD_ZERO_LENGTH_RECORD_MOBI = TEST_FILES / "mobi" / "bad.zero-length-record.mobi"
GOOD_ZERO_LENGTH_AUX_RECORD_MOBI = TEST_FILES / "mobi" / "good.zero-length-aux-record.mobi"
GOOD_TTF = TEST_FILES / "fonts" / "good.ttf"
GOOD_WOFF = TEST_FILES / "fonts" / "good.woff"
GOOD_WOFF2 = TEST_FILES / "fonts" / "good.woff2"
GOOD_TTC = TEST_FILES / "fonts" / "good.ttc"
BAD_NOT_FONT = TEST_FILES / "fonts" / "bad.not-font.ttf"
BAD_TRUNCATED_TTF = TEST_FILES / "fonts" / "bad.truncated.ttf"
BAD_CORRUPT_WOFF2 = TEST_FILES / "fonts" / "bad.corrupt.woff2"
GOOD_DOCX = TEST_FILES / "office" / "good.docx"
GOOD_DOCM = TEST_FILES / "office" / "good.docm"
GOOD_XLSX = TEST_FILES / "office" / "good.xlsx"
GOOD_XLSM = TEST_FILES / "office" / "good.xlsm"
GOOD_PPTX = TEST_FILES / "office" / "good.pptx"
GOOD_PPTM = TEST_FILES / "office" / "good.pptm"
BAD_MISSING_MAIN_DOCX = TEST_FILES / "office" / "bad.missing-main.docx"
BAD_MALFORMED_MEMBER_DOCX = TEST_FILES / "office" / "bad.malformed-member.docx"
BAD_WRONG_CONTENT_TYPE_DOCM = TEST_FILES / "office" / "bad.wrong-content-type.docm"
BAD_RECOVERED_DOCX = TEST_FILES / "office" / "bad.recovered.docx"
ZIP_DATE_TIME = (1980, 1, 1, 0, 0, 0)
FONT_TIMESTAMP = 3_000_000_000


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def create_sqlite(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    con = sqlite3.connect(path)
    try:
        con.execute("create table example(id integer primary key, name text)")
        con.execute("insert into example(name) values (?)", ("ok",))
        con.commit()
    finally:
        con.close()


def create_wave(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as fw:
        fw.setnchannels(1)
        fw.setsampwidth(1)
        fw.setframerate(8000)
        fw.writeframes(bytes([128] * 16))


def create_truncated_wave(good_path: Path, bad_path: Path) -> None:
    data = good_path.read_bytes()
    write_bytes(bad_path, data[:-8])


def create_animated_gifs(good_path: Path, bad_path: Path) -> None:
    from PIL import Image

    good_path.parent.mkdir(parents=True, exist_ok=True)
    frames = [Image.new("RGB", (16, 16), color) for color in ("red", "green", "blue")]
    frames[0].save(good_path, save_all=True, append_images=frames[1:], duration=100, loop=0)
    write_bytes(bad_path, good_path.read_bytes()[:-30])


def create_pdf_with_corrupt_stream(path: Path) -> None:
    stream = bytearray(zlib.compress(b"BT 72 720 Td (Hello) Tj ET"))
    stream[0] ^= 0xFF
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << >> /Contents 4 0 R >>",
        b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + bytes(stream) + b"\nendstream",
    ]

    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode("ascii"))
        data.extend(obj)
        data.extend(b"\nendobj\n")

    xref_offset = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    data.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    write_bytes(path, bytes(data))


def create_jsonlz4_files() -> None:
    import lz4.block

    magic = b"mozLz40\0"
    good = magic + lz4.block.compress(b'{"ok": true}')
    write_bytes(GOOD_JSONLZ4, good)
    write_bytes(BAD_JSONLZ4_MAGIC, b"badmagic" + good[len(magic) :])
    write_bytes(BAD_JSONLZ4_JSON, magic + lz4.block.compress(b"not json"))
    write_bytes(BAD_JSONLZ4_TRUNCATED, good[:-3])


def create_vobsub_files() -> None:
    write_bytes(
        GOOD_VOBSUB_IDX,
        b"""# VobSub index file, v7 (do not modify this line!)
size: 720x480
palette: 000000, ffffff, 808080, c0c0c0, ff0000, 00ff00, 0000ff, ffff00, 00ffff, ff00ff, 800000, 008000, 000080, 808000, 008080, 800080
langidx: 0
id: en, index: 0
delay: +00:00:00:000
timestamp: -00:00:00:080, filepos: 000000000
timestamp: 00:00:01:000, filepos: 000001000
\0""",
    )
    write_bytes(
        BAD_VOBSUB_IDX,
        b"""# VobSub index file, v7 (do not modify this line!)
size: 720x480
timestamp: broken, filepos: 000000000
""",
    )
    pack = b"\x00\x00\x01\xba\x44\x00\x04\x00\x04\x01\x01\x89\xc3\xf8"
    write_bytes(GOOD_VOBSUB_SUB, pack + b"\x00\x00\x01\xbd\x00\x04\x20\x00\x00\x00")
    write_bytes(BAD_VOBSUB_SUB, b"not a vobsub sub file")
    write_bytes(BAD_TRUNCATED_VOBSUB_SUB, pack + b"\x00\x00\x01\xbd\x00\x04\x20")


def create_pdb_header(name: bytes, record_count: int, creator: bytes = b"MOBI") -> bytearray:
    header = bytearray(PDB_HEADER_SIZE)
    header[: len(name)] = name[:31]
    header[60:64] = b"BOOK"
    header[64:68] = creator
    header[76:78] = record_count.to_bytes(2, "big")
    return header


def create_mobi_files() -> None:
    palmdoc_header = struct.pack(">HHIHHHH", 1, 0, 5, 1, 4096, 0, 0)
    mobi_header = b"MOBI" + struct.pack(">IIIII", 24, 2, 65001, 1, 6)
    record0 = palmdoc_header + mobi_header
    record1 = b"hello"
    record0_offset = PDB_HEADER_SIZE + 2 * PDB_RECORD_ENTRY_SIZE
    record1_offset = record0_offset + len(record0)
    record0_entry = record0_offset.to_bytes(4, "big") + b"\0\0\0\0"
    record1_entry = record1_offset.to_bytes(4, "big") + b"\0\0\0\1"
    record_table = record0_entry + record1_entry
    good = bytes(create_pdb_header(b"Test MOBI", 2)) + record_table + record0 + record1

    zero_record0_offset = PDB_HEADER_SIZE + 3 * PDB_RECORD_ENTRY_SIZE
    zero_record1_offset = zero_record0_offset + len(record0)
    zero_record0_entry = zero_record0_offset.to_bytes(4, "big") + b"\0\0\0\0"
    zero_record1_entry = zero_record1_offset.to_bytes(4, "big") + b"\0\0\0\1"
    zero_record2_entry = zero_record1_offset.to_bytes(4, "big") + b"\0\0\0\2"
    zero_length_record_table = zero_record0_entry + zero_record1_entry + zero_record2_entry
    zero_length_record = bytes(create_pdb_header(b"Zero Record", 3)) + zero_length_record_table + record0 + record1

    aux_record = b"aux"
    aux_record0_offset = PDB_HEADER_SIZE + 4 * PDB_RECORD_ENTRY_SIZE
    aux_record1_offset = aux_record0_offset + len(record0)
    aux_record2_offset = aux_record1_offset + len(record1)
    aux_record0_entry = aux_record0_offset.to_bytes(4, "big") + b"\0\0\0\0"
    aux_record1_entry = aux_record1_offset.to_bytes(4, "big") + b"\0\0\0\1"
    aux_record2_entry = aux_record2_offset.to_bytes(4, "big") + b"\0\0\0\2"
    aux_record3_entry = aux_record2_offset.to_bytes(4, "big") + b"\0\0\0\3"
    aux_record_table = aux_record0_entry + aux_record1_entry + aux_record2_entry + aux_record3_entry
    zero_length_aux_record = (
        bytes(create_pdb_header(b"Aux Record", 4)) + aux_record_table + record0 + record1 + aux_record
    )

    write_bytes(GOOD_MOBI, good)
    write_bytes(BAD_NOT_MOBI, bytes(create_pdb_header(b"Not MOBI", 2, b"TEXT")) + record_table + record0 + record1)
    write_bytes(BAD_TRUNCATED_MOBI, good[:-10])
    write_bytes(BAD_ZERO_LENGTH_RECORD_MOBI, zero_length_record)
    write_bytes(GOOD_ZERO_LENGTH_AUX_RECORD_MOBI, zero_length_aux_record)


def create_font_files() -> None:
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTCollection, TTFont

    units_per_em = 1000
    glyph_order = [".notdef", "A"]
    metrics = dict.fromkeys(glyph_order, (600, 0))

    notdef_pen = TTGlyphPen(None)
    glyphs = {".notdef": notdef_pen.glyph()}

    glyph_pen = TTGlyphPen(None)
    glyph_pen.moveTo((100, 0))
    glyph_pen.lineTo((500, 0))
    glyph_pen.lineTo((300, 700))
    glyph_pen.closePath()
    glyphs["A"] = glyph_pen.glyph()

    GOOD_TTF.parent.mkdir(parents=True, exist_ok=True)

    fb = FontBuilder(units_per_em, isTTF=True)
    fb.updateHead(created=FONT_TIMESTAMP, modified=FONT_TIMESTAMP)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap({65: "A"})
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupNameTable(
        {
            "familyName": "FileValidatorFixture",
            "styleName": "Regular",
            "uniqueFontIdentifier": "FileValidatorFixture Regular",
            "fullName": "FileValidatorFixture Regular",
            "psName": "FileValidatorFixture-Regular",
        }
    )
    fb.setupPost()
    fb.save(GOOD_TTF)

    font = TTFont(GOOD_TTF, recalcTimestamp=False)
    try:
        font.flavor = "woff"
        font.save(GOOD_WOFF)
        font.flavor = "woff2"
        font.save(GOOD_WOFF2)
    finally:
        font.close()

    ttf_font = TTFont(GOOD_TTF, recalcTimestamp=False)
    try:
        collection = TTCollection()
        collection.fonts = [ttf_font]
        collection.save(GOOD_TTC)
    finally:
        ttf_font.close()

    write_bytes(BAD_NOT_FONT, b"not a font")
    write_bytes(BAD_TRUNCATED_TTF, GOOD_TTF.read_bytes()[:-16])
    corrupt_woff2 = bytearray(GOOD_WOFF2.read_bytes())
    corrupt_woff2[48] ^= 0xFF
    write_bytes(BAD_CORRUPT_WOFF2, corrupt_woff2)


OFFICE_PACKAGES = {
    "docx": (
        "word/document.xml",
        "document",
        "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ),
    "docm": (
        "word/document.xml",
        "document",
        "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "application/vnd.ms-word.document.macroEnabled.main+xml",
    ),
    "xlsx": (
        "xl/workbook.xml",
        "workbook",
        "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ),
    "xlsm": (
        "xl/workbook.xml",
        "workbook",
        "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
    ),
    "pptx": (
        "ppt/presentation.xml",
        "presentation",
        "http://schemas.openxmlformats.org/presentationml/2006/main",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
    ),
    "pptm": (
        "ppt/presentation.xml",
        "presentation",
        "http://schemas.openxmlformats.org/presentationml/2006/main",
        "application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml",
    ),
}


def write_zip_member(zip_file: ZipFile, name: str, data) -> None:
    info = ZipInfo(name, ZIP_DATE_TIME)
    info.compress_type = ZIP_DEFLATED
    zip_file.writestr(info, data)


def write_office_package(path: Path, extension: str, office_target: str = "") -> None:
    main_part, root_name, main_namespace, main_content_type = OFFICE_PACKAGES[extension]
    office_target = office_target or main_part
    path.parent.mkdir(parents=True, exist_ok=True)
    package_namespace = "http://schemas.openxmlformats.org/package/2006"
    content_types_namespace = f"{package_namespace}/content-types"
    relationships_namespace = f"{package_namespace}/relationships"
    core_properties_namespace = f"{package_namespace}/metadata/core-properties"
    office_relationship_namespace = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    with ZipFile(path, "w", ZIP_DEFLATED) as zip_file:
        write_zip_member(
            zip_file,
            "[Content_Types].xml",
            f'<Types xmlns="{content_types_namespace}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/{main_part}" ContentType="{main_content_type}"/>'
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            "</Types>",
        )
        write_zip_member(
            zip_file,
            "_rels/.rels",
            f'<Relationships xmlns="{relationships_namespace}">'
            f'<Relationship Id="rId1" Type="{office_relationship_namespace}/officeDocument" Target="{office_target}"/>'
            f'<Relationship Id="rId2" Type="{relationships_namespace}/metadata/core-properties" Target="docProps/core.xml"/>'
            "</Relationships>",
        )
        write_zip_member(
            zip_file,
            "docProps/core.xml",
            f'<cp:coreProperties xmlns:cp="{core_properties_namespace}"/>',
        )
        write_zip_member(zip_file, main_part, f'<{root_name} xmlns="{main_namespace}"/>')


def create_office_files() -> None:
    for extension, path in {
        "docx": GOOD_DOCX,
        "docm": GOOD_DOCM,
        "xlsx": GOOD_XLSX,
        "xlsm": GOOD_XLSM,
        "pptx": GOOD_PPTX,
        "pptm": GOOD_PPTM,
    }.items():
        write_office_package(path, extension)

    write_office_package(BAD_MISSING_MAIN_DOCX, "docx", "word/missing.xml")

    write_office_package(BAD_MALFORMED_MEMBER_DOCX, "docx")
    with ZipFile(BAD_MALFORMED_MEMBER_DOCX, "a", ZIP_DEFLATED) as zip_file:
        write_zip_member(zip_file, "word/styles.xml", "<styles>")

    write_office_package(BAD_WRONG_CONTENT_TYPE_DOCM, "docx")

    with ZipFile(BAD_RECOVERED_DOCX, "w", ZIP_DEFLATED) as zip_file:
        write_zip_member(zip_file, "recovered.bin", b"recovered bytes")


def main() -> None:
    create_sqlite(GOOD_SQLITE)
    create_wave(GOOD_WAVE)
    create_truncated_wave(GOOD_WAVE, BAD_TRUNCATED_WAVE)
    create_animated_gifs(GOOD_ANIMATED_GIF, BAD_TRUNCATED_ANIMATED_GIF)
    create_pdf_with_corrupt_stream(BAD_PDF_STREAM)
    create_jsonlz4_files()
    create_vobsub_files()
    create_mobi_files()
    create_font_files()
    create_office_files()
    write_bytes(BAD_INVALID_UTF8_M3U8, bytes([0xFF, 0xFE, 0xFA]))
    write_bytes(
        BAD_CONTROL_CHARS_NFO,
        bytes([0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 65, 66, 67]),
    )


if __name__ == "__main__":
    main()
