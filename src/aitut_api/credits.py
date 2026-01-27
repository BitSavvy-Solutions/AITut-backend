import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

# Add parent directory to path to import db utility
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_collection

app = func.FunctionApp()

# --- PRICING CONFIGURATION (Simple Rate Card) ---
# move this to a DB later
PRICING = {
    "gpt-3.5-turbo": {"input": 0.0000005, "output": 0.0000015}, # $0.50 / $1.50 per 1M tokens
    "gpt-4":         {"input": 0.00003,   "output": 0.00006},   # $30.00 / $60.00 per 1M tokens
}

def handle_get_credits(collection, user_id: str):
    """
    Handles GET /credits/{userId} to fetch a user's credit balance.
    """
    try:
        if not user_id:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "User ID is required in the route."}),
                status_code=400,
                mimetype="application/json"
            )

        logging.info(f"Fetching credit record for userId: {user_id}")
        
        # Find the user's credit record
        credit_record = collection.find_one({"userId": user_id}, {"_id": 0})

        if not credit_record:
            # If a user exists but has never had a transaction, they won't have a credit record.
            # In this case, their balance is effectively 0.
            logging.warning(f"No credit record found for userId: {user_id}. Returning default balance of 0.")
            default_response = {
                "userId": user_id,
                "balance": 0.0,
                "creditAccountId": None,
                "message": "User has no credit history."
            }
            return func.HttpResponse(
                json.dumps({"success": True, "data": default_response}),
                status_code=200,
                mimetype="application/json"
            )

        return func.HttpResponse(
            json.dumps({"success": True, "data": credit_record}),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"GET credits operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Failed to fetch credit information."}),
            status_code=500,
            mimetype="application/json"
        )


def handle_chat_request(req, collection, outputQueueItem: func.Out[func.QueueMessage]):
        """
        Handles POST /chat requests.
        1. Checks Balance (Gatekeeper)
        2. Calls AI (Placeholder)
        3. Calculates Cost
        4. Queues Deduction
        """
        try:
            req_body = req.get_json()
            user_id = req.route_params.get("userId")
            user_prompt = req_body.get("prompt")
            model = req_body.get("model", "gpt-3.5-turbo") # Default to cheaper model

            if not user_id or not user_prompt:
                return func.HttpResponse(
                    json.dumps({"error": "Missing userId or prompt"}), 
                    status_code=400
                )

            # --- 1. THE GATEKEEPER: Check Balance ---
            user_record = collection.find_one({"userId": user_id})
            
            # If user doesn't exist OR balance is 0 or less
            current_balance = user_record.get("balance", 0.0) if user_record else 0.0
            
            if current_balance <= 0:
                logging.info(f"DECLINED: User {user_id} blocked. Insufficient funds: {current_balance}")
                return func.HttpResponse(
                    json.dumps({
                        "success": False, 
                        "error": "Insufficient credits. Please top up.",
                        "code": "INSUFFICIENT_FUNDS" # Frontend looks for this code to show payment modal
                    }),
                    status_code=402, # 402 Payment Required
                    mimetype="application/json"
                )

            # --- 2. CALL AI (Simulated for this example) ---
            # In reality, user call OpenAI/Anthropic here
            # response = openai.ChatCompletion.create(...)
            
            # SIMULATED RESPONSE & USAGE
            ai_response_text = "This is a simulated AI response."
            input_tokens = len(user_prompt.split()) * 1.3  # Rough estimate
            output_tokens = 50 # Rough estimate
            
            # --- 3. CALCULATE COST ---
            rates = PRICING.get(model, PRICING["gpt-3.5-turbo"])
            cost = (input_tokens * rates["input"]) + (output_tokens * rates["output"])

            # --- 4. SEND TO QUEUE (Background Deduction) ---
            queue_payload = {
                "userId": user_id,
                "cost": cost,
                "chargeId": str(uuid.uuid4()),
                "thread_id": req_body.get("thread_id", "unknown"),
                "model": model,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
            # Write to the queue using the output binding
            outputQueueItem.set(json.dumps(queue_payload))
            logging.info(f"PAYMENT PROCESSED: Queued deduction of ${cost} for user {user_id}")

            # --- 5. RETURN RESPONSE TO USER ---
            return func.HttpResponse(
                json.dumps({
                    "success": True, 
                    "response": ai_response_text,
                    "usage": {"input": input_tokens, "output": output_tokens, "cost": cost}
                }),
                status_code=200,
                mimetype="application/json"
            )

        except Exception as e:
            logging.error(f"Chat request failed: {str(e)}")
            return func.HttpResponse(
                json.dumps({"error": "Internal Server Error"}), 
                status_code=500
            )

def credits_api(req: func.HttpRequest, outputQueueItem: func.Out[func.QueueMessage]) -> func.HttpResponse:
    """
    Main entry point for the Credits API.
    NEW: added 'outputQueueItem' to the signature to write to the queue
    """
    logging.info('Credits API function processed a request.')

    # Use the USER_DB and the USER_CREDITS collection
    collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Database connection failed"}),
            status_code=500,
            mimetype="application/json"
        )
    
    method = req.method.upper()
    user_id = req.route_params.get("userId")

    if method == "GET":
        return handle_get_credits(collection, user_id)
    elif method == "POST":
        # assume POST is for Chat/Usage requests
        return handle_chat_request(req, collection, outputQueueItem)
    else:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Method {method} not allowed"}),
            status_code=405,
            mimetype="application/json"
        )