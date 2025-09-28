import azure.functions as func
import sys
import os
import json
import logging
import uuid
from datetime import datetime, timezone

# Add parent directory to path to import db utility
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_collection

# Define the app instance for the function decorator
app = func.FunctionApp()

AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")


@app.queue_trigger(name="msg", queue_name="credit-deductions",
                  connection=AZURE_STORAGE_CONNECTION_STRING)
def credit_processor(msg: func.QueueMessage):
    """
    Azure Function triggered by 'credit-deductions' queue.

    This function processes credit deductions against a dedicated 'user_credits' collection.
    1. Validates the message and ensures idempotency using 'chargeId'.
    2. Finds the corresponding user to ensure they exist.
    3. Fetches the user's credit record or creates one if it's their first transaction.
    4. Creates a detailed transaction record in 'credit_transactions'.
    5. Deducts the credit amount from the user's balance in the 'user_credits' collection.
    """
    logging.info('Credit deduction function processed a message.')

    try:
        # --- 1. Parse and Validate the Queue Message ---
        message_body = msg.get_body().decode('utf-8')
        data = json.loads(message_body)
        logging.info(f"Processing message: {data}")

        user_id = data.get("userId")
        cost = data.get("cost")
        charge_id = data.get("chargeId")
        thread_id = data.get("thread_id")
        model_name = data.get("model")

        if not all([user_id, cost, charge_id]):
            logging.error(f"CRITICAL: Message missing required fields. Aborting. Message: {data}")
            return # Acknowledge and remove the poison message

    except (json.JSONDecodeError, AttributeError, KeyError) as e:
        logging.error(f"CRITICAL: Could not parse queue message. Error: {e}. Message: {msg.get_body().decode('utf-8')}")
        return # Acknowledge and remove the poison message

    # --- 2. Connect to Database Collections ---
    users_collection = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
    credits_collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")
    transactions_collection = get_collection("USER_DB_NAME", "CREDIT_TRANSACTION_COLLECTION_NAME")

    if not all([users_collection, credits_collection, transactions_collection]):
        raise ConnectionError("CRITICAL: Failed to connect to one or more database collections.")

    try:
        # --- 3. Idempotency Check (before any writes) ---
        existing_transaction = transactions_collection.find_one({"chargeId": charge_id})
        if existing_transaction:
            logging.warning(f"Duplicate chargeId '{charge_id}' found. Skipping.")
            return

        # --- 4. Verify User Exists ---
        user = users_collection.find_one({"userId": user_id})
        if not user:
            logging.error(f"CRITICAL: User with ID '{user_id}' not found. Cannot process chargeId '{charge_id}'.")
            return

        # --- 5. Get User's Credit Record (or note its absence) ---
        is_first_transaction = False
        credit_record = credits_collection.find_one({"userId": user_id})
        
        if credit_record:
            balance_before = credit_record.get("balance", 0.0)
        else:
            is_first_transaction = True
            balance_before = 0.0
            logging.info(f"No existing credit record for user '{user_id}'. Will create one.")

        balance_after = balance_before - cost

        # --- 6. Create Audit Transaction Record (perform this write first) ---
        transaction_doc = {
            "transactionId": str(uuid.uuid4()),
            "chargeId": charge_id,
            "userId": user_id,
            "creditChange": -cost,
            "balanceBefore": balance_before,
            "balanceAfter": balance_after,
            "transactionDate": datetime.now(timezone.utc).isoformat(),
            "reason": "AI Model Usage",
            "details": {
                "threadId": thread_id,
                "modelUsed": model_name
            }
        }
        transactions_collection.insert_one(transaction_doc)
        logging.info(f"Created transaction record {transaction_doc['transactionId']} for charge {charge_id}.")

        # --- 7. Update or Create the User's Credit Record ---
        if is_first_transaction:
            # Create a new document in the user_credits collection
            new_credit_doc = {
                "creditAccountId": str(uuid.uuid4()),
                "userId": user_id,
                "balance": balance_after,
                "createdAt": datetime.now(timezone.utc).isoformat(),
                "updatedAt": datetime.now(timezone.utc).isoformat()
            }
            credits_collection.insert_one(new_credit_doc)
            logging.info(f"Created new credit record for user '{user_id}'.")
        else:
            # Update the existing document
            credits_collection.update_one(
                {"userId": user_id},
                {
                    "$set": {
                        "balance": balance_after,
                        "updatedAt": datetime.now(timezone.utc).isoformat()
                    }
                }
            )
        
        logging.info(f"Successfully processed charge {charge_id} for user {user_id}. Balance is now {balance_after}.")

    except Exception as e:
        logging.error(f"CRITICAL: An error occurred during transaction for chargeId '{charge_id}'. Error: {e}", exc_info=True)
        # Re-raise to signal failure and trigger a retry for the message.
        raise