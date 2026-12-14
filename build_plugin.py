"""Build script to generate icons, validate metadata, and package PCM .zip."""

from __future__ import annotations

import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"


def generate_icons() -> None:
    """Create crisp antialiased Excel-BOM icons at 64x64 (PCM) and 24x24 (toolbar)."""
    from PIL import Image, ImageDraw, ImageFont

    def _draw_icon(target: Path, size: int) -> None:
        # Render at 4x supersampling for clean edges
        scale = 4
        s = size * scale
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        pad = int(s * 0.06)
        radius = int(s * 0.16)
        # Excel green rounded card
        draw.rounded_rectangle(
            [pad, pad, s - pad - 1, s - pad - 1],
            radius=radius,
            fill=(24, 124, 68, 255),
            outline=(16, 86, 46, 255),
            width=max(2, scale),
        )

        # White inner BOM table card on right/bottom
        tbl_x0 = int(s * 0.24)
        tbl_y0 = int(s * 0.20)
        tbl_x1 = int(s * 0.86)
        tbl_y1 = int(s * 0.84)
        draw.rounded_rectangle(
            [tbl_x0, tbl_y0, tbl_x1, tbl_y1],
            radius=int(s * 0.06),
            fill=(255, 255, 255, 255),
        )

        # Green header bar inside sheet
        hdr_h = int((tbl_y1 - tbl_y0) * 0.24)
        draw.rectangle(
            [tbl_x0, tbl_y0, tbl_x1, tbl_y0 + hdr_h],
            fill=(33, 163, 91, 255),
        )

        # Grid lines inside white sheet
        line_w = max(2, int(scale * 0.8))
        grid_color = (180, 200, 188, 255)
        for frac in (0.48, 0.72):
            y = tbl_y0 + int((tbl_y1 - tbl_y0) * frac)
            draw.line([tbl_x0 + line_w, y, tbl_x1 - line_w, y], fill=grid_color, width=line_w)
        for frac in (0.45, 0.75):
            x = tbl_x0 + int((tbl_x1 - tbl_x0) * frac)
            draw.line([x, tbl_y0 + hdr_h, x, tbl_y1 - line_w], fill=grid_color, width=line_w)

        # Outer border around table
        draw.rectangle(
            [tbl_x0, tbl_y0, tbl_x1, tbl_y1],
            outline=(20, 96, 52, 255),
            width=line_w,
        )

        # Left badge with 'X'
        bx0 = int(s * 0.08)
        by0 = int(s * 0.34)
        bx1 = int(s * 0.44)
        by1 = int(s * 0.72)
        draw.rounded_rectangle(
            [bx0, by0, bx1, by1],
            radius=int(s * 0.06),
            fill=(16, 102, 54, 255),
            outline=(255, 255, 255, 235),
            width=max(2, scale),
        )

        # Crisp diagonal 'X' strokes inside badge
        mx = int((bx1 - bx0) * 0.24)
        my = int((by1 - by0) * 0.24)
        x_w = max(4, int(scale * 1.9))
        draw.line([bx0 + mx, by0 + my, bx1 - mx, by1 - my], fill=(255, 255, 255, 255), width=x_w)
        draw.line([bx1 - mx, by0 + my, bx0 + mx, by1 - my], fill=(255, 255, 255, 255), width=x_w)

        resized = img.resize((size, size), Image.Resampling.LANCZOS)
        target.parent.mkdir(parents=True, exist_ok=True)
        resized.save(target, format="PNG")

    _draw_icon(ROOT / "resources" / "icon.png", 64)
    _draw_icon(ROOT / "plugins" / "icon.png", 24)


def validate_metadata(meta_path: Path) -> dict:
    """Validate metadata.json required PCM schema fields."""
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    for key in ("name", "description", "description_full", "identifier", "type", "author", "license", "resources", "versions"):
        if key not in meta:
            raise ValueError(f"metadata.json missing required field: {key}")
    if not re.match(r"^[a-zA-Z][-a-zA-Z0-9.]{0,98}[a-zA-Z0-9]$", meta["identifier"]):
        raise ValueError(f"Invalid PCM identifier: {meta['identifier']}")
    if not meta["versions"]:
        raise ValueError("metadata.json must have at least one version entry")
    ver = meta["versions"][0]
    for vkey in ("version", "status", "kicad_version"):
        if vkey not in ver:
            raise ValueError(f"Version entry missing required field: {vkey}")
    return meta


def build_zip() -> Path:
    """Generate icons, validate metadata, and package PCM .zip in dist/."""
    generate_icons()
    meta = validate_metadata(ROOT / "metadata.json")
    version = meta["versions"][0]["version"]

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DIST_DIR / f"MinimalBOM-{version}.zip"

    plugins_dir = ROOT / "plugins"
    resources_dir = ROOT / "resources"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(ROOT / "metadata.json", "metadata.json")

        for fpath in sorted(resources_dir.rglob("*")):
            if fpath.is_file():
                rel = fpath.relative_to(ROOT).as_posix()
                zf.write(fpath, rel)

        for fpath in sorted(plugins_dir.rglob("*")):
            if not fpath.is_file():
                continue
            if "__pycache__" in fpath.parts or fpath.suffix in (".pyc", ".pyo"):
                continue
            rel = fpath.relative_to(ROOT).as_posix()
            zf.write(fpath, rel)

    print(f"Built PCM plugin archive: {zip_path} ({zip_path.stat().st_size} bytes)")
    return zip_path


if __name__ == "__main__":
    build_zip()
