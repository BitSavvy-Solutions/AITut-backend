import os
import importlib.util
import azure.functions as func

# Get the path to payments.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
payments_file_path = os.path.join(parent_dir, "payments.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("payments_module", payments_file_path)
payments_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(payments_module)

# Create the main function that Azure Functions expects
def main(req: func.HttpRequest) -> func.HttpResponse:
    return payments_module.main(req)