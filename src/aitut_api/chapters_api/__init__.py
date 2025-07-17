import os
import importlib.util
import azure.functions as func

# Get the path to chapters.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
chapters_file_path = os.path.join(parent_dir, "chapters.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("chapters_module", chapters_file_path)
chapters_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chapters_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return chapters_module.chapters_api(req)