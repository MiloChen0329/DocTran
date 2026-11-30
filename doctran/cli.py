"""Command-line document and CAD conversion entry point."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .settings import load_settings, resolved_tool, settings_path, set_setting, save_settings, reset_settings


class ConversionError(Exception):
    """Raised when an input cannot be converted with the available tools."""


CAD_ENTITY_TYPES = {"LINE", "CIRCLE", "ARC", "TEXT", "MTEXT", "POINT"}
CAD_ENTITY_REQUIRED_FIELDS = {
    "LINE": {"start", "end"},
    "CIRCLE": {"center", "radius"},
    "ARC": {"center", "radius", "start_angle", "end_angle"},
    "TEXT": {"text", "insert"},
    "MTEXT": {"text", "insert"},
    "POINT": {"location"},
}
DOCUMENT_INPUT_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx"}
PANDOC_OUTPUT_EXTENSIONS = {".pdf", ".docx", ".pptx"}


def markdown_tables(markdown: str) -> list[list[list[str]]]:
    """Parse pipe-delimited Markdown tables into rows of cell values."""
    lines = markdown.splitlines()
    tables: list[list[list[str]]] = []
    index = 0
    while index < len(lines) - 1:
        if "|" not in lines[index] or "|" not in lines[index + 1]:
            index += 1
            continue
        delimiter = lines[index + 1].strip().strip("|").split("|")
        if not delimiter or not all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell) for cell in delimiter):
            index += 1
            continue

        rows = [_table_row(lines[index])]
        column_count = len(delimiter)
        if len(rows[0]) != column_count:
            index += 1
            continue
        index += 2
        while index < len(lines) and "|" in lines[index] and lines[index].strip():
            row = _table_row(lines[index])
            rows.append((row + [""] * column_count)[:column_count])
            index += 1
        tables.append(rows)
    return tables


def _table_row(line: str) -> list[str]:
    content = line.strip().strip("|")
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for character in content:
        if escaped:
            current.append(character)
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(character)
    if escaped:
        current.append("\\")
    cells.append("".join(current).strip())
    return cells


def cad_entities(markdown: str) -> list[dict[str, Any]]:
    """Read and validate the first structured CAD block in Markdown."""
    match = re.search(r"```cad-json\s*(.*?)```", markdown, re.DOTALL | re.IGNORECASE)
    if not match:
        raise ConversionError("Markdown must contain a ```cad-json``` block.")
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as error:
        raise ConversionError(f"Invalid cad-json: {error}") from error

    entities = payload.get("entities") if isinstance(payload, dict) else None
    if not isinstance(entities, list):
        raise ConversionError("cad-json must contain an 'entities' array.")
    for entity in entities:
        if not isinstance(entity, dict):
            raise ConversionError("Each cad-json entity must be an object.")
        kind = entity.get("type")
        if not isinstance(kind, str) or kind.upper() not in CAD_ENTITY_TYPES:
            raise ConversionError(
                "cad-json entity types supported: LINE, CIRCLE, ARC, TEXT, MTEXT, POINT."
            )
        normalized_kind = kind.upper()
        missing = CAD_ENTITY_REQUIRED_FIELDS[normalized_kind] - entity.keys()
        if missing:
            raise ConversionError(
                f"Invalid {normalized_kind} entity: missing fields {', '.join(sorted(missing))}."
            )
        if "layer" in entity and not isinstance(entity["layer"], str):
            raise ConversionError(f"Invalid {normalized_kind} entity: 'layer' must be a string.")
        entity["type"] = normalized_kind
    return entities


def _require_dependency(module_name: str, package_name: str) -> Any:
    try:
        return __import__(module_name)
    except ImportError as error:
        raise ConversionError(
            f"Missing dependency '{package_name}'. Run: python -m pip install -e ."
        ) from error


def _run_tool(command: str, *arguments: str) -> None:
    executable = shutil.which(resolved_tool(command))
    if not executable:
        raise ConversionError(f"Required command '{command}' was not found on PATH.")
    result = subprocess.run([executable, *arguments], capture_output=True, text=True)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ConversionError(f"{command} failed: {detail}")


def dxf_to_markdown(source: Path, output: Path) -> None:
    ezdxf = _require_dependency("ezdxf", "ezdxf")
    try:
        drawing = ezdxf.readfile(source)
    except Exception as error:
        raise ConversionError(
            f"Unable to read DXF '{source.name}': {error}"
        ) from error
    entities: list[dict[str, Any]] = []
    for entity in drawing.modelspace():
        kind = entity.dxftype()
        if kind not in CAD_ENTITY_TYPES:
            continue
        item: dict[str, Any] = {"type": kind, "layer": entity.dxf.layer}
        if kind == "LINE":
            item.update(start=list(entity.dxf.start), end=list(entity.dxf.end))
        elif kind in {"CIRCLE", "ARC"}:
            item.update(center=list(entity.dxf.center), radius=entity.dxf.radius)
            if kind == "ARC":
                item.update(start_angle=entity.dxf.start_angle, end_angle=entity.dxf.end_angle)
        elif kind == "TEXT":
            item.update(text=entity.dxf.text, insert=list(entity.dxf.insert))
        elif kind == "MTEXT":
            item.update(text=entity.text, insert=list(entity.dxf.insert))
        elif kind == "POINT":
            item.update(location=list(entity.dxf.location))
        entities.append(item)

    payload = json.dumps({"entities": entities}, ensure_ascii=False, indent=2)
    output.write_text(
        f"# CAD drawing: {source.stem}\n\n"
        f"Supported entities: {len(entities)}\n\n"
        f"```cad-json\n{payload}\n```\n",
        encoding="utf-8",
    )


def markdown_to_dxf(source: Path, output: Path) -> None:
    ezdxf = _require_dependency("ezdxf", "ezdxf")
    entities = cad_entities(source.read_text(encoding="utf-8-sig"))
    drawing = ezdxf.new()
    modelspace = drawing.modelspace()
    for item in entities:
        kind = item["type"].upper()
        layer = str(item.get("layer", "0"))
        if layer not in drawing.layers:
            drawing.layers.new(layer)
        attributes = {"layer": layer}
        try:
            if kind == "LINE":
                modelspace.add_line(item["start"], item["end"], dxfattribs=attributes)
            elif kind == "CIRCLE":
                modelspace.add_circle(item["center"], float(item["radius"]), dxfattribs=attributes)
            elif kind == "ARC":
                modelspace.add_arc(
                    item["center"], float(item["radius"]), float(item["start_angle"]),
                    float(item["end_angle"]), dxfattribs=attributes,
                )
            elif kind == "TEXT":
                modelspace.add_text(str(item["text"]), dxfattribs={**attributes, "insert": item["insert"]})
            elif kind == "MTEXT":
                modelspace.add_mtext(str(item["text"]), dxfattribs={**attributes, "insert": item["insert"]})
            else:
                modelspace.add_point(item["location"], dxfattribs=attributes)
        except (KeyError, TypeError, ValueError) as error:
            raise ConversionError(f"Invalid {kind} entity: {error}") from error
    drawing.saveas(output)


def markdown_to_xlsx(source: Path, output: Path) -> None:
    openpyxl = _require_dependency("openpyxl", "openpyxl")
    tables = markdown_tables(source.read_text(encoding="utf-8-sig"))
    if not tables:
        raise ConversionError("No pipe-delimited Markdown table was found.")
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    for index, rows in enumerate(tables, start=1):
        sheet = workbook.create_sheet(f"Table {index}")
        for row in rows:
            sheet.append(row)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    workbook.save(output)


def document_to_markdown(source: Path, output: Path) -> None:
    """Extract text and tables from an Office/PDF document with MarkItDown."""
    try:
        from markitdown import MarkItDown
    except ImportError as error:
        raise ConversionError(
            "MarkItDown is missing. Run: python -m pip install -e ."
        ) from error

    try:
        result = MarkItDown().convert(str(source))
    except Exception as error:
        raise ConversionError(
            f"MarkItDown failed to convert '{source.name}': {error}"
        ) from error

    content = getattr(result, "text_content", None)
    if not isinstance(content, str):
        raise ConversionError("MarkItDown returned no Markdown text content.")
    output.write_text(content, encoding=load_settings()["conversion"]["markdown_encoding"])


def markdown_to_document(source: Path, output: Path) -> None:
    """Convert Markdown to a Pandoc-supported document format."""
    arguments = [str(source), "-o", str(output)]
    pdf_engine = str(load_settings()["tools"]["pdf_engine"]).strip()
    if output.suffix.lower() == ".pdf" and pdf_engine:
        arguments.extend(["--pdf-engine", pdf_engine])
    try:
        _run_tool("pandoc", *arguments)
    except ConversionError as error:
        if output.suffix.lower() == ".pdf":
            raise ConversionError(
                f"Pandoc failed to create PDF; ensure a PDF engine such as LaTeX "
                f"is installed and available on PATH: {error}"
            ) from error
        raise


def convert(source: Path, output: Path) -> None:
    source = source.resolve()
    output = output.resolve()
    if not source.is_file():
        raise ConversionError(f"Input file does not exist: {source}")
    if source == output:
        raise ConversionError("Input and output paths must be different.")
    output.parent.mkdir(parents=True, exist_ok=True)
    source_ext = source.suffix.lower()
    output_ext = output.suffix.lower()

    if source_ext == ".dwg":
        with tempfile.TemporaryDirectory() as temporary_directory:
            dxf = Path(temporary_directory) / f"{source.stem}.dxf"
            _run_tool("dwg2dxf", "-o", str(dxf), str(source))
            if output_ext == ".dxf":
                shutil.copy2(dxf, output)
            else:
                convert(dxf, output)
        return

    if output_ext == ".dwg":
        if source_ext == ".md":
            with tempfile.TemporaryDirectory() as temporary_directory:
                dxf = Path(temporary_directory) / f"{source.stem}.dxf"
                markdown_to_dxf(source, dxf)
                _run_tool("dxf2dwg", "-o", str(output), str(dxf))
            return
        if source_ext != ".dxf":
            raise ConversionError("DWG output is available from Markdown or DXF input only.")
        _run_tool("dxf2dwg", "-o", str(output), str(source))
        return

    if source_ext == ".dxf" and output_ext == ".md":
        dxf_to_markdown(source, output)
        return
    if source_ext == ".dxf" and output_ext == ".dxf":
        shutil.copy2(source, output)
        return
    if source_ext == ".md" and output_ext == ".dxf":
        markdown_to_dxf(source, output)
        return
    if source_ext == ".md" and output_ext == ".xlsx":
        markdown_to_xlsx(source, output)
        return
    if source_ext == ".md" and output_ext in PANDOC_OUTPUT_EXTENSIONS:
        markdown_to_document(source, output)
        return
    if output_ext == ".md" and source_ext in DOCUMENT_INPUT_EXTENSIONS:
        document_to_markdown(source, output)
        return

    raise ConversionError(f"Unsupported conversion: {source_ext or '(no extension)'} to {output_ext or '(no extension)'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert documents and basic CAD entities locally.")
    parser.add_argument("input", type=Path, nargs="?", help="input document or drawing")
    parser.add_argument("-o", "--output", type=Path, help="output path; extension selects format")
    parser.add_argument("--settings", action="store_true", help="print current user settings as JSON")
    parser.add_argument("--settings-path", action="store_true", help="print the user settings file path")
    parser.add_argument("--set", action="append", metavar="KEY=VALUE", help="set a dotted setting, for example tools.pandoc=C:/pandoc.exe")
    parser.add_argument("--reset-settings", action="store_true", help="reset settings to defaults")
    arguments = parser.parse_args()
    try:
        if arguments.settings_path:
            print(settings_path())
            return
        if arguments.reset_settings:
            path = reset_settings()
            print(f"Settings reset: {path}")
            return
        if arguments.set:
            settings = load_settings()
            for assignment in arguments.set:
                if "=" not in assignment:
                    raise ConversionError(f"Invalid setting assignment: {assignment}")
                key, value = assignment.split("=", 1)
                try:
                    set_setting(settings, key.strip(), value.strip())
                except (KeyError, ValueError) as error:
                    raise ConversionError(str(error)) from error
            path = save_settings(settings)
            print(f"Settings saved: {path}")
            return
        if arguments.settings:
            print(json.dumps(load_settings(), ensure_ascii=False, indent=2))
            return
        if arguments.input is None or arguments.output is None:
            parser.error("input and --output are required for conversion")
        convert(arguments.input, arguments.output)
    except (ConversionError, OSError, subprocess.SubprocessError, ValueError) as error:
        print(f"doctran: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()