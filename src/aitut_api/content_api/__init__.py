import os
import importlib.util
import azure.functions as func

# Get the path to content.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
content_file_path = os.path.join(parent_dir, "content.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("content_module", content_file_path)
content_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(content_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return content_module.content_api(req)