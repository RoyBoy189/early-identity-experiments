from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkgrel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
_REL_ID_ATTR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


@dataclass(frozen=True)
class ExcelSheetRows:
    sheet_name: str
    headers: list[str]
    rows: list[dict[str, str]]


@dataclass(frozen=True)
class ExcelSheetPreview:
    sheet_name: str
    headers: list[str]
    row_count: int
    preview_rows: list[dict[str, str]]


def _normalize_zip_path(base_path: str, target: str) -> str:
    target_path = PurePosixPath(target.lstrip("/")) if target.startswith("/") else PurePosixPath(base_path).parent / target
    parts = []
    for part in target_path.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return str(PurePosixPath(*parts))


def _column_letters(cell_ref: str) -> str:
    match = re.match(r"([A-Z]+)", (cell_ref or "").upper())
    return match.group(1) if match else ""


def _column_index(column_letters: str) -> int:
    total = 0
    for char in column_letters:
        total = total * 26 + (ord(char) - 64)
    return total


def _read_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    try:
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    strings: list[str] = []
    for item in root.findall("main:si", _NS):
        text = "".join(node.text or "" for node in item.findall(".//main:t", _NS))
        strings.append(text)
    return strings


def _cell_text(cell: ET.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t", "")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//main:is/main:t", _NS)).strip()
    value_node = cell.find("main:v", _NS)
    if value_node is None or value_node.text is None:
        formula_node = cell.find("main:f", _NS)
        return (formula_node.text or "").strip() if formula_node is not None else ""
    raw_value = value_node.text.strip()
    if cell_type == "s":
        try:
            return shared_strings[int(raw_value)].strip()
        except (IndexError, ValueError):
            return raw_value
    if cell_type == "b":
        return "TRUE" if raw_value == "1" else "FALSE"
    return raw_value


def _sheet_rows(root: ET.Element, shared_strings: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in root.findall(".//main:sheetData/main:row", _NS):
        values: dict[str, str] = {}
        for cell in row.findall("main:c", _NS):
            letters = _column_letters(cell.attrib.get("r", ""))
            if not letters:
                continue
            cell_value = _cell_text(cell, shared_strings)
            if cell_value:
                values[letters] = cell_value
        if values:
            rows.append(values)
    return rows


def _headers_from_first_row(row_values: dict[str, str]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for letters, value in sorted(row_values.items(), key=lambda item: _column_index(item[0])):
        headers[letters] = value.strip() or f"Column {letters}"
    return headers


def _row_dict(row_values: dict[str, str], headers: dict[str, str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for letters, value in sorted(row_values.items(), key=lambda item: _column_index(item[0])):
        header = headers.get(letters) or f"Column {letters}"
        cleaned = value.strip()
        if cleaned:
            values[header] = cleaned
    return values


def _load_xlsx_rows_from_archive(archive: zipfile.ZipFile) -> list[ExcelSheetRows]:
    workbook_root = ET.fromstring(archive.read("xl/workbook.xml"))
    rels_root = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    relationships = {
        rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
        for rel in rels_root.findall("pkgrel:Relationship", _NS)
    }
    shared_strings = _read_shared_strings(archive)
    sheets: list[ExcelSheetRows] = []
    for sheet in workbook_root.findall("main:sheets/main:sheet", _NS):
        rel_id = sheet.attrib.get(_REL_ID_ATTR, "")
        target = relationships.get(rel_id, "")
        if not target:
            continue
        sheet_path = _normalize_zip_path("xl/workbook.xml", target)
        sheet_root = ET.fromstring(archive.read(sheet_path))
        raw_rows = _sheet_rows(sheet_root, shared_strings)
        if not raw_rows:
            continue
        header_map = _headers_from_first_row(raw_rows[0])
        rows = [_row_dict(row_values, header_map) for row_values in raw_rows[1:]]
        rows = [row for row in rows if row]
        if not rows:
            continue
        sheets.append(
            ExcelSheetRows(
                sheet_name=sheet.attrib.get("name", "Sheet"),
                headers=[header_map[key] for key in sorted(header_map, key=_column_index)],
                rows=rows,
            )
        )
    return sheets


def load_xlsx_rows(path: Path | str) -> list[ExcelSheetRows]:
    workbook_path = Path(path)
    with zipfile.ZipFile(workbook_path) as archive:
        return _load_xlsx_rows_from_archive(archive)


def load_xlsx_rows_from_bytes(data: bytes) -> list[ExcelSheetRows]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return _load_xlsx_rows_from_archive(archive)


def describe_xlsx_bytes(data: bytes, *, preview_row_limit: int = 3) -> list[ExcelSheetPreview]:
    return [
        ExcelSheetPreview(
            sheet_name=sheet.sheet_name,
            headers=list(sheet.headers),
            row_count=len(sheet.rows),
            preview_rows=list(sheet.rows[:preview_row_limit]),
        )
        for sheet in load_xlsx_rows_from_bytes(data)
    ]


__all__ = [
    "ExcelSheetPreview",
    "ExcelSheetRows",
    "describe_xlsx_bytes",
    "load_xlsx_rows",
    "load_xlsx_rows_from_bytes",
]
