"""Minimal Package classification and Package Size extraction from KiCad footprints."""

from __future__ import annotations

import re
from typing import Iterable, Mapping, Optional

# Standard imperial chip package sizes (ordered longest-first where relevant)
_IMPERIAL_CHIP_CODES = (
    "01005",
    "0201",
    "0402",
    "0508",
    "0603",
    "0612",
    "0805",
    "0815",
    "1020",
    "1206",
    "1210",
    "1806",
    "1812",
    "1825",
    "2010",
    "2512",
)

# Metric chip sizes -> standard imperial equivalent (used only when no imperial code is present)
_METRIC_TO_IMPERIAL = {
    "0402": "01005",
    "0603": "0201",
    "1005": "0402",
    "1608": "0603",
    "2012": "0805",
    "3216": "1206",
    "3225": "1210",
    "4516": "1806",
    "4532": "1812",
    "5025": "2010",
    "6332": "2512",
}

_IMPERIAL_RE = re.compile(
    r"(?:^|[_\-\s./]|(?<![A-Za-z0-9])[RCLDF])"
    r"(01005|0201|0402|0508|0603|0612|0805|0815|1020|1206|1210|1806|1812|1825|2010|2512)"
    r"(?!\d|mm|Metric)",
    re.IGNORECASE,
)

_ARRAY_CHIP_RE = re.compile(
    r"(?:^|[_\-\s])(\d+x(?:0201|0402|0603|0805|1206))(?!\d|Metric)",
    re.IGNORECASE,
)

_METRIC_ONLY_RE = re.compile(
    r"(?:^|[_\-\s])(0402|0603|1005|1608|2012|3216|3225|4516|4532|5025|6332)Metric\b",
    re.IGNORECASE,
)

# Named IC / semiconductor packages (checked before generic numeric patterns)
_IC_FAMILY_RE = re.compile(
    r"(?:^|[_\-\s.])("
    r"(?:L|T|P|E|M|V|H)?QFP|"
    r"(?:W|U|V|T|H|E)?(?:QFN|DFN|SON)|"
    r"(?:H|E|U|V)?(?:TSSOP|SSOP|QSOP|MSOP|TSOP|VSOP|HSOP|HTSOP|PSOP|ESOP)|"
    r"SOIC|SOP|SOJ|"
    r"(?:CER|P)?DIP|SIP|PLCC|"
    r"(?:LF|TF|VF|U|W)?BGA|WLCSP|CSP|LGA"
    r")-(\d+(?:-\d+)*?)(?:-\d+EP|EP)?([WN]?)(?=$|[_\-\s.])",
    re.IGNORECASE,
)

# Standard 2-letter SO-8, SO-14, SO-16 (anchored to avoid MSOP/TSOP)
_SO_NUM_RE = re.compile(
    r"(?:^|[_\-\s])(SO-\d+?)(?:EP|-\d+EP)?([WN]?)(?=$|[_\-\s.])",
    re.IGNORECASE,
)

# SOT / SOD / SC discrete & regulator packages
_SOT_SOD_RE = re.compile(
    r"(?:^|[_\-\s.])("
    r"SOT-(?:23(?:-\d+)?|223(?:-\d+)?|89(?:-\d+)?|143R?|323|353|363|457|523|553|563|663|665|666|723|883|1123|1289|1333|1334)|"
    r"SOD-(?:123(?:FL|F|H|W)?|323F?|523F?|723|923|70)|"
    r"SC-(?:59|70|75|88A?|89)"
    r")(?=$|[_\-\s.])",
    re.IGNORECASE,
)

# TO-* packages (DPAK, D2PAK, TO-220, TO-92, etc.)
_TO_PKG_RE = re.compile(
    r"(?:^|[_\-\s.])(TO-(?:252|263|220F?|247|262|126|92L?|3P?|18|39|46|5|66|99|100|227))(?:[-_](\d+))?(?=$|[_\-\s.])",
    re.IGNORECASE,
)

# Diode packages (SMA/SMB/SMC/DO-*/MELF/Bridges)
_DIODE_PKG_RE = re.compile(
    r"(?:^|[_\-\s.])("
    r"DO-(?:214A[ABC]|35|41|15|201AD|204A[CL]?|27)|"
    r"MiniMELF|MicroMELF|MELF|"
    r"SMA|SMB|SMC|DPAK|D2PAK|"
    r"MBLS|MB[SF]|ABS|DFS|SDIP-4L?"
    r")(?=$|[_\-\s.])",
    re.IGNORECASE,
)

# THT resistor DIN codes
_DIN_RES_RE = re.compile(r"(?:^|[_\-\s])(DIN\d{4})(?=$|[_\-\s.])", re.IGNORECASE)

# EIA Tantalum / Molded SMD capacitors
_EIA_CAP_RE = re.compile(r"(?:^|[_\-\s])(EIA-\d{4})(?:-\d+)?", re.IGNORECASE)
_ELEC_SMD_CAP_RE = re.compile(
    r"(?:^|[_\-\s])C[P]?_Elec_(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(?:mm)?(?=$|[_\-\s.])",
    re.IGNORECASE,
)

# PinHeaders / PinSockets / Terminal Blocks / Connectors: 1x04_P2.54mm -> 1x4 2.54mm
_CONN_GRID_RE = re.compile(
    r"(?:^|[_\-\s])(\d+)x0*(\d+)(?:[_\-\s]+P(\d+(?:\.\d+)?)mm)?",
    re.IGNORECASE,
)

# LED sizes: LED_D3.0mm, LED_D5.0mm
_LED_DIAM_RE = re.compile(r"(?:^|[_\-\s])LED_D(\d+(?:\.\d+)?)mm", re.IGNORECASE)
_LED_PLCC_RE = re.compile(r"(?:^|[_\-\s])LED_(?:PLCC_)?(2835|3528|5050|3014|2020|5730)(?=$|[_\-\s.])", re.IGNORECASE)

# Radial THT Capacitor: CP_Radial_D5.0mm_P2.50mm, C_Disc_D5.1mm_W3.2mm_P5.00mm
_RADIAL_D_RE = re.compile(r"(?:^|[_\-\s])D(\d+(?:\.\d+)?)mm(?=$|[_\-\s.])", re.IGNORECASE)
_AXIAL_LD_RE = re.compile(
    r"L(\d+(?:\.\d+)?)mm_D(\d+(?:\.\d+)?)mm",
    re.IGNORECASE,
)
_RECT_LW_RE = re.compile(
    r"L(\d+(?:\.\d+)?)mm_W(\d+(?:\.\d+)?)mm",
    re.IGNORECASE,
)

# Switches / Crystals / Test points / Mounting holes
_XYZ_MM_RE = re.compile(
    r"(?:^|[_\-\s])(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(?:mm)?(?=$|[_\-\s.])",
    re.IGNORECASE,
)
_XY_MM_RE = re.compile(r"(?:^|[_\-\s])(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)mm(?=$|[_\-\s.])", re.IGNORECASE)
_CRYSTAL_HC_RE = re.compile(r"(?:^|[_\-\s])(HC49)(?:-[A-Z0-9]+)?(?=$|[_\-\s.])", re.IGNORECASE)
_CRYSTAL_SMD_RE = re.compile(r"Crystal_SMD_(\d{4})(?=$|[_\-\s.])", re.IGNORECASE)
_MOUNTING_M_RE = re.compile(r"(?:^|[_\-\s])(M\d+(?:\.\d+)?)(?=$|[_\-\s.])", re.IGNORECASE)

# Fallback cleaner patterns
_STRIP_SUFFIX_RE = re.compile(
    r"(?:_HandSoldering|_Handsoldering|_ThermalVias\d*|-Rectangle|_Rectangle|"
    r"_Pad\d+(?:\.\d+)?x\d+(?:\.\d+)?mm|_EP\d+(?:\.\d+)?x\d+(?:\.\d+)?mm|"
    r"-\d+EP|_Vertical|_Horizontal|_TabDown|_TabUp|_TabPin\d+|"
    r"_Socket|_LongPads|_SlugDown|_SlugUp|_ReverseMount|_Window)",
    re.IGNORECASE,
)

# Heuristic footprint-name hints when pad/attribute info is absent (schematic mode)
# Note: use (?<![A-Za-z0-9]) / (?![A-Za-z0-9]) instead of \b because '_' is a word char!
_SMD_NAME_HINT_RE = re.compile(
    r"(?:_SMD(?![A-Za-z0-9])|:R_\d{4}|:C_\d{4}|:L_\d{4}|:D_\d{4}|:LED_\d{4}|"
    r"Metric(?![A-Za-z0-9])|"
    r"(?<![A-Za-z0-9])(?:SOIC|TSSOP|SSOP|MSOP|QSOP|SOP-\d|"
    r"[LTPE]?QFP|[WVUH]?QFN|[WTUC]?DFN|BGA|LGA|CSP|"
    r"SOT-\d|SOD-\d|SC-\d|TO-252|TO-263|DPAK|D2PAK|"
    r"SMA|SMB|SMC|MELF|MBLS|Elec_\d|EIA-\d)(?![A-Za-z0-9]))",
    re.IGNORECASE,
)

_THT_NAME_HINT_RE = re.compile(
    r"(?:_THT(?![A-Za-z0-9])|"
    r"(?<![A-Za-z0-9])(?:THTPad|ThroughHole|DIP-\d|CERDIP|SIP-?\d|"
    r"Axial|Radial|PinHeader|PinSocket|TerminalBlock|"
    r"TO-220|TO-92|TO-247|TO-126|TO-3P?|DO-35|DO-41|"
    r"DO-15|DO-201|LED_D\d|HC49|MountingHole)(?![A-Za-z0-9]))",
    re.IGNORECASE,
)

_IC_NAME_HINT_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:Package_SO|Package_QFP|Package_DFN_QFN|Package_BGA|"
    r"Package_DIP|Package_CSP|Package_LGA|Package_LCC|Package_SON|"
    r"(?:L|T|P|E)?QFP-\d|(?:W|U|V)?QFN-\d|(?:W|T|U)?DFN-\d|"
    r"SOIC-\d|TSSOP-\d|SSOP-\d|MSOP-\d|SOP-\d|BGA-\d|DIP-\d)",
    re.IGNORECASE,
)


def _fmt_mm(val: str) -> str:
    """Format '5.0' -> '5', '5.00' -> '5', '2.50' -> '2.5', '6.3' -> '6.3'."""
    if "." in val:
        stripped = val.rstrip("0").rstrip(".")
        return stripped or "0"
    return val


def split_footprint_id(footprint_id: str) -> tuple[str, str]:
    """Split 'LibName:FootprintName' into (lib_name, fp_name)."""
    raw = (footprint_id or "").strip()
    if ":" in raw:
        lib, name = raw.split(":", 1)
        return lib.strip(), name.strip()
    return "", raw


def classify_package(
    footprint_id: str,
    *,
    fp_attrs: Optional[int] = None,
    pad_types: Optional[Iterable[str]] = None,
    tht_label: str = "Through Hole",
    smd_label: str = "SMD",
    ic_as_separate: bool = False,
    reference: str = "",
) -> str:
    """Classify a component's Package column ('SMD', 'Through Hole', or optionally 'IC').

    Uses KiCad footprint attributes and pad types when available from pcbnew,
    with reliable footprint-name heuristics as fallback.
    """
    lib, name = split_footprint_id(footprint_id)

    if ic_as_separate:
        ref_upper = (reference or "").strip().upper()
        if _IC_NAME_HINT_RE.search(footprint_id or "") or (
            ref_upper.startswith(("U", "IC")) and not ref_upper.startswith("USB")
        ):
            # Keep mechanical switches/connectors that happen to use U* if clearly switches
            if "switch" not in name.lower() and "slider" not in name.lower():
                return "IC"

    # 1. Inspect actual KiCad footprint attributes (pcbnew FP_SMD=2, FP_THROUGH_HOLE=1)
    if fp_attrs is not None:
        is_smd = bool(fp_attrs & 2)
        is_tht = bool(fp_attrs & 1)
        if is_smd and not is_tht:
            return smd_label
        if is_tht and not is_smd:
            return tht_label

    # 2. Inspect actual pads when attributes are unspecified (common in custom footprints!)
    if pad_types is not None:
        pads = {p.upper() for p in pad_types}
        has_pth = "PTH" in pads
        has_smd = "SMD" in pads or "CONN_SMD" in pads
        if has_smd and not has_pth:
            return smd_label
        if has_pth and not has_smd:
            return tht_label
        if has_smd and has_pth:
            # Mixed pads (e.g. SMD USB connector with PTH shield pegs) -> check hints
            if _SMD_NAME_HINT_RE.search(footprint_id or ""):
                return smd_label
            return tht_label

    # 3. Footprint / library naming heuristics
    combined = f"{lib}:{name}" if lib else name
    if _THT_NAME_HINT_RE.search(combined):
        return tht_label
    if _SMD_NAME_HINT_RE.search(combined):
        return smd_label

    # 4. Check if library explicitly ends in _SMD or _THT
    lib_upper = lib.upper()
    if lib_upper.endswith("_SMD") or "SMD" in lib_upper.split("_"):
        return smd_label
    if lib_upper.endswith("_THT") or "THT" in lib_upper.split("_"):
        return tht_label

    return tht_label if "tht" in combined.lower() else smd_label


def extract_package_size(
    footprint_id: str,
    overrides: Optional[Mapping[str, str]] = None,
) -> str:
    """Extract a minimal, human-readable Package Size from a KiCad footprint string.

    Examples:
        'Vito Footprint:C_1206_3216Metric-Rectangle' -> '1206'
        'Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder' -> '0805'
        'Resistor_SMD:R_0201_0603Metric' -> '0201'
        'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm' -> 'SOIC-8'
        'Package_TO_SOT_SMD:SOT-23-5_HandSoldering' -> 'SOT-23-5'
        'PCM_Package_TO_SOT_SMD_AKL:TO-252-2' -> 'TO-252'
        'Capacitor_THT:CP_Radial_D5.0mm_P2.50mm' -> 'D5mm'
        'KiCad_Footprints:R_Axial_DIN0411_L9.9mm_D3.6mm_P15.24mm_Horizontal' -> 'DIN0411'
    """
    raw = (footprint_id or "").strip()
    if not raw:
        return ""

    lib, fp_name = split_footprint_id(raw)
    clean_name = fp_name.rstrip("._- ")

    # 0. User overrides (check full id first, then footprint name)
    if overrides:
        if raw in overrides:
            return overrides[raw]
        if fp_name in overrides:
            return overrides[fp_name]
        if clean_name in overrides:
            return overrides[clean_name]

    # 1. Explicit IC package families (LQFP-48, SOIC-8, QFN-32, DIP-8, BGA-256, etc.)
    m = _IC_FAMILY_RE.search(clean_name)
    if m:
        family = m.group(1).upper()
        pins = m.group(2).upper()
        width = (m.group(3) or "").upper()
        return f"{family}-{pins}{width}"

    m = _SO_NUM_RE.search(clean_name)
    if m:
        return f"{m.group(1).upper()}{(m.group(2) or '').upper()}"

    # 2. SOT / SOD / SC packages
    m = _SOT_SOD_RE.search(clean_name)
    if m:
        code = m.group(1).upper()
        # Collapse standard 3-pin SOT-23-3 -> SOT-23 and SOT-223-3 -> SOT-223 and SOT-89-3 -> SOT-89
        if code in ("SOT-23-3", "SOT-223-3", "SOT-89-3"):
            code = code[:-2]
        return code

    # 3. TO-* packages (TO-252, TO-263, TO-220, TO-92, etc.)
    m = _TO_PKG_RE.search(clean_name)
    if m:
        base = m.group(1).upper()
        pins = m.group(2)
        # Keep pin suffix only for >3 pins (e.g., TO-252-5, TO-263-5); collapse 2/3-pin TO-252-2 -> TO-252
        if pins and int(pins) > 3:
            return f"{base}-{pins}"
        return base

    # 4. Diode packages (SMA, SMB, SMC, DO-35, DO-41, MBLS, etc.)
    m = _DIODE_PKG_RE.search(clean_name)
    if m:
        tok = m.group(1)
        upper = tok.upper()
        if upper == "MINIMELF":
            return "MiniMELF"
        if upper == "MICROMELF":
            return "MicroMELF"
        return upper

    # 5. Resistor arrays (4x0603) and standard imperial chip sizes (1206, 0805, 0603, 0402, 0201, 01005...)
    m = _ARRAY_CHIP_RE.search(clean_name)
    if m:
        return m.group(1).lower()

    m = _IMPERIAL_RE.search(clean_name)
    if m:
        return m.group(1)

    # 6. Metric-only chip sizes (only if imperial code wasn't in the name)
    m = _METRIC_ONLY_RE.search(clean_name)
    if m:
        metric = m.group(1)
        if metric in _METRIC_TO_IMPERIAL:
            return _METRIC_TO_IMPERIAL[metric]

    # 7. THT Axial DIN resistor codes (DIN0207, DIN0411, DIN0204)
    m = _DIN_RES_RE.search(clean_name)
    if m:
        return m.group(1).upper()

    # 8. EIA Tantalum / SMD Electrolytic Capacitors
    m = _EIA_CAP_RE.search(clean_name)
    if m:
        return m.group(1).upper()

    m = _ELEC_SMD_CAP_RE.search(clean_name)
    if m:
        return f"{_fmt_mm(m.group(1))}x{_fmt_mm(m.group(2))}mm"

    # 9. LEDs (3mm, 5mm, 2835, 5050...)
    m = _LED_PLCC_RE.search(clean_name)
    if m:
        return m.group(1)

    m = _LED_DIAM_RE.search(clean_name)
    if m:
        return f"{_fmt_mm(m.group(1))}mm"

    # 10. USB / RJ / DSUB common connectors
    lower_all = f"{lib}:{clean_name}".lower()
    if "usb_c" in lower_all or "usb-c" in lower_all or "type-c" in lower_all or "typec" in lower_all:
        return "USB-C"
    if "usb_micro" in lower_all or "micro-usb" in lower_all or "micro_usb" in lower_all:
        return "Micro-USB"
    if "usb_mini" in lower_all or "mini-usb" in lower_all:
        return "Mini-USB"
    if "usb_a" in lower_all or "usb-a" in lower_all:
        return "USB-A"
    if "rj45" in lower_all:
        return "RJ45"
    dsub_m = re.search(r"dsub-(\d+)", lower_all)
    if dsub_m:
        return f"DB{dsub_m.group(1)}"

    # 11. Pin headers / sockets / terminal blocks / JST connectors
    if any(k in lower_all for k in ("pinheader", "pinsocket", "terminalblock", "jst_", "molex", "header", "socket", "conn_")):
        m = _CONN_GRID_RE.search(clean_name)
        if m:
            rows, cols, pitch = m.group(1), m.group(2), m.group(3)
            grid = f"{int(rows)}x{int(cols)}"
            if pitch:
                return f"{grid} {_fmt_mm(pitch)}mm"
            return grid

    # 12. Crystals
    m = _CRYSTAL_HC_RE.search(clean_name)
    if m:
        return m.group(1).upper()
    m = _CRYSTAL_SMD_RE.search(clean_name)
    if m:
        return m.group(1)

    # 13. Mounting holes
    if "mountinghole" in lower_all:
        m = _MOUNTING_M_RE.search(clean_name)
        if m:
            return m.group(1).upper()

    # 14. THT Capacitors / Axial / Box / Switches / TestPoints dimensions
    if "radial" in lower_all or "disc" in lower_all:
        m = _RADIAL_D_RE.search(clean_name)
        if m:
            return f"D{_fmt_mm(m.group(1))}mm"

    m = _AXIAL_LD_RE.search(clean_name)
    if m:
        return f"{_fmt_mm(m.group(2))}x{_fmt_mm(m.group(1))}mm"

    m = _RECT_LW_RE.search(clean_name)
    if m:
        return f"{_fmt_mm(m.group(1))}x{_fmt_mm(m.group(2))}mm"

    m = _XYZ_MM_RE.search(clean_name)
    if m:
        return f"{_fmt_mm(m.group(1))}x{_fmt_mm(m.group(2))}x{_fmt_mm(m.group(3))}mm"

    m = _XY_MM_RE.search(clean_name)
    if m:
        return f"{_fmt_mm(m.group(1))}x{_fmt_mm(m.group(2))}mm"

    m = _RADIAL_D_RE.search(clean_name)
    if m:
        return f"D{_fmt_mm(m.group(1))}mm"

    # 15. Clean smart fallback: strip verbose KiCad suffixes & delimiters
    fallback = _STRIP_SUFFIX_RE.sub("", clean_name)
    fallback = re.sub(r"_+", "_", fallback).strip("._- ")
    return fallback or clean_name
