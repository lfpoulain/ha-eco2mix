"""Charge jp_parser.py, jepx_parser.py et const.py directement (sans importer le paquet, donc sans Home Assistant)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
COMPONENT = ROOT / "custom_components" / "eco2mix"

for _name in ("jp_parser", "jepx_parser", "const"):
    _spec = spec_from_file_location(_name, COMPONENT / f"{_name}.py")
    _module = module_from_spec(_spec)
    sys.modules[_name] = _module
    _spec.loader.exec_module(_module)
