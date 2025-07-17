import os
import importlib.util
import azure.functions as func

# Get the path to modules.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
modules_file_path = os.path.join(parent_dir, "modules.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("modules_module", modules_file_path)
modules_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modules_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return modules_module.modules_api(req)