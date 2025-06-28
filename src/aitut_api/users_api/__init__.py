import os
import importlib.util
import azure.functions as func

# Get the path to users.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
users_file_path = os.path.join(parent_dir, "users.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("users_module", users_file_path)
users_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(users_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return users_module.users_api(req)