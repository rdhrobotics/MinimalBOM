"""Unit tests for pure-Python MS Excel (.xlsx) writer."""

import sys
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugins.core.bom_model import BomRow
from plugins.core.xlsx_writer import write_bom_xlsx

_NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


class TestXlsxWriter(unittest.TestCase):
    def test_xlsx_structure_headers_and_xml_escaping(self) -> None:
        rows = [
            BomRow(
                value="104PF & <Special>",
                package="SMD",
                package_size="1206",
                bom="C1, C3, C4, C5, C6, C9, C10, C11, C12",
                qty=9,
            ),
            BomRow(
                value="12V/1W\nZeener",
                package="Through Hole",
                package_size="DO-41",
                bom="D3",
                qty=1,
            ),
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "JAGRUT-150B_BOM.xlsx"
            write_bom_xlsx(
                str(out_file),
                rows,
                title="JAGRUT-150B",
                subtitle="Water Level",
            )
            self.assertTrue(out_file.is_file())

            with zipfile.ZipFile(out_file, "r") as zf:
                names = set(zf.namelist())
                for required in (
                    "[Content_Types].xml",
                    "_rels/.rels",
                    "xl/workbook.xml",
                    "xl/_rels/workbook.xml.rels",
                    "xl/styles.xml",
                    "xl/sharedStrings.xml",
                    "xl/worksheets/sheet1.xml",
                ):
                    self.assertIn(required, names)

                # Parse every XML part to confirm well-formed XML
                for xml_name in names:
                    ET.fromstring(zf.read(xml_name))

                sst_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                strings = [
                    "".join(si.itertext())
                    for si in sst_root.findall("main:si", _NS)
                ]

                sheet_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
                merges = [
                    mc.attrib["ref"]
                    for mc in sheet_root.findall("main:mergeCells/main:mergeCell", _NS)
                ]
                self.assertEqual(merges, ["A1:E1", "A2:E2"])

                def cell_val(ref: str) -> str:
                    cell = sheet_root.find(f".//main:c[@r='{ref}']", _NS)
                    self.assertIsNotNone(cell, f"Missing cell {ref}")
                    v = cell.find("main:v", _NS)
                    self.assertIsNotNone(v)
                    if cell.attrib.get("t") == "s":
                        return strings[int(v.text)]
                    return v.text

                self.assertEqual(cell_val("A1"), "JAGRUT-150B")
                self.assertEqual(cell_val("A2"), "Water Level")
                self.assertEqual(cell_val("A3"), "Value")
                self.assertEqual(cell_val("B3"), "Package")
                self.assertEqual(cell_val("C3"), "Package Size")
                self.assertEqual(cell_val("D3"), "BOM")
                self.assertEqual(cell_val("E3"), "QUT.")

                self.assertEqual(cell_val("A4"), "104PF & <Special>")
                self.assertEqual(cell_val("B4"), "SMD")
                self.assertEqual(cell_val("C4"), "1206")
                self.assertEqual(cell_val("E4"), "9")
                self.assertEqual(cell_val("A5"), "12V/1W\nZeener")
                self.assertEqual(cell_val("B5"), "Through Hole")
                self.assertEqual(cell_val("C5"), "DO-41")
                self.assertEqual(cell_val("E5"), "1")


if __name__ == "__main__":
    unittest.main()
