import os
import importlib.util
import azure.functions as func

# Get the path to materials.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
materials_file_path = os.path.join(parent_dir, "materials.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("materials_module", materials_file_path)
materials_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(materials_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return materials_module.materials_api(req)