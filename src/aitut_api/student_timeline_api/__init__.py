"""
student_timeline_api/__init__.py
─────────────────────────────────
Thin Azure Functions entry point for the student timeline API.
All logic lives in student_timeline.py — follows the same pattern
as progress_api/__init__.py / progress.py.
"""

import os
import importlib.util
import azure.functions as func

# Load student_timeline.py from the parent directory
current_dir            = os.path.dirname(os.path.abspath(__file__))
parent_dir             = os.path.dirname(current_dir)
timeline_file_path     = os.path.join(parent_dir, "student_timeline.py")

spec                   = importlib.util.spec_from_file_location("student_timeline", timeline_file_path)
student_timeline_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(student_timeline_module)


def main(req: func.HttpRequest) -> func.HttpResponse:
    return student_timeline_module.student_timeline_api(req)