import posixpath
from typing import Dict, Optional, Set
from urllib.parse import unquote
from zipfile import ZipFile

from defusedxml.ElementTree import parse

from ..limits import DEFAULT_MAX_FILE_SIZE, check_file_size
from ..plug import Filetypes, ValidationMode, ValidationResult

CONTENT_TYPES_NAMESPACES = {
    "http://schemas.openxmlformats.org/package/2006/content-types",
    "http://purl.oclc.org/ooxml/content-types",
}
RELATIONSHIPS_NAMESPACES = {
    "http://schemas.openxmlformats.org/package/2006/relationships",
    "http://purl.oclc.org/ooxml/package/relationships",
}
CORE_PROPERTIES_NAMESPACES = {
    "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "http://purl.oclc.org/ooxml/package/metadata/core-properties",
}
CORE_PROPERTIES_CONTENT_TYPE = "application/vnd.openxmlformats-package.core-properties+xml"
OFFICE_DOCUMENT_RELATIONSHIP = "/officeDocument"
CORE_PROPERTIES_RELATIONSHIP = "/metadata/core-properties"

MAIN_PARTS = {
    "docx": (
        "word/document.xml",
        "document",
        {
            "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
            "http://purl.oclc.org/ooxml/wordprocessingml/main",
        },
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ),
    "docm": (
        "word/document.xml",
        "document",
        {
            "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
            "http://purl.oclc.org/ooxml/wordprocessingml/main",
        },
        "application/vnd.ms-word.document.macroEnabled.main+xml",
    ),
    "xlsx": (
        "xl/workbook.xml",
        "workbook",
        {
            "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
            "http://purl.oclc.org/ooxml/spreadsheetml/main",
        },
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ),
    "xlsm": (
        "xl/workbook.xml",
        "workbook",
        {
            "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
            "http://purl.oclc.org/ooxml/spreadsheetml/main",
        },
        "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
    ),
    "pptx": (
        "ppt/presentation.xml",
        "presentation",
        {
            "http://schemas.openxmlformats.org/presentationml/2006/main",
            "http://purl.oclc.org/ooxml/presentationml/main",
        },
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
    ),
    "pptm": (
        "ppt/presentation.xml",
        "presentation",
        {
            "http://schemas.openxmlformats.org/presentationml/2006/main",
            "http://purl.oclc.org/ooxml/presentationml/main",
        },
        "application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml",
    ),
}


def _namespace(tag: str) -> str:
    if tag.startswith("{"):
        return tag[1:].split("}", 1)[0]
    return ""


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _normalize_part(part: str) -> str:
    part = unquote(part)
    if part.startswith("/"):
        part = part[1:]
    normalized = posixpath.normpath(part)
    if normalized in {"", ".", ".."} or normalized.startswith("../"):
        raise ValueError(f"Invalid OOXML part target: {part!r}")
    return normalized


def _resolve_target(source: str, target: str) -> str:
    target = unquote(target)
    if target.startswith("/"):
        return _normalize_part(target)
    return _normalize_part(posixpath.join(posixpath.dirname(source), target))


def _relationships_part(source: str) -> str:
    if not source:
        return "_rels/.rels"
    directory, filename = posixpath.split(source)
    return posixpath.join(directory, "_rels", filename + ".rels")


def _read_xml(zip_file: ZipFile, names: Set[str], part: str):
    if part not in names:
        raise ValueError(f"Missing required OOXML part: {part}")
    with zip_file.open(part, "r") as file:
        return parse(file).getroot()


def _check_root(root, local_name: str, namespaces: Set[str], part: str) -> None:
    if _local_name(root.tag) != local_name or _namespace(root.tag) not in namespaces:
        raise ValueError(f"Invalid root element in OOXML part: {part}")


def _read_relationships(zip_file: ZipFile, names: Set[str], source: str):
    part = _relationships_part(source)
    if part not in names:
        return []

    root = _read_xml(zip_file, names, part)
    _check_root(root, "Relationships", RELATIONSHIPS_NAMESPACES, part)

    relationships = []
    relationship_ids = set()
    for relationship in root:
        if _local_name(relationship.tag) != "Relationship":
            raise ValueError(f"Invalid relationship element in OOXML part: {part}")

        relationship_id = relationship.attrib.get("Id")
        relationship_type = relationship.attrib.get("Type")
        target = relationship.attrib.get("Target")
        if not relationship_id or relationship_id in relationship_ids or not relationship_type or not target:
            raise ValueError(f"Invalid relationship in OOXML part: {part}")
        relationship_ids.add(relationship_id)

        if relationship.attrib.get("TargetMode", "").lower() == "external":
            target_part = None
        else:
            target_part = _resolve_target(source, target)
            if target_part not in names:
                raise ValueError(f"Relationship target does not exist: {target_part}")
        relationships.append((relationship_type, target_part))
    return relationships


def _read_content_types(zip_file: ZipFile, names: Set[str]):
    part = "[Content_Types].xml"
    root = _read_xml(zip_file, names, part)
    _check_root(root, "Types", CONTENT_TYPES_NAMESPACES, part)

    defaults = {}
    overrides = {}
    for element in root:
        name = _local_name(element.tag)
        if name == "Default":
            extension = element.attrib.get("Extension", "").lower()
            content_type = element.attrib.get("ContentType")
            if not extension or not content_type or extension in defaults:
                raise ValueError("Invalid Default in [Content_Types].xml")
            defaults[extension] = content_type
        elif name == "Override":
            target = _normalize_part(element.attrib.get("PartName", ""))
            content_type = element.attrib.get("ContentType")
            if not content_type or target in overrides:
                raise ValueError("Invalid Override in [Content_Types].xml")
            if target not in names:
                raise ValueError(f"Content type target does not exist: {target}")
            overrides[target] = content_type
        else:
            raise ValueError("Invalid element in [Content_Types].xml")

    if (
        defaults.get("xml") != "application/xml"
        or defaults.get("rels") != "application/vnd.openxmlformats-package.relationships+xml"
    ):
        raise ValueError("[Content_Types].xml is missing required XML or relationships defaults")

    content_types = {}
    for name in names:
        extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        content_type = overrides.get(name, defaults.get(extension))
        if content_type is None:
            raise ValueError(f"Missing content type for OOXML part: {name}")
        content_types[name] = content_type
    return content_types


def _validate_xml_parts(zip_file: ZipFile, content_types: Dict[str, str]) -> None:
    for name, content_type in content_types.items():
        if content_type == "application/xml" or content_type.endswith("+xml"):
            with zip_file.open(name, "r") as file:
                parse(file)


def _validate_package(zip_file: ZipFile, extension: str) -> None:
    infos = [info for info in zip_file.infolist() if not info.is_dir()]
    names = {info.filename for info in infos}
    if len(names) != len(infos):
        raise ValueError("OOXML package contains duplicate parts")

    bad_member = zip_file.testzip()
    if bad_member is not None:
        raise ValueError(f"CRC check failed for file: {bad_member}")

    content_types = _read_content_types(zip_file, names)
    _validate_xml_parts(zip_file, content_types)
    root_relationships = _read_relationships(zip_file, names, "")
    office_targets = [
        target
        for relationship_type, target in root_relationships
        if relationship_type.endswith(OFFICE_DOCUMENT_RELATIONSHIP)
    ]
    core_targets = [
        target
        for relationship_type, target in root_relationships
        if relationship_type.endswith(CORE_PROPERTIES_RELATIONSHIP)
    ]
    if len(office_targets) != 1 or len(core_targets) != 1:
        raise ValueError("OOXML package must have one office document and one core properties relationship")

    main_part, root_name, namespaces, content_type = MAIN_PARTS[extension]
    if office_targets[0] != main_part:
        raise ValueError(f"Unexpected office document part: {office_targets[0]}")
    if content_types.get(main_part) != content_type:
        raise ValueError(f"Unexpected content type for OOXML part: {main_part}")

    core_part = core_targets[0]
    if content_types.get(core_part) != CORE_PROPERTIES_CONTENT_TYPE:
        raise ValueError(f"Unexpected content type for OOXML part: {core_part}")
    core_root = _read_xml(zip_file, names, core_part)
    _check_root(core_root, "coreProperties", CORE_PROPERTIES_NAMESPACES, core_part)

    main_root = _read_xml(zip_file, names, main_part)
    _check_root(main_root, root_name, namespaces, main_part)
    _read_relationships(zip_file, names, main_part)


@Filetypes.plugin(list(MAIN_PARTS))
class Office:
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
            with ZipFile(path, "r") as zip_file:
                if mode is ValidationMode.RECOVERY:
                    bad_member = zip_file.testzip()
                    if bad_member is not None:
                        return (1, f"CRC check failed for file: {bad_member}")
                else:
                    _validate_package(zip_file, ext)
            return (0, "")
        except OSError:
            raise
        except NotImplementedError as e:
            if str(e) == "That compression method is not supported":
                return (-1, str(e))
            raise
        except RuntimeError as e:
            if "encrypted, password required" in str(e):
                return (-1, str(e))
            return (1, str(e))
        except Exception as e:  # noqa: BLE001 - malformed OOXML and XML parser errors are invalid input
            return (1, str(e))
