#!/usr/bin/env python3
"""
    @package
    Output: MS Excel (.xlsx) formatted BOM with Package and minimal Package Size
    Grouped By: Value, Package, Package Size
    Sorted By: Package, Reference
    Fields: Value, Package, Package Size, BOM, QUT.

    Command line:
    python "path/to/eeschema_bom_xlsx.py" "%I" "%O.xlsx"
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional

# Allow running directly as a standalone script both in dev repo and installed PCM directory
_PLUGINS_DIR = Path(__file__).resolve().parent
if str(_PLUGINS_DIR) not in sys.path:
    sys.path.insert(0, str(_PLUGINS_DIR))

from core.bom_model import BomOptions, build_bom_rows  # noqa: E402
from core.config import load_config  # noqa: E402
from core.sch_reader import extract_from_netlist_xml, extract_from_schematic  # noqa: E402
from core.xlsx_writer import write_bom_xlsx  # noqa: E402


def export_bom_from_file(
    input_path: str,
    output_path: Optional[str] = None,
    *,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    tht_label: Optional[str] = None,
) -> str:
    """Extract BOM from .xml netlist, .kicad_sch, or .kicad_pcb and write .xlsx."""
    src = Path(input_path)
    if not src.is_file():
        raise FileNotFoundError(f"Input file not found: {src}")

    cfg = load_config()
    opts = BomOptions(
        exclude_from_bom=cfg.exclude_from_bom,
        exclude_dnp=cfg.exclude_dnp,
        exclude_mechanical=cfg.exclude_mechanical,
        tht_label=tht_label or cfg.tht_label,
        ic_as_separate=cfg.ic_as_separate,
        sort_mode=cfg.sort_mode,
    )

    ext = src.suffix.lower()
    if ext == ".xml":
        components, meta = extract_from_netlist_xml(src)
        auto_title = meta.get("title") or src.stem
        auto_sub = meta.get("comment1") or meta.get("company") or ""
    elif ext == ".kicad_sch":
        components, meta = extract_from_schematic(src)
        auto_title = meta.get("title") or src.stem
        auto_sub = meta.get("comment1") or meta.get("company") or ""
    elif ext == ".kicad_pcb":
        import pcbnew  # type: ignore

        from core.pcb_reader import extract_from_board

        board = pcbnew.LoadBoard(str(src))
        components, pcb_meta = extract_from_board(board, pcbnew_mod=pcbnew)
        auto_title = pcb_meta.title or src.stem
        auto_sub = pcb_meta.subtitle
    else:
        raise ValueError(f"Unsupported input format '{ext}'. Expected .kicad_pcb, .kicad_sch, or .xml.")

    rows = build_bom_rows(components, options=opts, size_overrides=cfg.size_overrides)

    out = Path(output_path) if output_path else src.with_name(f"{src.stem}_BOM.xlsx")
    if out.suffix.lower() != ".xlsx":
        out = out.with_suffix(".xlsx")
    out.parent.mkdir(parents=True, exist_ok=True)

    write_bom_xlsx(
        str(out),
        rows,
        title=title if title is not None else auto_title,
        subtitle=subtitle if subtitle is not None else auto_sub,
    )
    return str(out)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract KiCad BOM to formatted MS Excel (.xlsx) with minimal Package Size."
    )
    parser.add_argument("input_file", help="Path to .kicad_pcb, .kicad_sch, or KiCad .xml netlist")
    parser.add_argument("output_file", nargs="?", help="Output .xlsx path (optional)")
    parser.add_argument("--title", default=None, help="Override Row 1 title")
    parser.add_argument("--subtitle", default=None, help="Override Row 2 subtitle")
    parser.add_argument("--tht-label", default=None, help="Label for THT parts (e.g. 'Through Hole')")

    args = parser.parse_args(argv)
    out = export_bom_from_file(
        args.input_file,
        args.output_file,
        title=args.title,
        subtitle=args.subtitle,
        tht_label=args.tht_label,
    )
    print(f"Wrote Excel BOM to: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
