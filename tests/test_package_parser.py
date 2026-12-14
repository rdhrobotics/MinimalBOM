"""Unit tests for minimal Package Size extraction and Package classification."""

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugins.core.package_parser import classify_package, extract_package_size


class TestExtractPackageSize(unittest.TestCase):
    def test_chip_imperial_codes_ignore_metric_suffix(self) -> None:
        cases = {
            "Vito Footprint:C_1206_3216Metric-Rectangle": "1206",
            "Vito Footprint:R_1206_3216Metric-Rectangle.": "1206",
            "Resistor_SMD:R_0805_2012Metric": "0805",
            "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder": "0805",
            "Capacitor_SMD:C_0603_1608Metric": "0603",
            "Resistor_SMD:R_0402_1005Metric": "0402",
            "Resistor_SMD:R_0201_0603Metric": "0201",
            "Resistor_SMD:R_01005_0402Metric": "01005",
            "Resistor_SMD:R_2512_6332Metric": "2512",
            "Diode_SMD:D_1210_3225Metric": "1210",
            "LED_SMD:LED_0805_2012Metric": "0805",
            "LED_SMD:LED_1206_3216Metric_ReverseMount_Hole1.8x2.4mm": "1206",
            "Custom:R0603": "0603",
            "Custom:C0402": "0402",
            "Resistor_SMD:R_Array_Convex_4x0603": "4x0603",
        }
        for fp, expected in cases.items():
            with self.subTest(fp=fp):
                self.assertEqual(extract_package_size(fp), expected)

    def test_metric_only_chip_conversion(self) -> None:
        self.assertEqual(extract_package_size("Custom:R_1608Metric"), "0603")
        self.assertEqual(extract_package_size("Custom:C_2012Metric"), "0805")
        self.assertEqual(extract_package_size("Custom:R_3216Metric"), "1206")

    def test_ic_sot_to_diode_packages(self) -> None:
        cases = {
            "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm": "SOIC-8",
            "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm": "SOIC-16W",
            "Package_SO:Diodes_SO-8EP": "SO-8",
            "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm": "TSSOP-20",
            "Package_SO:ETSSOP-20-1EP_4.4x6.5mm_P0.65mm_EP3x4.2mm": "ETSSOP-20",
            "Package_SO:MSOP-8_3x3mm_P0.65mm": "MSOP-8",
            "Package_QFP:LQFP-48_7x7mm_P0.5mm": "LQFP-48",
            "Package_QFP:LQFP-100-1EP_14x14mm_P0.5mm_EP6.9x6.9mm_ThermalVias": "LQFP-100",
            "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm": "QFN-32",
            "Package_DFN_QFN:DFN-8-1EP_3x3mm_P0.5mm": "DFN-8",
            "Package_DIP:DIP-8_W7.62mm_Socket": "DIP-8",
            "Package_BGA:LFBGA-256_17x17mm_Layout16x16_P1.0mm": "LFBGA-256",
            "Package_TO_SOT_SMD:SOT-23": "SOT-23",
            "Package_TO_SOT_SMD:SOT-23-3": "SOT-23",
            "Package_TO_SOT_SMD:SOT-23-5_HandSoldering": "SOT-23-5",
            "Package_TO_SOT_SMD:SOT-223-3_TabPin2": "SOT-223",
            "Package_TO_SOT_SMD:SOT-89-3": "SOT-89",
            "PCM_Package_TO_SOT_SMD_AKL:TO-252-2": "TO-252",
            "Package_TO_SOT_SMD:TO-263-3_TabPin2": "TO-263",
            "Package_TO_SOT_SMD:TO-252-5_TabPin3": "TO-252-5",
            "Package_TO_SOT_THT:TO-220-3_Vertical": "TO-220",
            "Package_TO_SOT_THT:TO-92_Inline": "TO-92",
            "Diode_SMD:D_SOD-123": "SOD-123",
            "Diode_SMD:D_SMA_Handsoldering": "SMA",
            "Diode_SMD:Diode_Bridge_Vishay_MBLS": "MBLS",
            "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal": "DO-35",
            "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal": "DO-41",
        }
        for fp, expected in cases.items():
            with self.subTest(fp=fp):
                self.assertEqual(extract_package_size(fp), expected)

    def test_tht_connectors_leds_and_switches(self) -> None:
        cases = {
            "KiCad_Footprints:R_Axial_DIN0411_L9.9mm_D3.6mm_P15.24mm_Horizontal": "DIN0411",
            "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal": "DIN0207",
            "Capacitor_THT:CP_Radial_D5.0mm_P2.50mm": "D5mm",
            "Capacitor_THT:CP_Radial_D8.0mm_P5.00mm": "D8mm",
            "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm": "D6.3mm",
            "Capacitor_THT:CP_Axial_L18.0mm_D6.5mm_P25.00mm_Horizontal": "6.5x18mm",
            "LED_THT:LED_D3.0mm": "3mm",
            "LED_THT:LED_D5.0mm-3": "5mm",
            "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical": "1x4 2.54mm",
            "Connector_PinSocket_2.54mm:PinSocket_2x05_P2.54mm_Vertical": "2x5 2.54mm",
            "Connector_USB:USB_C_Receptacle_GCT_USB4085": "USB-C",
            "Button_Switch_THT:SW_Push_1P1T_NO_6x6mm_H9.5mm": "6x6mm",
            "Custom:SW_Push_12x12x4.3": "12x12x4.3mm",
            "TestPoint:TestPoint_THTPad_2.5x2.5mm_Drill1.2mm": "2.5x2.5mm",
            "MountingHole:MountingHole_3.2mm_M3": "M3",
            "Crystal:Crystal_HC49-4H_Vertical": "HC49",
        }
        for fp, expected in cases.items():
            with self.subTest(fp=fp):
                self.assertEqual(extract_package_size(fp), expected)

    def test_custom_overrides(self) -> None:
        overrides = {"Vito Footprint:C_1206_3216Metric-Rectangle": "1206-HV"}
        self.assertEqual(
            extract_package_size("Vito Footprint:C_1206_3216Metric-Rectangle", overrides=overrides),
            "1206-HV",
        )


class TestClassifyPackage(unittest.TestCase):
    def test_attrs_and_pads_priority(self) -> None:
        # Explicit FP_SMD=2 overrides ambiguous names
        self.assertEqual(classify_package("Custom:MyFootprint", fp_attrs=2), "SMD")
        # Explicit FP_THROUGH_HOLE=1
        self.assertEqual(classify_package("Custom:MyFootprint", fp_attrs=1), "Through Hole")
        # Unspecified attrs -> inspect pad types
        self.assertEqual(classify_package("Custom:MyPart", fp_attrs=0, pad_types=("SMD",)), "SMD")
        self.assertEqual(classify_package("Custom:MyPart", fp_attrs=0, pad_types=("PTH",)), "Through Hole")
        # Custom THT label
        self.assertEqual(
            classify_package("Custom:MyPart", fp_attrs=1, tht_label="Throw Hole"),
            "Throw Hole",
        )

    def test_name_heuristics_without_pads(self) -> None:
        self.assertEqual(classify_package("Vito Footprint:C_1206_3216Metric-Rectangle"), "SMD")
        self.assertEqual(classify_package("PCM_Package_TO_SOT_SMD_AKL:TO-252-2"), "SMD")
        self.assertEqual(classify_package("Capacitor_THT:CP_Radial_D5.0mm_P2.50mm"), "Through Hole")
        self.assertEqual(
            classify_package("KiCad_Footprints:R_Axial_DIN0411_L9.9mm_D3.6mm_P15.24mm_Horizontal"),
            "Through Hole",
        )
        self.assertEqual(
            classify_package("Package_QFP:LQFP-48_7x7mm_P0.5mm", ic_as_separate=True, reference="U5"),
            "IC",
        )


if __name__ == "__main__":
    unittest.main()
