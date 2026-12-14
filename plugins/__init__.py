"""RDH Robotics MinimalBOM — KiCad Excel BOM Extractor plugin package."""

import os
import sys

_arg0 = os.path.basename(sys.argv[0]).lower() if sys.argv else ""
_SKIP_REGISTER = (
    "unittest" in sys.modules
    or "pytest" in sys.modules
    or os.environ.get("KICAD_BOM_NO_REGISTER") == "1"
    or _arg0 in ("-c", "-m", "eeschema_bom_xlsx.py")
    or _arg0.endswith(".py")
)

if not _SKIP_REGISTER:
    try:
        import pcbnew  # noqa: F401
    except ImportError:
        pass  # pcbnew is unavailable outside KiCad (e.g. standalone CLI)
    else:
        try:
            from .plugin import BomExtractorPlugin

            BomExtractorPlugin().register()
        except Exception:
            import traceback

            traceback.print_exc()
