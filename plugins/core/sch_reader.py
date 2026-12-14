"""Extract BOM components and title block from KiCad schematics (.kicad_sch) or XML netlists."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from .bom_model import BomComponent

_TITLE_BLOCK_PROP_RE = re.compile(
    r'\(\s*(title|date|rev|company|comment\s+1|comment\s+2)\s+"((?:\\.|[^"\\])*)"\s*\)',
    re.IGNORECASE,
)


def _unescape_sexpr(text: str) -> str:
    return text.replace('\\"', '"').replace("\\\\", "\\")


def read_schematic_title_block(sch_path: Path | str) -> Dict[str, str]:
    """Read title_block fields (title, rev, company, comment1, comment2) from a .kicad_sch file."""
    path = Path(sch_path)
    result: Dict[str, str] = {}
    if not path.exists():
        return result
    try:
        # Title block is always near the top of the .kicad_sch file
        head = path.read_text(encoding="utf-8", errors="replace")[:16384]
        tb_start = head.find("(title_block")
        if tb_start == -1:
            return result
        # Extract up to closing parenthesis at same nesting depth
        depth = 0
        tb_end = len(head)
        for i, ch in enumerate(head[tb_start:], start=tb_start):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    tb_end = i + 1
                    break
        block = head[tb_start:tb_end]
        for m in _TITLE_BLOCK_PROP_RE.finditer(block):
            key = re.sub(r"\s+", "", m.group(1).lower())
            result[key] = _unescape_sexpr(m.group(2)).strip()
    except Exception:
        pass
    return result


def find_kicad_cli() -> Optional[str]:
    """Locate the kicad-cli executable across platforms and KiCad installations."""
    exe_name = "kicad-cli.exe" if os.name == "nt" else "kicad-cli"

    # 1. Check next to current Python interpreter (KiCad bundled python sits in .../bin/)
    py_dir = Path(sys.executable).resolve().parent
    for candidate in (py_dir / exe_name, py_dir.parent / "bin" / exe_name):
        if candidate.is_file():
            return str(candidate)

    # 2. Check PATH
    found = shutil.which("kicad-cli")
    if found:
        return found

    # 3. Common OS install paths
    if os.name == "nt":
        for ver in ("10.0", "9.0", "8.0", "7.0"):
            for root in (
                Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "KiCad" / ver / "bin" / exe_name,
                Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / ver / "bin" / exe_name,
            ):
                if root.is_file():
                    return str(root)
    elif sys.platform == "darwin":
        mac_cli = Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
        if mac_cli.is_file():
            return str(mac_cli)

    return None


def extract_from_schematic(
    sch_path: Path | str,
    kicad_cli_path: Optional[str] = None,
) -> Tuple[List[BomComponent], Dict[str, str]]:
    """Extract BomComponents and title_block metadata from a .kicad_sch via kicad-cli."""
    sch = Path(sch_path)
    if not sch.is_file():
        raise FileNotFoundError(f"Schematic file not found: {sch}")

    cli = kicad_cli_path or find_kicad_cli()
    if not cli:
        raise RuntimeError(
            "kicad-cli executable not found. Use PCB Board mode or add kicad-cli to PATH."
        )

    tb = read_schematic_title_block(sch)
    if not tb.get("title"):
        tb["title"] = sch.stem

    with tempfile.TemporaryDirectory() as tmpdir:
        csv_out = Path(tmpdir) / "bom_raw.csv"
        cmd = [
            cli,
            "sch",
            "export",
            "bom",
            "--fields",
            "Reference,Value,Footprint,DNP,EXCLUDE_FROM_BOM,EXCLUDE_FROM_BOARD,Datasheet",
            "--labels",
            "Reference,Value,Footprint,DNP,EXCLUDE_FROM_BOM,EXCLUDE_FROM_BOARD,Datasheet",
            "--group-by",
            "",
            "--ref-delimiter",
            ",",
            "--ref-range-delimiter",
            "",
            "-o",
            str(csv_out),
            str(sch),
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
            timeout=60,
        )
        if proc.returncode != 0 or not csv_out.is_file():
            err = (proc.stderr or proc.stdout or "Unknown error").strip()
            raise RuntimeError(f"kicad-cli failed to export schematic BOM: {err}")

        components: List[BomComponent] = []
        with csv_out.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                refs_raw = (row.get("Reference") or "").strip()
                if not refs_raw:
                    continue
                val = (row.get("Value") or "").strip()
                fp = (row.get("Footprint") or "").strip()
                dnp = bool((row.get("DNP") or "").strip())
                excl_bom = bool((row.get("EXCLUDE_FROM_BOM") or "").strip())
                excl_brd = bool((row.get("EXCLUDE_FROM_BOARD") or "").strip())
                datasheet = (row.get("Datasheet") or "").strip()

                for single_ref in [r.strip() for r in refs_raw.split(",") if r.strip()]:
                    components.append(
                        BomComponent(
                            reference=single_ref,
                            value=val,
                            footprint=fp,
                            fp_attrs=None,
                            pad_types=None,
                            dnp=dnp,
                            exclude_from_bom=excl_bom,
                            exclude_from_board=excl_brd,
                            datasheet=datasheet,
                        )
                    )

    return components, tb


def extract_from_netlist_xml(xml_path: Path | str) -> Tuple[List[BomComponent], Dict[str, str]]:
    """Extract BomComponents and title metadata from a KiCad generic XML netlist."""
    tree = ET.parse(str(xml_path))
    root = tree.getroot()

    meta: Dict[str, str] = {}
    tb = root.find("./design/sheet/title_block")
    if tb is not None:
        meta["title"] = (tb.findtext("title") or "").strip()
        meta["rev"] = (tb.findtext("rev") or "").strip()
        meta["company"] = (tb.findtext("company") or "").strip()
        for cmt in tb.findall("comment"):
            num = cmt.attrib.get("number", "")
            val = (cmt.attrib.get("value") or "").strip()
            if num and val:
                meta[f"comment{num}"] = val
    if not meta.get("title"):
        source = root.findtext("./design/source") or ""
        if source:
            meta["title"] = Path(source).stem

    components: List[BomComponent] = []
    for comp_el in root.findall("./components/comp"):
        ref = (comp_el.attrib.get("ref") or "").strip()
        val = (comp_el.findtext("value") or "").strip()
        fp = (comp_el.findtext("footprint") or "").strip()
        datasheet = (comp_el.findtext("datasheet") or "").strip()
        if datasheet == "~":
            datasheet = ""

        fields: Dict[str, str] = {}
        for fld in comp_el.findall("./fields/field"):
            name = (fld.attrib.get("name") or "").strip()
            if name:
                fields[name] = (fld.text or "").strip()

        dnp = False
        excl_bom = False
        excl_brd = False
        for prop in comp_el.findall("property"):
            pname = (prop.attrib.get("name") or "").strip().lower()
            pval = (prop.attrib.get("value") or "").strip().lower()
            if pname == "dnp":
                dnp = pval in ("1", "true", "yes", "dnp")
            elif pname in ("exclude_from_bom", "exclude from bom"):
                excl_bom = pval in ("1", "true", "yes")
            elif pname in ("exclude_from_board", "exclude from board"):
                excl_brd = pval in ("1", "true", "yes")

        # KiCad XML netlist also supports <property name="dnp"/> without value
        if comp_el.find("property[@name='dnp']") is not None and not dnp:
            dnp_el = comp_el.find("property[@name='dnp']")
            if dnp_el is not None and "value" not in dnp_el.attrib:
                dnp = True

        components.append(
            BomComponent(
                reference=ref,
                value=val,
                footprint=fp,
                dnp=dnp,
                exclude_from_bom=excl_bom,
                exclude_from_board=excl_brd,
                datasheet=datasheet,
                fields=fields,
            )
        )

    return components, meta
