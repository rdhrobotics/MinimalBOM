"""Extract BOM components and board metadata from KiCad pcbnew BOARD."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .bom_model import BomComponent
from .sch_reader import read_schematic_title_block


@dataclass
class ProjectMetadata:
    """Board/schematic metadata for the Excel header block."""

    title: str = ""
    subtitle: str = ""
    source_path: str = ""


def _read_footprint_fields(fp) -> Dict[str, str]:
    """Read custom and standard fields across KiCad 7/8/9/10."""
    fields: Dict[str, str] = {}
    if hasattr(fp, "GetFields"):
        try:
            for fld in fp.GetFields():
                name = fld.GetName()
                if name:
                    fields[name] = fld.GetText() or ""
            return fields
        except Exception:
            pass
    if hasattr(fp, "GetProperties"):
        try:
            for k, v in fp.GetProperties().items():
                fields[str(k)] = str(v)
        except Exception:
            pass
    return fields


def _read_pad_types(fp, pcbnew_mod) -> Tuple[str, ...]:
    """Return normalized pad type tags ('PTH', 'SMD', 'NPTH') from a footprint."""
    pth_val = getattr(pcbnew_mod, "PAD_ATTRIB_PTH", 0)
    smd_val = getattr(pcbnew_mod, "PAD_ATTRIB_SMD", 1)
    conn_val = getattr(pcbnew_mod, "PAD_ATTRIB_CONN", getattr(pcbnew_mod, "PAD_ATTRIB_CONN_SMD", 2))
    npth_val = getattr(pcbnew_mod, "PAD_ATTRIB_NPTH", 3)

    types = set()
    try:
        pads = fp.Pads()
    except Exception:
        return ()

    for pad in pads:
        try:
            attr = pad.GetAttribute()
        except Exception:
            continue
        if attr == pth_val:
            types.add("PTH")
        elif attr == smd_val:
            types.add("SMD")
        elif attr == conn_val:
            types.add("CONN_SMD")
        elif attr == npth_val:
            types.add("NPTH")
    return tuple(sorted(types))


def _is_dnp(fp, pcbnew_mod) -> bool:
    if hasattr(fp, "IsDNP"):
        try:
            return bool(fp.IsDNP())
        except Exception:
            pass
    flag = getattr(pcbnew_mod, "FP_DNP", 0)
    return bool(flag and (fp.GetAttributes() & flag))


def _is_excluded_from_bom(fp, pcbnew_mod) -> bool:
    if hasattr(fp, "IsExcludedFromBOM"):
        try:
            return bool(fp.IsExcludedFromBOM())
        except Exception:
            pass
    flag = getattr(pcbnew_mod, "FP_EXCLUDE_FROM_BOM", 0)
    return bool(flag and (fp.GetAttributes() & flag))


def _is_excluded_from_board(fp, pcbnew_mod) -> bool:
    if hasattr(fp, "IsExcludedFromPosFiles"):
        pass
    flag = getattr(pcbnew_mod, "FP_BOARD_ONLY", 0)
    return bool(flag and (fp.GetAttributes() & flag))


def find_sibling_schematic(board_path: str) -> Optional[Path]:
    """Find matching .kicad_sch file next to the .kicad_pcb file."""
    if not board_path:
        return None
    pcb = Path(board_path)
    candidate = pcb.with_suffix(".kicad_sch")
    if candidate.exists():
        return candidate
    if pcb.parent.exists():
        sch_files = sorted(pcb.parent.glob("*.kicad_sch"))
        if len(sch_files) == 1:
            return sch_files[0]
    return None


def extract_from_board(board, pcbnew_mod=None) -> Tuple[List[BomComponent], ProjectMetadata]:
    """Extract BomComponents and ProjectMetadata from a pcbnew BOARD."""
    if pcbnew_mod is None:
        import pcbnew as pcbnew_mod  # type: ignore

    board_path = ""
    try:
        board_path = board.GetFileName() or ""
    except Exception:
        board_path = ""

    tb = board.GetTitleBlock()
    title = (tb.GetTitle() or "").strip() if tb else ""
    comment1 = (tb.GetComment(0) or "").strip() if tb else ""
    company = (tb.GetCompany() or "").strip() if tb else ""

    # Fallback to sibling schematic title block when PCB title block isn't populated
    sch_path = find_sibling_schematic(board_path)
    if sch_path and (not title or not comment1):
        sch_tb = read_schematic_title_block(sch_path)
        if not title:
            title = sch_tb.get("title", "")
        if not comment1:
            comment1 = sch_tb.get("comment1", "") or sch_tb.get("company", "")

    if not title and board_path:
        title = Path(board_path).stem
    if not comment1 and company:
        comment1 = company

    meta = ProjectMetadata(
        title=title,
        subtitle=comment1,
        source_path=board_path,
    )

    footprints = board.GetFootprints() if hasattr(board, "GetFootprints") else board.GetModules()
    components: List[BomComponent] = []
    for fp in footprints:
        ref = (fp.GetReference() or "").strip()
        val = (fp.GetValue() or "").strip()
        fpid = ""
        try:
            fpid = (fp.GetFPIDAsString() or "").strip()
        except Exception:
            try:
                fpid = str(fp.GetFPID().GetUniStringLibId())
            except Exception:
                fpid = ""

        fields = _read_footprint_fields(fp)
        pad_types = _read_pad_types(fp, pcbnew_mod)
        attrs = int(fp.GetAttributes()) if hasattr(fp, "GetAttributes") else None

        components.append(
            BomComponent(
                reference=ref,
                value=val,
                footprint=fpid,
                fp_attrs=attrs,
                pad_types=pad_types,
                dnp=_is_dnp(fp, pcbnew_mod),
                exclude_from_bom=_is_excluded_from_bom(fp, pcbnew_mod),
                exclude_from_board=_is_excluded_from_board(fp, pcbnew_mod),
                datasheet=fields.get("Datasheet", ""),
                fields=fields,
            )
        )

    return components, meta
