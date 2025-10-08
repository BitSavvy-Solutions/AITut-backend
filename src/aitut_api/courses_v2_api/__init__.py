import os
import importlib.util
import azure.functions as func

# Get the path to courses_v2.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
courses_v2_file_path = os.path.join(parent_dir, "courses_v2.py")

spec = importlib.util.spec_from_file_location("courses_v2_module", courses_v2_file_path)
courses_v2_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(courses_v2_module)

def main(req: func.HttpRequest) -> func.HttpResponse:
    """Entry point for the courses_v2 API."""
    return courses_v2_module.courses_v2_api(req)