"""
frontend/pages/__init__.py
--------------------------
Re-export page modules with valid Python identifiers.
"""

import importlib
import sys
from pathlib import Path

_pages_dir = Path(__file__).parent

# Map numbered filenames to importable names
_page_files = {
    "_1_Evaluate_Text": "1_Evaluate_Text",
    "_2_Evaluate_File": "2_Evaluate_File",
    "_3_Batch_Experiment": "3_Batch_Experiment",
    "_4_Teacher_Documents": "4_Teacher_Documents",
    "_5_Analytics": "5_Analytics",
    "_6_Login": "6_Login",
    "_7_Search": "7_Search",
    "_8_Review_Queue": "8_Review_Queue",
    "_9_Exams": "9_Exams",
    "_10_Class_Insights": "10_Class_Insights",
}

for attr_name, filename in _page_files.items():
    _path = _pages_dir / f"{filename}.py"
    if _path.exists():
        _spec = importlib.util.spec_from_file_location(
            f"frontend.pages.{attr_name}", str(_path)
        )
        _mod = importlib.util.module_from_spec(_spec)
        sys.modules[f"frontend.pages.{attr_name}"] = _mod
        _spec.loader.exec_module(_mod)
        globals()[attr_name] = _mod
