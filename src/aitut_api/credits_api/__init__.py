import os
import importlib.util
import azure.functions as func

# Get the path to credits.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
credits_file_path = os.path.join(parent_dir, "credits.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("credits_module", credits_file_path)
credits_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(credits_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return credits_module.credits_api(req)