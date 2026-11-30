import unittest
import tempfile
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import ezdxf

from doctran.cli import (
    ConversionError,
    cad_entities,
    convert,
    document_to_markdown,
    dxf_to_markdown,
    markdown_tables,
    markdown_to_dxf,
    markdown_to_document,
    markdown_to_xlsx,
)
from doctran.settings import load_settings, save_settings, set_setting
from doctran_standalone import (
    document_to_markdown as standalone_document_to_markdown,
    dxf_to_markdown as standalone_dxf_to_markdown,
    markdown_to_document as standalone_markdown_to_document,
    markdown_to_dxf as standalone_markdown_to_dxf,
    markdown_to_xlsx as standalone_markdown_to_xlsx,
)


class MarkdownParsingTests(unittest.TestCase):
    def test_reads_markdown_tables(self):
        markdown = "| Name | Count |\n| --- | ---: |\n| Alpha | 2 |\n"
        self.assertEqual(markdown_tables(markdown), [[['Name', 'Count'], ['Alpha', '2']]])

    def test_reads_multiple_tables_and_escaped_pipes(self):
        markdown = (
            "| Name | Note |\n| --- | --- |\n| A \\| B | first |\n\n"
            "| Item | Qty |\n| --- | ---: |\n| Pen | 3 |\n"
        )
        self.assertEqual(
            markdown_tables(markdown),
            [
                [["Name", "Note"], ["A | B", "first"]],
                [["Item", "Qty"], ["Pen", "3"]],
            ],
        )

    def test_rejects_unsupported_cad_entities(self):
        markdown = '```cad-json\n{"entities":[{"type":"3DSOLID"}]}\n```'
        with self.assertRaises(ConversionError):
            cad_entities(markdown)

    def test_rejects_invalid_cad_entity_fields(self):
        invalid_documents = (
            '```cad-json\n{"entities":[{"type":"LINE","start":[0,0]}]}\n```',
            '```cad-json\n{"entities":[{"type":12}]}\n```',
            '```cad-json\n{"entities":[{"type":"POINT","location":[1,2],"layer":7}]}\n```',
        )
        for markdown in invalid_documents:
            with self.subTest(markdown=markdown):
                with self.assertRaises(ConversionError):
                    cad_entities(markdown)

    def test_normalizes_cad_entity_type_case(self):
        markdown = '```cad-json\n{"entities":[{"type":"point","location":[1,2]}]}\n```'
        self.assertEqual(cad_entities(markdown)[0]["type"], "POINT")

    def test_dxf_markdown_round_trip_preserves_supported_entities(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.dxf"
            markdown = Path(directory) / "drawing.md"
            result = Path(directory) / "result.dxf"
            drawing = ezdxf.new()
            modelspace = drawing.modelspace()
            modelspace.add_line((0, 0), (1, 1))
            modelspace.add_point((2, 3))
            modelspace.add_mtext("Note", dxfattribs={"insert": (4, 5)})
            drawing.saveas(source)

            dxf_to_markdown(source, markdown)
            markdown_to_dxf(markdown, result)

            converted = ezdxf.readfile(result)
            self.assertEqual(
                [entity.dxftype() for entity in converted.modelspace()],
                ["LINE", "POINT", "MTEXT"],
            )

    def test_standalone_round_trip_supports_all_cad_entity_types(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.dxf"
            markdown = Path(directory) / "drawing.md"
            result = Path(directory) / "result.dxf"
            drawing = ezdxf.new()
            modelspace = drawing.modelspace()
            modelspace.add_line((0, 0), (1, 1))
            modelspace.add_circle((2, 2), 1)
            modelspace.add_arc((3, 3), 1, 0, 90)
            modelspace.add_text("Text", dxfattribs={"insert": (4, 4)})
            modelspace.add_mtext("Multi-line", dxfattribs={"insert": (5, 5)})
            modelspace.add_point((6, 6))
            drawing.saveas(source)

            standalone_dxf_to_markdown(source, markdown)
            standalone_markdown_to_dxf(markdown, result)

            converted = ezdxf.readfile(result)
            self.assertEqual(
                [entity.dxftype() for entity in converted.modelspace()],
                ["LINE", "CIRCLE", "ARC", "TEXT", "MTEXT", "POINT"],
            )

    def test_rejects_markdown_without_tables(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "no-table.md"
            output = Path(directory) / "output.xlsx"
            source.write_text("# No table here\n", encoding="utf-8")
            with self.assertRaisesRegex(ConversionError, "No pipe-delimited"):
                markdown_to_xlsx(source, output)

    def test_markdown_table_writes_xlsx(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "tables.md"
            output = Path(directory) / "tables.xlsx"
            source.write_text(
                "| Item | Qty |\n| --- | --- |\n| Pen | 3 |\n\n"
                "| Name | Note |\n| --- | --- |\n| A \\| B | sample |\n",
                encoding="utf-8",
            )
            markdown_to_xlsx(source, output)
            workbook = __import__("openpyxl").load_workbook(output, read_only=False)
            try:
                self.assertEqual(workbook.sheetnames, ["Table 1", "Table 2"])
                self.assertEqual(
                    list(workbook["Table 1"].values),
                    [("Item", "Qty"), ("Pen", "3")],
                )
                self.assertEqual(
                    list(workbook["Table 2"].values),
                    [("Name", "Note"), ("A | B", "sample")],
                )
                self.assertEqual(workbook["Table 1"].freeze_panes, "A2")
                self.assertEqual(workbook["Table 1"].auto_filter.ref, "A1:B2")
            finally:
                workbook.close()

    def test_standalone_markdown_table_writes_xlsx(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "table.md"
            output = Path(directory) / "table.xlsx"
            source.write_text(
                "| Item | Qty |\n| --- | --- |\n| Pen | 3 |\n",
                encoding="utf-8",
            )
            standalone_markdown_to_xlsx(source, output)
            workbook = __import__("openpyxl").load_workbook(output, read_only=False)
            try:
                self.assertEqual(
                    list(workbook.active.values),
                    [("Item", "Qty"), ("Pen", "3")],
                )
            finally:
                workbook.close()

    def test_dxf_to_markdown_writes_structured_cad_json(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.dxf"
            output = Path(directory) / "drawing.md"
            drawing = ezdxf.new()
            drawing.layers.new("Details")
            modelspace = drawing.modelspace()
            modelspace.add_line((0, 0), (1, 1), dxfattribs={"layer": "Details"})
            modelspace.add_circle((2, 2), 3)
            modelspace.add_arc((4, 4), 2, 15, 90)
            modelspace.add_text("Text", dxfattribs={"insert": (5, 5)})
            modelspace.add_mtext("Multi", dxfattribs={"insert": (6, 6)})
            modelspace.add_point((7, 8))
            modelspace.add_lwpolyline([(0, 0), (1, 1)])
            drawing.saveas(source)

            dxf_to_markdown(source, output)
            entities = cad_entities(output.read_text(encoding="utf-8"))

            self.assertEqual(
                [entity["type"] for entity in entities],
                ["LINE", "CIRCLE", "ARC", "TEXT", "MTEXT", "POINT"],
            )
            self.assertEqual(entities[0]["layer"], "Details")
            self.assertIn("start", entities[0])
            self.assertIn("radius", entities[1])
            self.assertEqual(entities[2]["start_angle"], 15)
            self.assertEqual(entities[3]["text"], "Text")
            self.assertEqual(entities[4]["text"], "Multi")
            self.assertIn("location", entities[5])
            content = output.read_text(encoding="utf-8")
            self.assertIn("Supported entities: 6", content)
            self.assertIn("```cad-json", content)

    def test_dxf_to_markdown_reports_invalid_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.dxf"
            output = Path(directory) / "invalid.md"
            source.write_text("not a dxf", encoding="utf-8")
            with self.assertRaisesRegex(ConversionError, "Unable to read DXF"):
                dxf_to_markdown(source, output)

    def test_settings_are_persistent_and_support_dotted_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            settings_file = Path(directory) / "settings.json"
            with patch.dict(
                __import__("os").environ,
                {"DOCTRAN_SETTINGS_FILE": str(settings_file)},
            ):
                settings = load_settings()
                set_setting(settings, "tools.pandoc", "C:/Tools/pandoc.exe")
                set_setting(settings, "gui.remember_last_input_directory", "false")
                save_settings(settings)
                loaded = load_settings()
                self.assertEqual(loaded["tools"]["pandoc"], "C:/Tools/pandoc.exe")
                self.assertFalse(loaded["gui"]["remember_last_input_directory"])

    def test_settings_reject_unknown_keys(self):
        settings = load_settings()
        with self.assertRaises(KeyError):
            set_setting(settings, "tools.unknown", "value")

class DocumentToMarkdownTests(unittest.TestCase):
    def test_supported_documents_write_markitdown_text(self):
        fake_module = ModuleType("markitdown")
        converter = MagicMock()
        converter.convert.return_value = SimpleNamespace(
            text_content="# Extracted\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n"
        )
        setattr(fake_module, "MarkItDown", MagicMock(return_value=converter))

        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            with patch.dict(sys.modules, {"markitdown": fake_module}):
                for extension in (".pdf", ".docx", ".pptx", ".xlsx"):
                    for converter_function in (
                        document_to_markdown,
                        standalone_document_to_markdown,
                    ):
                        with self.subTest(extension=extension, converter=converter_function.__module__):
                            source = directory_path / f"input{extension}"
                            output = directory_path / f"{extension[1:]}-{converter_function.__module__}.md"
                            source.write_bytes(b"document")
                            converter_function(source, output)
                            self.assertTrue(output.read_text(encoding="utf-8").startswith("# Extracted"))
                            converter.convert.assert_called_with(str(source))

    def test_markitdown_failure_is_reported_as_conversion_error(self):
        fake_module = ModuleType("markitdown")
        converter = MagicMock()
        converter.convert.side_effect = ValueError("invalid document")
        setattr(fake_module, "MarkItDown", MagicMock(return_value=converter))

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.pdf"
            output = Path(directory) / "output.md"
            source.write_bytes(b"invalid")
            with patch.dict(sys.modules, {"markitdown": fake_module}):
                with self.assertRaisesRegex(ConversionError, "invalid document"):
                    document_to_markdown(source, output)


class MarkdownToDocumentTests(unittest.TestCase):
    def test_supported_formats_use_pandoc_in_both_versions(self):
        completed = SimpleNamespace(returncode=0, stderr="", stdout="")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.md"
            source.write_text("# Report", encoding="utf-8")

            for extension in (".pdf", ".docx", ".pptx"):
                for converter_function, module_name in (
                    (markdown_to_document, "doctran.cli"),
                    (standalone_markdown_to_document, "doctran_standalone"),
                ):
                    with self.subTest(extension=extension, converter=module_name):
                        output = Path(directory) / f"{module_name.replace('.', '_')}{extension}"
                        with (
                            patch(f"{module_name}.shutil.which", return_value="pandoc.exe"),
                            patch(f"{module_name}.subprocess.run", return_value=completed) as run,
                        ):
                            converter_function(source, output)

                        self.assertEqual(
                            run.call_args.args[0],
                            ["pandoc.exe", str(source), "-o", str(output)],
                        )

    def test_pdf_failure_mentions_required_pdf_engine(self):
        completed = SimpleNamespace(
            returncode=1,
            stderr="pdflatex not found",
            stdout="",
        )
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.md"
            output = Path(directory) / "output.pdf"
            source.write_text("# Report", encoding="utf-8")
            with (
                patch("doctran.cli.shutil.which", return_value="pandoc.exe"),
                patch("doctran.cli.subprocess.run", return_value=completed),
            ):
                with self.assertRaisesRegex(ConversionError, "PDF engine.*LaTeX"):
                    markdown_to_document(source, output)


class DwgConversionTests(unittest.TestCase):
    def test_dxf_to_dwg_uses_libredwg_converter(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.dxf"
            output = Path(directory) / "drawing.dwg"
            source.write_text("DXF", encoding="utf-8")
            completed = SimpleNamespace(returncode=0, stderr="", stdout="")

            with (
                patch("doctran.cli.shutil.which", return_value="dxf2dwg.exe"),
                patch("doctran.cli.subprocess.run", return_value=completed) as run,
            ):
                convert(source, output)

            arguments = run.call_args.args[0]
            self.assertEqual(arguments[0], "dxf2dwg.exe")
            self.assertEqual(arguments[1:3], ["-o", str(output.resolve())])
            self.assertEqual(arguments[3], str(source.resolve()))

    def test_dwg_to_dxf_uses_libredwg_converter(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.dwg"
            output = Path(directory) / "drawing.dxf"
            source.write_text("DWG", encoding="utf-8")
            completed = SimpleNamespace(returncode=0, stderr="", stdout="")

            def create_intermediate_dxf(arguments, **kwargs):
                intermediate = Path(arguments[arguments.index("-o") + 1])
                intermediate.write_text("converted DXF", encoding="utf-8")
                return completed

            with (
                patch("doctran.cli.shutil.which", return_value="dwg2dxf.exe"),
                patch(
                    "doctran.cli.subprocess.run",
                    side_effect=create_intermediate_dxf,
                ) as run,
            ):
                convert(source, output)

            arguments = run.call_args.args[0]
            self.assertEqual(arguments[0], "dwg2dxf.exe")
            self.assertEqual(arguments[1], "-o")
            self.assertEqual(arguments[3], str(source.resolve()))
            self.assertEqual(output.read_text(encoding="utf-8"), "converted DXF")


if __name__ == "__main__":
    unittest.main()