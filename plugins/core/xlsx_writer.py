"""Zero-dependency pure-Python MS Excel (.xlsx) generator matching the BOM layout."""

from __future__ import annotations

import math
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape
import zipfile

from .bom_model import BomRow

DEFAULT_HEADERS: Tuple[str, str, str, str, str] = (
    "Value",
    "Package",
    "Package Size",
    "BOM",
    "QUT.",
)

# XML 1.0 forbids control characters other than \t, \n, \r
_INVALID_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _clean_xml_text(text: str) -> str:
    return _INVALID_XML_CHARS_RE.sub("", text or "")


def _estimate_wrapped_lines(text: str, col_width: float) -> int:
    """Estimate number of rendered lines in Excel for a wrapped text cell."""
    if not text:
        return 1
    usable_chars = max(4, int(col_width * 0.90))
    total_lines = 0
    for paragraph in text.splitlines() or [""]:
        if not paragraph:
            total_lines += 1
            continue
        words = paragraph.split(" ")
        line_len = 0
        lines = 1
        for word in words:
            wlen = len(word)
            if line_len == 0:
                if wlen > usable_chars:
                    extra = math.ceil(wlen / usable_chars) - 1
                    lines += extra
                    line_len = wlen % usable_chars or usable_chars
                else:
                    line_len = wlen
            elif line_len + 1 + wlen <= usable_chars:
                line_len += 1 + wlen
            else:
                lines += 1
                if wlen > usable_chars:
                    extra = math.ceil(wlen / usable_chars) - 1
                    lines += extra
                    line_len = wlen % usable_chars or usable_chars
                else:
                    line_len = wlen
        total_lines += lines
    return max(1, total_lines)


def _compute_column_widths(
    rows: Sequence[BomRow],
    headers: Tuple[str, str, str, str, str],
) -> List[float]:
    """Compute clean column widths matching the reference BOM proportions."""
    max_val = max([len(headers[0])] + [max((len(p) for p in r.value.splitlines()), default=0) for r in rows])
    max_pkg = max([len(headers[1])] + [len(r.package) for r in rows])
    max_size = max([len(headers[2])] + [len(r.package_size) for r in rows])
    max_qty = max([len(headers[4])] + [len(str(r.qty)) for r in rows])

    col_a = min(max(float(max_val) + 3.0, 16.0), 30.0)
    col_b = min(max(float(max_pkg) + 3.0, 14.0), 20.0)
    col_c = min(max(float(max_size) + 3.0, 14.0), 24.0)
    # BOM column intentionally wraps at ~36 chars like the reference sheet, or wider if very long list
    max_bom_len = max([len(headers[3])] + [len(r.bom) for r in rows])
    col_d = 36.0 if max_bom_len <= 120 else min(46.0, max(36.0, max_bom_len / 3.0))
    col_e = min(max(float(max_qty) + 3.5, 8.5), 14.0)

    return [round(col_a, 2), round(col_b, 2), round(col_c, 2), round(col_d, 2), round(col_e, 2)]


class _SharedStrings:
    """Deduplicating shared strings table for xl/sharedStrings.xml."""

    def __init__(self) -> None:
        self._index: Dict[str, int] = {}
        self._items: List[str] = []

    def add(self, text: str) -> int:
        cleaned = _clean_xml_text(text)
        idx = self._index.get(cleaned)
        if idx is None:
            idx = len(self._items)
            self._items.append(cleaned)
            self._index[cleaned] = idx
        return idx

    def to_xml(self) -> str:
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'count="{len(self._items)}" uniqueCount="{len(self._items)}">',
        ]
        for s in self._items:
            escaped = escape(s)
            if s != s.strip() or "\n" in s:
                parts.append(f'<si><t xml:space="preserve">{escaped}</t></si>')
            else:
                parts.append(f"<si><t>{escaped}</t></si>")
        parts.append("</sst>")
        return "".join(parts)


def _build_styles_xml() -> str:
    """Build xl/styles.xml with exact fonts, borders, and alignments.

    Style indices (cellXfs):
      0: Default Calibri 11pt, no border
      1: Title (Row 1) - Calibri 18pt Bold, center/center, no border
      2: Subtitle (Row 2) - Calibri 11pt Regular, left/top, no border
      3: Table Header (Row 3) - Calibri 12pt Bold, center/center, medium top/bottom, thin left/right
      4: Data Text Left (Value, BOM) - Calibri 11pt Regular, left/center, wrap, thin all borders
      5: Data Text Center (Package, Package Size) - Calibri 11pt Regular, center/center, wrap, thin all borders
      6: Data Qty Center (QUT.) - Calibri 11pt Regular, center/center, thin all borders, integer format
    """
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="3">
    <font>
      <sz val="11"/>
      <color rgb="FF000000"/>
      <name val="Calibri"/>
      <family val="2"/>
    </font>
    <font>
      <b/>
      <sz val="18"/>
      <color rgb="FF000000"/>
      <name val="Calibri"/>
      <family val="2"/>
    </font>
    <font>
      <b/>
      <sz val="12"/>
      <color rgb="FF000000"/>
      <name val="Calibri"/>
      <family val="2"/>
    </font>
  </fonts>
  <fills count="2">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
  </fills>
  <borders count="3">
    <border>
      <left/><right/><top/><bottom/><diagonal/>
    </border>
    <border>
      <left style="thin"><color rgb="FF000000"/></left>
      <right style="thin"><color rgb="FF000000"/></right>
      <top style="medium"><color rgb="FF000000"/></top>
      <bottom style="medium"><color rgb="FF000000"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="thin"><color rgb="FF000000"/></left>
      <right style="thin"><color rgb="FF000000"/></right>
      <top style="thin"><color rgb="FF000000"/></top>
      <bottom style="thin"><color rgb="FF000000"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="7">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">
      <alignment horizontal="left" vertical="top"/>
    </xf>
    <xf numFmtId="0" fontId="2" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="2" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="left" vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="2" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="1" fontId="0" fillId="0" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center"/>
    </xf>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
  <dxfs count="0"/>
  <tableStyles count="0" defaultTableStyle="TableStyleMedium2" defaultPivotStyle="PivotStyleLight16"/>
</styleSheet>
"""


def write_bom_xlsx(
    output_path: str,
    rows: Iterable[BomRow],
    *,
    title: str = "",
    subtitle: str = "",
    headers: Tuple[str, str, str, str, str] = DEFAULT_HEADERS,
    sheet_name: str = "BOM",
    show_gridlines: bool = False,
) -> str:
    """Write BOM rows to a formatted MS Excel (.xlsx) workbook.

    Layout:
      Row 1: Merged A1:E1 centered bold Title (e.g. JAGRUT-150B)
      Row 2: Merged A2:E2 left-aligned Subtitle (e.g. Water Level)
      Row 3: Table headers: Value | Package | Package Size | BOM | QUT.
      Row 4+: Grouped BOM data rows with black cell grid borders & wrapped text
    """
    row_list = list(rows)
    col_widths = _compute_column_widths(row_list, headers)
    sst = _SharedStrings()

    clean_title = _clean_xml_text(title).strip()
    clean_subtitle = _clean_xml_text(subtitle).strip()

    sheet_rows: List[str] = []

    # Row 1: Board / Project Title (A1:E1 merged)
    t_idx = sst.add(clean_title)
    row1_cells = [f'<c r="A1" t="s" s="1"><v>{t_idx}</v></c>']
    for col_letter in ("B", "C", "D", "E"):
        row1_cells.append(f'<c r="{col_letter}1" s="1"/>')
    sheet_rows.append(
        f'<row r="1" ht="28" customHeight="1">{"".join(row1_cells)}</row>'
    )

    # Row 2: Subtitle / Board Description (A2:E2 merged)
    s_idx = sst.add(clean_subtitle)
    row2_ht = "22" if clean_subtitle else "10"
    row2_cells = [f'<c r="A2" t="s" s="2"><v>{s_idx}</v></c>']
    for col_letter in ("B", "C", "D", "E"):
        row2_cells.append(f'<c r="{col_letter}2" s="2"/>')
    sheet_rows.append(
        f'<row r="2" ht="{row2_ht}" customHeight="1">{"".join(row2_cells)}</row>'
    )

    # Row 3: Column Headers
    header_cells = []
    for col_letter, label in zip(("A", "B", "C", "D", "E"), headers):
        h_idx = sst.add(label)
        header_cells.append(f'<c r="{col_letter}3" t="s" s="3"><v>{h_idx}</v></c>')
    sheet_rows.append(
        f'<row r="3" ht="24" customHeight="1">{"".join(header_cells)}</row>'
    )

    # Row 4+: BOM Component Rows
    for offset, bom_row in enumerate(row_list):
        r_num = 4 + offset
        val_idx = sst.add(bom_row.value)
        pkg_idx = sst.add(bom_row.package)
        size_idx = sst.add(bom_row.package_size)
        refs_idx = sst.add(bom_row.bom)

        lines_a = _estimate_wrapped_lines(bom_row.value, col_widths[0])
        lines_b = _estimate_wrapped_lines(bom_row.package, col_widths[1])
        lines_c = _estimate_wrapped_lines(bom_row.package_size, col_widths[2])
        lines_d = _estimate_wrapped_lines(bom_row.bom, col_widths[3])
        max_lines = max(lines_a, lines_b, lines_c, lines_d)
        row_ht = max(19.0, round(max_lines * 15.0 + 4.0, 1))

        cells_xml = (
            f'<c r="A{r_num}" t="s" s="4"><v>{val_idx}</v></c>'
            f'<c r="B{r_num}" t="s" s="5"><v>{pkg_idx}</v></c>'
            f'<c r="C{r_num}" t="s" s="5"><v>{size_idx}</v></c>'
            f'<c r="D{r_num}" t="s" s="4"><v>{refs_idx}</v></c>'
            f'<c r="E{r_num}" t="n" s="6"><v>{int(bom_row.qty)}</v></c>'
        )
        sheet_rows.append(
            f'<row r="{r_num}" ht="{row_ht}" customHeight="1">{cells_xml}</row>'
        )

    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(col_widths, start=1)
    )
    grid_attr = ' showGridLines="1"' if show_gridlines else ' showGridLines="0"'
    safe_sheet_name = escape(_clean_xml_text(sheet_name)[:31] or "BOM")

    last_row = 3 + len(row_list)
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
        f'<dimension ref="A1:E{last_row}"/>'
        f'<sheetViews><sheetView tabSelected="1" workbookViewId="0"{grid_attr}/></sheetViews>'
        '<sheetFormatPr defaultRowHeight="19"/>'
        f'<cols>{cols_xml}</cols>'
        f'<sheetData>{"".join(sheet_rows)}</sheetData>'
        '<mergeCells count="2">'
        '<mergeCell ref="A1:E1"/>'
        '<mergeCell ref="A2:E2"/>'
        '</mergeCells>'
        '<pageMargins left="0.5" right="0.5" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>'
        '<pageSetup orientation="portrait" fitToWidth="1" fitToHeight="0"/>'
        '</worksheet>'
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/xl/sharedStrings.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        '</Types>'
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '</Relationships>'
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<workbookPr/>'
        '<bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="14000"/></bookViews>'
        '<sheets>'
        f'<sheet name="{safe_sheet_name}" sheetId="1" r:id="rId1"/>'
        '</sheets></workbook>'
    )

    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        '<Relationship Id="rId3" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" '
        'Target="sharedStrings.xml"/>'
        '</Relationships>'
    )

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels_xml.encode("utf-8"))
        zf.writestr("xl/workbook.xml", workbook_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml.encode("utf-8"))
        zf.writestr("xl/styles.xml", _build_styles_xml().encode("utf-8"))
        zf.writestr("xl/sharedStrings.xml", sst.to_xml().encode("utf-8"))
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml.encode("utf-8"))

    return output_path
