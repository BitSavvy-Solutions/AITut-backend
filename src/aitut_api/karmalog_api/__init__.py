import os
import importlib.util
import azure.functions as func

# Get the path to karmalog.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
karmalog_file_path = os.path.join(parent_dir, "karmalog.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("karmalog_module", karmalog_file_path)
karmalog_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(karmalog_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return karmalog_module.karmalog_api(req)