"""BOM data structures, filtering, grouping, and natural sorting."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from .package_parser import classify_package, extract_package_size

_REF_TOKEN_RE = re.compile(r"^([A-Za-z_]+)(\d+)(.*)$")

_IGNORED_FOOTPRINT_HINTS = (
    "mountinghole",
    "fiducial",
    "testpoint",
    "logo",
    "graphic",
    "mechanical",
)


@dataclass
class BomComponent:
    """Single physical or schematic component before grouping."""

    reference: str
    value: str
    footprint: str = ""
    fp_attrs: Optional[int] = None
    pad_types: Optional[Tuple[str, ...]] = None
    dnp: bool = False
    exclude_from_bom: bool = False
    exclude_from_board: bool = False
    datasheet: str = ""
    fields: Dict[str, str] = field(default_factory=dict)


@dataclass
class BomRow:
    """Grouped BOM table row matching the target Excel layout."""

    value: str
    package: str
    package_size: str
    bom: str
    qty: int
    footprint: str = ""
    references: List[str] = field(default_factory=list)


@dataclass
class BomOptions:
    """Options controlling BOM filtering, classification, grouping, and sorting."""

    exclude_from_bom: bool = True
    exclude_dnp: bool = True
    exclude_mechanical: bool = False
    tht_label: str = "Through Hole"
    smd_label: str = "SMD"
    ic_as_separate: bool = False
    sort_mode: str = "package_ref"  # 'package_ref', 'ref', 'value', 'qty_desc'
    ref_separator: str = ", "


def natural_ref_key(reference: str) -> Tuple[str, int, str]:
    """Sort key so R2 comes before R10 and C1 comes before C12."""
    ref = (reference or "").strip()
    m = _REF_TOKEN_RE.match(ref)
    if m:
        prefix, num, suffix = m.group(1), m.group(2), m.group(3)
        return (prefix.upper(), int(num), suffix.upper())
    return (ref.upper(), 0, "")


def _is_mechanical_or_helper(comp: BomComponent) -> bool:
    fp_lower = (comp.footprint or "").lower()
    ref_upper = (comp.reference or "").strip().upper()
    if any(tok in fp_lower for tok in _IGNORED_FOOTPRINT_HINTS):
        return True
    if ref_upper.startswith(("TP", "FID", "MH", "H")) and any(
        k in fp_lower for k in ("testpoint", "fiducial", "mounting")
    ):
        return True
    return False


def build_bom_rows(
    components: Iterable[BomComponent],
    options: Optional[BomOptions] = None,
    size_overrides: Optional[Mapping[str, str]] = None,
) -> List[BomRow]:
    """Filter, classify, extract minimal package size, group, and sort BOM rows."""
    opts = options or BomOptions()

    grouped: Dict[Tuple[str, str, str], List[BomComponent]] = {}

    for comp in components:
        if opts.exclude_from_bom and comp.exclude_from_bom:
            continue
        if opts.exclude_dnp and comp.dnp:
            continue
        if opts.exclude_mechanical and _is_mechanical_or_helper(comp):
            continue

        value = (comp.value or "").strip() or "~"
        package = classify_package(
            comp.footprint,
            fp_attrs=comp.fp_attrs,
            pad_types=comp.pad_types,
            tht_label=opts.tht_label,
            smd_label=opts.smd_label,
            ic_as_separate=opts.ic_as_separate,
            reference=comp.reference,
        )
        package_size = extract_package_size(comp.footprint, overrides=size_overrides)

        key = (value, package, package_size)
        grouped.setdefault(key, []).append(comp)

    rows: List[BomRow] = []
    for (value, package, package_size), items in grouped.items():
        refs = sorted(
            [c.reference.strip() for c in items if (c.reference or "").strip()],
            key=natural_ref_key,
        )
        # Deduplicate references while keeping order in case of edge cases
        seen = set()
        unique_refs = []
        for r in refs:
            if r not in seen:
                seen.add(r)
                unique_refs.append(r)

        qty = len(unique_refs) if unique_refs else len(items)
        bom_str = opts.ref_separator.join(unique_refs)
        first_fp = next((c.footprint for c in items if c.footprint), "")
        rows.append(
            BomRow(
                value=value,
                package=package,
                package_size=package_size,
                bom=bom_str,
                qty=qty,
                footprint=first_fp,
                references=unique_refs,
            )
        )

    pkg_rank = {
        opts.smd_label: 0,
        opts.tht_label: 1,
        "IC": 2,
    }

    if opts.sort_mode == "ref":
        rows.sort(
            key=lambda r: (
                natural_ref_key(r.references[0]) if r.references else ("~", 0, ""),
                r.value.lower(),
            )
        )
    elif opts.sort_mode == "value":
        rows.sort(key=lambda r: (r.value.lower(), pkg_rank.get(r.package, 9), r.package_size.lower()))
    elif opts.sort_mode == "qty_desc":
        rows.sort(
            key=lambda r: (
                -r.qty,
                pkg_rank.get(r.package, 9),
                natural_ref_key(r.references[0]) if r.references else ("~", 0, ""),
            )
        )
    else:
        # Default 'package_ref': SMD rows together, then Through Hole, ordered by first reference
        rows.sort(
            key=lambda r: (
                pkg_rank.get(r.package, 9),
                natural_ref_key(r.references[0]) if r.references else ("~", 0, ""),
                r.value.lower(),
            )
        )

    return rows
