import os
import importlib.util
import azure.functions as func

# Get the path to courses.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
courses_file_path = os.path.join(parent_dir, "courses.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("courses_module", courses_file_path)
courses_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(courses_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return courses_module.courses_api(req)