import os
import importlib.util
import azure.functions as func

# Get the path to credit_processor.py in the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
credit_processor_file_path = os.path.join(parent_dir, "credit_processor.py")

# Import the module directly by file path
spec = importlib.util.spec_from_file_location("credit_processor_module", credit_processor_file_path)
credit_processor_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(credit_processor_module)

# Create the main function that Azure Functions expects
def main(req: func.QueueMessage) -> None:
    return credit_processor_module.credit_processor(req)