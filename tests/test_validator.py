import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import List, Tuple
from unittest.mock import patch

from filevalidator.plug import Filetypes, ValidationMode
from filevalidator.plugins.json import JSON
from filevalidator.report import ReportEntry, XmlReport
from filevalidator.validator import get_relative_report_base, load_resume_info, validate_paths


class CapturingReport:
    def __init__(self) -> None:
        self.rows: List[Tuple[str, ReportEntry]] = []

    def write(self, path: str, entry: ReportEntry) -> None:
        self.rows.append((path, entry))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass


class ValidatorTest(unittest.TestCase):
    @patch.dict(Filetypes.PLUGINS, {JSON: {"json"}})
    def test_reusing_ignore_across_filtered_scans(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            directory = Path(tmpdir)
            path = directory / "sample.json"
            path.write_text("{}", encoding="utf-8")
            ignore = {"xml"}

            validate_paths([directory], CapturingReport(), only={"txt"}, ignore=ignore)
            report = CapturingReport()
            validate_paths([directory], report, only={"json"}, ignore=ignore)

            self.assertEqual([path.name], [Path(name).name for name, _ in report.rows])
            self.assertEqual({"xml"}, ignore)

    def test_validation_mode_is_forwarded(self):
        received_modes = []

        class ModePlugin:
            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                received_modes.append(mode)
                return (0, "")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.mode"
            path.write_text("content", encoding="utf-8")
            report = CapturingReport()

            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[ModePlugin] = {"mode"}
                validate_paths([Path(tmpdir)], report, only={"mode"}, mode=ValidationMode.RECOVERY)
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        self.assertEqual([ValidationMode.RECOVERY], received_modes)

    def test_relative_reports_reject_multiple_input_directories(self):
        with self.assertRaisesRegex(ValueError, "exactly one input directory"):
            get_relative_report_base([Path("first"), Path("second")], relative=True)

    def test_global_os_error_returns_unable_to_validate(self):
        class MissingFilePlugin:
            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                raise FileNotFoundError(2, "No such file or directory", path)

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.boom"
            path.write_text("exists for scan", encoding="utf-8")
            report = CapturingReport()

            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[MissingFilePlugin] = {"boom"}
                validate_paths([Path(tmpdir)], report, only={"boom"})
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        self.assertEqual(1, len(report.rows))
        reported_path, entry = report.rows[0]
        normalized_reported_path = reported_path[4:] if reported_path.startswith("\\\\?\\") else reported_path
        self.assertEqual(os.fspath(path), normalized_reported_path)
        self.assertEqual(-1, entry.code)
        self.assertIn("No such file or directory", entry.message)
        self.assertEqual(len("exists for scan"), entry.size)
        self.assertIsInstance(entry.mtime_ns, int)

    def test_scan_records_metadata_from_before_validation(self):
        received_sizes = []

        class MutatingPlugin:
            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                received_sizes.append(file_size)
                with open(path, "a", encoding="utf-8") as fw:
                    fw.write("changed")
                return (0, "")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.mutate"
            path.write_text("original", encoding="utf-8")
            original_stat = path.stat()
            report = CapturingReport()

            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[MutatingPlugin] = {"mutate"}
                validate_paths([Path(tmpdir)], report, only={"mutate"})
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        self.assertEqual(1, len(report.rows))
        _reported_path, entry = report.rows[0]
        self.assertEqual(0, entry.code)
        self.assertEqual("", entry.message)
        self.assertEqual(original_stat.st_size, entry.size)
        self.assertEqual(original_stat.st_mtime_ns, entry.mtime_ns)
        self.assertEqual([original_stat.st_size], received_sizes)

    def test_stale_resume_entry_is_revalidated(self):
        class InvalidPlugin:
            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                return (1, "new validation result")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.resume"
            path.write_text("current", encoding="utf-8")
            report_path = Path(tmpdir) / "resume.xml"
            with XmlReport(report_path, "report.xsl") as report:
                report.write(path.name, ReportEntry(code=0, message="stale result", size=1, mtime_ns=1))

            output = CapturingReport()
            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[InvalidPlugin] = {"resume"}
                validate_paths(
                    [Path(tmpdir)],
                    output,
                    relative=True,
                    only={"resume"},
                    resume_info=load_resume_info(report_path, [Path(tmpdir)], True),
                )
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        self.assertEqual(1, len(output.rows))
        _reported_path, entry = output.rows[0]
        self.assertEqual(1, entry.code)
        self.assertEqual("new validation result", entry.message)

    def test_relative_resume_rejects_different_report_base(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            old_base = root / "old"
            new_base = root / "new"
            old_base.mkdir()
            new_base.mkdir()
            report_path = root / "resume.xml"
            with XmlReport(report_path, "report.xsl", base=os.fspath(old_base)) as report:
                report.write("sample.resume", ReportEntry(code=0, message="old result", size=4, mtime_ns=1))

            with self.assertRaisesRegex(ValueError, "--allow-resume-base-change"):
                load_resume_info(report_path, [new_base], True)

    def test_resume_rejects_different_validation_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / "resume.xml"
            with XmlReport(report_path, "report.xsl", mode=ValidationMode.NORMAL):
                pass

            with self.assertRaisesRegex(ValueError, "validation mode"):
                load_resume_info(report_path, [Path(tmpdir)], False, mode=ValidationMode.STRICT)

    def test_relative_resume_can_allow_different_report_base(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            old_base = root / "old"
            new_base = root / "new"
            old_base.mkdir()
            new_base.mkdir()
            path = new_base / "sample.resume"
            path.write_text("same", encoding="utf-8")
            stat = path.stat()
            report_path = root / "resume.xml"
            with XmlReport(report_path, "report.xsl", base=os.fspath(old_base)) as report:
                report.write(
                    "sample.resume",
                    ReportEntry(code=0, message="old result", size=stat.st_size, mtime_ns=stat.st_mtime_ns),
                )

            output = CapturingReport()
            validate_paths(
                [new_base],
                output,
                relative=True,
                only={"resume"},
                resume_info=load_resume_info(report_path, [new_base], True, allow_resume_base_change=True),
            )

        self.assertEqual([("sample.resume", ReportEntry(0, "old result", stat.st_size, stat.st_mtime_ns))], output.rows)

    def test_sniffing_selects_matching_plugin_for_overloaded_extension(self):
        class FirstPlugin:
            @classmethod
            def sniff(cls, path: str, ext: str, file_size: int) -> bool:
                with open(path, "rb") as fr:
                    return fr.read(1) == b"a"

            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                return (1, "first")

        class SecondPlugin:
            @classmethod
            def sniff(cls, path: str, ext: str, file_size: int) -> bool:
                with open(path, "rb") as fr:
                    return fr.read(1) == b"b"

            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                return (0, "second")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.over"
            path.write_bytes(b"b")
            output = CapturingReport()

            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[FirstPlugin] = {"over"}
                Filetypes.PLUGINS[SecondPlugin] = {"over"}
                Filetypes.SNIFF_PLUGINS[FirstPlugin] = {"over"}
                Filetypes.SNIFF_PLUGINS[SecondPlugin] = {"over"}
                validate_paths([Path(tmpdir)], output, only={"over"})
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        self.assertEqual(1, len(output.rows))
        _reported_path, entry = output.rows[0]
        self.assertEqual(0, entry.code)
        self.assertEqual("second", entry.message)

    def test_sniffing_reports_unmatched_known_extension(self):
        class SniffPlugin:
            @classmethod
            def sniff(cls, path: str, ext: str, file_size: int) -> bool:
                return False

            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                return (0, "")

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.over"
            path.write_bytes(b"?")
            output = CapturingReport()

            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[SniffPlugin] = {"over"}
                Filetypes.SNIFF_PLUGINS[SniffPlugin] = {"over"}
                validate_paths([Path(tmpdir)], output, only={"over"})
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        self.assertEqual(1, len(output.rows))
        _reported_path, entry = output.rows[0]
        self.assertEqual(-1, entry.code)
        self.assertIn("No validator matched extension 'over' by sniffing", entry.message)

    def test_sniffing_exception_is_reported_without_stopping_scan(self):
        class BrokenSniffPlugin:
            @classmethod
            def sniff(cls, path: str, ext: str, file_size: int) -> bool:
                raise ValueError("broken sniffer")

            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                return (0, "")

        class ContinuedPlugin:
            def validate(self, path: str, ext: str, file_size: int, mode: ValidationMode = ValidationMode.NORMAL):
                return (0, "continued")

        with tempfile.TemporaryDirectory() as tmpdir:
            over_path = Path(tmpdir) / "sample.over"
            over_path.write_bytes(b"?")
            continued_path = Path(tmpdir) / "sample.continued"
            continued_path.write_bytes(b"ok")
            output = CapturingReport()

            plugins = Filetypes.PLUGINS.copy()
            sniff_plugins = Filetypes.SNIFF_PLUGINS.copy()
            try:
                Filetypes.PLUGINS[BrokenSniffPlugin] = {"over"}
                Filetypes.SNIFF_PLUGINS[BrokenSniffPlugin] = {"over"}
                Filetypes.PLUGINS[ContinuedPlugin] = {"continued"}
                validate_paths([Path(tmpdir)], output, only={"over", "continued"})
            finally:
                Filetypes.PLUGINS.clear()
                Filetypes.PLUGINS.update(plugins)
                Filetypes.SNIFF_PLUGINS.clear()
                Filetypes.SNIFF_PLUGINS.update(sniff_plugins)

        entries = {Path(path).suffix[1:]: entry for path, entry in output.rows}
        self.assertEqual({"over", "continued"}, set(entries))
        self.assertEqual((-1, "broken sniffer"), (entries["over"].code, entries["over"].message))
        self.assertEqual((0, "continued"), (entries["continued"].code, entries["continued"].message))

    def test_mobi_can_be_sniffed_from_pdb_extension(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "sample.pdb"
            shutil.copyfile("test-files/mobi/good.mobi", path)
            output = CapturingReport()

            validate_paths([Path(tmpdir)], output, only={"pdb"})

        self.assertEqual(1, len(output.rows))
        _reported_path, entry = output.rows[0]
        self.assertEqual(0, entry.code)


if __name__ == "__main__":
    unittest.main()
