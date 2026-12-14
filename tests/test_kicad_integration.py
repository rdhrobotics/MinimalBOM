"""Integration tests against KiCad 10 demos, XML netlist, PCM zip, and MS Excel."""

import json
import sys
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugins.core.bom_model import BomOptions, build_bom_rows
from plugins.core.sch_reader import extract_from_netlist_xml, extract_from_schematic, find_kicad_cli
from plugins.eeschema_bom_xlsx import export_bom_from_file


SAMPLE_NETLIST_XML = """<?xml version="1.0" encoding="UTF-8"?>
<export version="E">
  <design>
    <source>E:/projects/JAGRUT-150B/JAGRUT-150B.kicad_sch</source>
    <sheet number="1" name="/">
      <title_block>
        <title>JAGRUT-150B</title>
        <company/>
        <rev/>
        <date/>
        <source>JAGRUT-150B.kicad_sch</source>
        <comment number="1" value="Water Level"/>
      </title_block>
    </sheet>
  </design>
  <components>
    <comp ref="C1">
      <value>104PF</value>
      <footprint>Vito Footprint:C_1206_3216Metric-Rectangle</footprint>
    </comp>
    <comp ref="C3">
      <value>104PF</value>
      <footprint>Vito Footprint:C_1206_3216Metric-Rectangle</footprint>
    </comp>
    <comp ref="R1">
      <value>1K</value>
      <footprint>Vito Footprint:R_1206_3216Metric-Rectangle.</footprint>
    </comp>
    <comp ref="R2">
      <value>10E</value>
      <footprint>Resistor_SMD:R_0805_2012Metric</footprint>
    </comp>
    <comp ref="C8">
      <value>100/25</value>
      <footprint>Capacitor_THT:CP_Radial_D5.0mm_P2.50mm</footprint>
    </comp>
    <comp ref="U1">
      <value>78M05</value>
      <footprint>PCM_Package_TO_SOT_SMD_AKL:TO-252-2</footprint>
    </comp>
  </components>
</export>
"""


class TestKiCadIntegration(unittest.TestCase):
    def test_netlist_xml_to_excel(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            xml_path = Path(tmpdir) / "netlist.xml"
            out_xlsx = Path(tmpdir) / "out.xlsx"
            xml_path.write_text(SAMPLE_NETLIST_XML, encoding="utf-8")

            components, meta = extract_from_netlist_xml(xml_path)
            self.assertEqual(meta.get("title"), "JAGRUT-150B")
            self.assertEqual(meta.get("comment1"), "Water Level")

            rows = build_bom_rows(components, BomOptions())
            sizes = {r.value: r.package_size for r in rows}
            self.assertEqual(sizes["104PF"], "1206")
            self.assertEqual(sizes["1K"], "1206")
            self.assertEqual(sizes["10E"], "0805")
            self.assertEqual(sizes["100/25"], "D5mm")
            self.assertEqual(sizes["78M05"], "TO-252")

            result = export_bom_from_file(str(xml_path), str(out_xlsx))
            self.assertTrue(Path(result).is_file())

    def test_kicad10_demo_pcb_and_schematic(self) -> None:
        demo_dir = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos\pic_programmer")
        pcb_path = demo_dir / "pic_programmer.kicad_pcb"
        sch_path = demo_dir / "pic_programmer.kicad_sch"
        if not pcb_path.is_file():
            self.skipTest("KiCad 10 demo files not present")

        try:
            import pcbnew  # type: ignore
        except ImportError:
            self.skipTest("Run with KiCad Python to test pcbnew integration")

        with tempfile.TemporaryDirectory() as tmpdir:
            pcb_xlsx = Path(tmpdir) / "pic_pcb.xlsx"
            export_bom_from_file(str(pcb_path), str(pcb_xlsx))
            self.assertTrue(pcb_xlsx.is_file())
            self.assertGreater(pcb_xlsx.stat().st_size, 1500)

            if find_kicad_cli() and sch_path.is_file():
                comps, tb = extract_from_schematic(sch_path)
                self.assertGreater(len(comps), 20)
                self.assertTrue(tb.get("title"))

    def test_pcm_zip_archive_valid(self) -> None:
        zip_path = ROOT / "dist" / "MinimalBOM-1.0.0.zip"
        self.assertTrue(zip_path.is_file(), "PCM zip not built")
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = set(zf.namelist())
            self.assertIn("metadata.json", names)
            self.assertIn("resources/icon.png", names)
            self.assertIn("plugins/__init__.py", names)
            self.assertIn("plugins/plugin.py", names)
            self.assertIn("plugins/icon.png", names)
            meta = json.loads(zf.read("metadata.json").decode("utf-8"))
            self.assertEqual(meta["name"], "MinimalBOM")
            self.assertEqual(meta["identifier"], "in.rdhrobotics.kicad.minimalbom")
            self.assertEqual(meta["author"]["name"], "rdhrobotics")
            self.assertEqual(meta["type"], "plugin")
            self.assertEqual(meta["versions"][0]["runtime"], "swig")


if __name__ == "__main__":
    unittest.main()
