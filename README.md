# MinimalBOM — KiCad Excel BOM Extractor

**MinimalBOM** is a zero-dependency KiCad (7 / 8 / 9 / 10) plugin by **[RDH Robotics](https://rdhrobotics.in)** that exports a formatted MS Excel (`.xlsx`) Bill of Materials directly from your PCB or schematic, featuring a clean **Package** column (`SMD` / `Through Hole`) and a minimal **Package Size** column (`1206`, `0805`, `SOT-23`, `TO-252`, `DIN0411`, `D5mm`, etc.).

---

## Key Features

- **Production-Ready MS Excel (`.xlsx`) Output** — Zero external Python dependencies (no `openpyxl` or `xlsxwriter` installation needed).
- **Exact Clean Layout**:
  - **Row 1**: Centered, bold Project / Board Title (`A1:E1` merged, auto-filled from KiCad Title Block or filename).
  - **Row 2**: Left-aligned Subtitle / Description (`A2:E2` merged, auto-filled from Comment 1 / Company).
  - **Row 3**: Table headers — `Value | Package | Package Size | BOM | QUT.` with medium horizontal borders.
  - **Row 4+**: Wrapped text, natural-sorted designator list (`R1, R2, R10`), numeric integer quantities, and automatic dynamic row heights.
- **Minimal Package Size Extraction**:
  Automatically strips verbose library prefixes and metric/pad suffixes into concise, shop-floor-friendly package sizes:

  | KiCad Footprint | Package | Package Size |
  |---|---|---|
  | `Vito Footprint:C_1206_3216Metric-Rectangle` | `SMD` | `1206` |
  | `Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder` | `SMD` | `0805` |
  | `Resistor_SMD:R_0201_0603Metric` | `SMD` | `0201` |
  | `Package_TO_SOT_SMD:SOT-23-5_HandSoldering` | `SMD` | `SOT-23-5` |
  | `PCM_Package_TO_SOT_SMD_AKL:TO-252-2` | `SMD` | `TO-252` |
  | `Package_SO:SOIC-8_3.9x4.9mm_P1.27mm` | `SMD` | `SOIC-8` |
  | `Package_QFP:LQFP-48_7x7mm_P0.5mm` | `SMD` | `LQFP-48` |
  | `KiCad_Footprints:R_Axial_DIN0411_L9.9mm_D3.6mm_P15.24mm_Horizontal` | `Through Hole` | `DIN0411` |
  | `Capacitor_THT:CP_Radial_D5.0mm_P2.50mm` | `Through Hole` | `D5mm` |
  | `LED_THT:LED_D3.0mm` | `Through Hole` | `3mm` |
  | `Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical` | `Through Hole` | `1x4 2.54mm` |

- **Interactive Preview & Persistent Overrides**:
  - Switch between **Active PCB Board** (uses actual KiCad pad & footprint attributes) and **Schematic (`.kicad_sch`)**.
  - Filter out `Exclude from BOM`, `DNP`, or `TestPoints / Mounting Holes`.
  - Double-click any cell in the preview grid to edit before exporting, and optionally save custom `Package Size` overrides per footprint.

---

## Installation (KiCad Plugin & Content Manager)

1. Download [`dist/MinimalBOM-1.0.0.zip`](dist/MinimalBOM-1.0.0.zip) from this repository (or [Releases](https://github.com/rdhrobotics/MinimalBOM/releases)).
2. Open **KiCad** → **Plugin and Content Manager**.
3. Click **Install from File...** at the bottom of the window.
4. Select `MinimalBOM-1.0.0.zip`.
5. Open any `.kicad_pcb` in **PCB Editor** and click the **MinimalBOM (RDH Robotics)** toolbar button (or **Tools → External Plugins → MinimalBOM (RDH Robotics)**).

---

## Schematic BOM Script & CLI Usage

You can also run [`plugins/eeschema_bom_xlsx.py`](plugins/eeschema_bom_xlsx.py) directly from **KiCad Schematic Editor (Tools → Generate BOM...)** or from the command line:

```bash
# Export from a KiCad PCB file
python plugins/eeschema_bom_xlsx.py path/to/board.kicad_pcb output_bom.xlsx

# Export from a KiCad Schematic file (uses kicad-cli)
python plugins/eeschema_bom_xlsx.py path/to/schematic.kicad_sch output_bom.xlsx

# Eeschema BOM generator command line
python "path/to/eeschema_bom_xlsx.py" "%I" "%O.xlsx"
```

---

## Building the Plugin `.zip` & Running Tests

Run with KiCad's bundled Python (or Python 3.11+ with Pillow installed for icon generation):

```powershell
# Build dist/MinimalBOM-1.0.0.zip
& "C:\Program Files\KiCad\10.0\bin\python.exe" build_plugin.py

# Run full unit & KiCad integration test suite
& "C:\Program Files\KiCad\10.0\bin\python.exe" -m unittest discover -s tests -v
```

---

## Author & License

- **Author**: `rdhrobotics` — **RDH Robotics**
- **Website**: [https://rdhrobotics.in](https://rdhrobotics.in)
- **Repository**: [https://github.com/rdhrobotics/MinimalBOM](https://github.com/rdhrobotics/MinimalBOM)
- **License**: [MIT License](LICENSE)
