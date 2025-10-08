import os
import importlib.util
import azure.functions as func

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
content_v2_file_path = os.path.join(parent_dir, "content_v2.py")

spec = importlib.util.spec_from_file_location("content_v2_module", content_v2_file_path)
content_v2_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(content_v2_module)

def main(req: func.HttpRequest) -> func.HttpResponse:
    """Entry point for the content_v2 API."""
    return content_v2_module.content_v2_api(req)