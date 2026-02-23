import sys
import os
import json
import logging
import uuid
from datetime import datetime, timezone
import azure.functions as func

# Add parent directory to path to import db utility
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_collection

def main(msg: func.QueueMessage):
    """
    Azure Function triggered by 'credit-deductions' queue (V1 Programming Model).
    """
    logging.info('>>> INITIALIZE: Credit deduction function processed a message (V1 Model). <<<')

    try:
        # --- 1. Parse and Validate the Queue Message ---
        # Use the built-in get_json() method. It handles byte decoding and parsing.
        data = msg.get_json()
        logging.info(f"Processing message: {data}")

        user_id = data.get("userId")
        cost = data.get("cost")
        charge_id = data.get("chargeId")
        thread_id = data.get("thread_id")
        model_name = data.get("model")

        if not all([user_id, cost, charge_id]):
            logging.error(f"CRITICAL: Message missing required fields. Aborting. Message: {data}")
            return

    except ValueError as e: # get_json() raises ValueError on failure
        # Log the raw message body for better debugging if parsing fails.
        raw_body = msg.get_body().decode('utf-8', errors='ignore')
        logging.error(f"CRITICAL: Could not parse queue message as JSON. Error: {e}. Raw Body: '{raw_body}'")
        return
    except Exception as e:
        logging.error(f"An unexpected error occurred during message parsing: {e}")
        return

    # --- 2. Connect to Database Collections ---
    users_collection = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
    credits_collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")
    transactions_collection = get_collection("USER_DB_NAME", "CREDIT_TRANSACTION_COLLECTION_NAME")

    # === THIS IS THE FIX ===
    if users_collection is None or credits_collection is None or transactions_collection is None:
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
        raise