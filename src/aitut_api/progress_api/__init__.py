import os
import importlib.util
import azure.functions as func

# Get the path to progress.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
progress_file_path = os.path.join(parent_dir, "progress.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("progress_module", progress_file_path)
progress_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(progress_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return progress_module.progress_api(req)