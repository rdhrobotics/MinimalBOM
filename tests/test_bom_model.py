"""Unit tests for BOM grouping, filtering, and natural sorting."""

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugins.core.bom_model import BomComponent, BomOptions, build_bom_rows


class TestBomModel(unittest.TestCase):
    def test_grouping_natural_sort_and_filtering(self) -> None:
        comps = [
            BomComponent(reference="R10", value="10K", footprint="Vito Footprint:R_1206_3216Metric-Rectangle."),
            BomComponent(reference="R2", value="10K", footprint="Vito Footprint:R_1206_3216Metric-Rectangle."),
            BomComponent(reference="R1", value="10K", footprint="Resistor_SMD:R_0805_2012Metric"),
            BomComponent(reference="C1", value="100nF", footprint="Vito Footprint:C_1206_3216Metric-Rectangle"),
            BomComponent(reference="C8", value="100/25", footprint="Capacitor_THT:CP_Radial_D5.0mm_P2.50mm"),
            BomComponent(reference="R99", value="DNP_PART", footprint="Resistor_SMD:R_0805_2012Metric", dnp=True),
            BomComponent(reference="TP1", value="TestPoint", footprint="TestPoint:TestPoint_THTPad_2.5x2.5mm_Drill1.2mm", exclude_from_bom=True),
        ]

        rows = build_bom_rows(comps, BomOptions())
        self.assertEqual(len(rows), 4)

        # Default sort: SMD first (C1, R1, R2+R10), then Through Hole (C8)
        self.assertEqual(rows[0].value, "100nF")
        self.assertEqual(rows[0].package, "SMD")
        self.assertEqual(rows[0].package_size, "1206")
        self.assertEqual(rows[0].bom, "C1")
        self.assertEqual(rows[0].qty, 1)

        # R1 (0805) is kept separate from R2, R10 (1206)
        self.assertEqual(rows[1].value, "10K")
        self.assertEqual(rows[1].package_size, "0805")
        self.assertEqual(rows[1].bom, "R1")

        self.assertEqual(rows[2].value, "10K")
        self.assertEqual(rows[2].package_size, "1206")
        self.assertEqual(rows[2].bom, "R2, R10")
        self.assertEqual(rows[2].qty, 2)

        self.assertEqual(rows[3].value, "100/25")
        self.assertEqual(rows[3].package, "Through Hole")
        self.assertEqual(rows[3].package_size, "D5mm")
        self.assertEqual(rows[3].bom, "C8")

    def test_include_dnp_when_disabled(self) -> None:
        comps = [
            BomComponent(reference="R1", value="10K", footprint="Resistor_SMD:R_0603_1608Metric", dnp=True),
        ]
        rows = build_bom_rows(comps, BomOptions(exclude_dnp=False))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].qty, 1)


if __name__ == "__main__":
    unittest.main()
