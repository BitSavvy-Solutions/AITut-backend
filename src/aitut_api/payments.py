import azure.functions as func
import logging
import json
import os
import stripe
import sys
import uuid
from datetime import datetime, timezone

from db import get_collection

# Configure Stripe
stripe.api_key = os.environ.get("STRIPE_SECRET_KEY")
endpoint_secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:5173")


def create_checkout_session(req):
    """
    Step 1: Create the Stripe Payment Link
    User buys $20 -> We add $20 to their balance.
    """
    try:
        req_body = req.get_json()
        user_id = req_body.get('userId')
        amount_dollars = float(req_body.get('amount', 20)) # Force conversion to float to handle strings like "5" or "5.50"

        if not user_id:
            return func.HttpResponse(
                json.dumps({"error": "Missing userId"}), 
                status_code=400
            )

        # Create Stripe Session
        session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'usd',
                    'product_data': {
                        'name': 'AI Platform Credits',
                        'description': f'Add ${amount_dollars} to your wallet',
                    },
                    'unit_amount': int(amount_dollars * 100), # Stripe uses cents
                },
                'quantity': 1,
            }],
            mode='payment',
            success_url=f"{frontend_url}/?payment=success",
            cancel_url=f"{frontend_url}/?payment=cancelled",
            metadata={
                "userId": user_id,
                "balanceToAdd": str(amount_dollars)
            }
        )

        return func.HttpResponse(
            json.dumps({"url": session.url}),
            status_code=200,
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"Stripe Error: {str(e)}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}), 
            status_code=500
        )


def handle_webhook(req):
    """
    Step 2: Listen for 'Payment Success' and update DB
    """
    
    try:
        logging.info(f"\n--- WEBHOOK RECEIVED ---")

        payload = req.get_body()
        sig_header = req.headers.get('stripe-signature')
        
        event = stripe.Webhook.construct_event(
            payload, sig_header, endpoint_secret
        )
    except Exception as e:
        return func.HttpResponse(f"Webhook Error: {str(e)}", status_code=400)

    # Handle the event
    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        
        # Extract data from metadata
        # then, get the dollar amount directly
        user_id = session.get("metadata", {}).get("userId")
        balance_to_add = float(session.get("metadata", {}).get("balanceToAdd", 0))

        # 1. GET THE STRIPE ID
        stripe_session_id = session.get("id") 

        print(f"Metadata - User: {user_id}, Add: {balance_to_add}")

        if user_id and balance_to_add > 0:
            logging.info(f"=== PAYMENT SUCCESS: Adding ${balance_to_add} credits to {user_id} ===")
            update_user_balance(user_id, balance_to_add, stripe_session_id) # 2. PASS IT TO THE FUNCTION
        else:
            print(" >>> SKIPPING: Missing metadata")

    return func.HttpResponse(status_code=200)


def update_user_balance(user_id, amount, charge_id=None):
    """
    DB update: Balance is now stored in DOLLARS (Float)
    """
    try:
        credits_collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")
        transactions_collection = get_collection("USER_DB_NAME", "CREDIT_TRANSACTION_COLLECTION_NAME")

        if credits_collection is None:
            logging.error("ERROR: DB Connection Failed")
            return
        
        # --- SECURITY FIX: PREVENT DUPLICATES ---
        # Check if we already processed this Stripe Charge ID
        existing_transaction = transactions_collection.find_one({"chargeId": charge_id})
        
        if existing_transaction:
            logging.info(f"⚠️ Duplicate Webhook received for {charge_id}. Skipping update.")
            return # STOP HERE.
        
        # Get current balance for history
        current_record = credits_collection.find_one({"userId": user_id})
        balance_before = current_record.get("balance", 0.0) if current_record else 0.0
        balance_after = balance_before + amount


        # 3. USE THE STRIPE ID (OR FALLBACK TO UUID IF MISSING)
        final_charge_id = charge_id if charge_id else str(uuid.uuid4())

        # 1. Add Transaction Record
        transactions_collection.insert_one({
            "transactionId": str(uuid.uuid4()),
            "chargeId": final_charge_id, 
            "userId": user_id,
            "creditChange": amount, 
            "balanceBefore": balance_before,
            "balanceAfter": balance_after,
            "transactionDate": datetime.now(timezone.utc).isoformat(),
            "type": "CREDIT", 
            "reason": "Stripe Top-up",
            "details": {
                "description": f"Purchased ${amount}",
                "provider": "Stripe"
            }
        })

        # 2. Update User Balance (Upsert)
        credits_collection.update_one(
            {"userId": user_id},
            {
                "$inc": {"balance": amount},
                "$set": {"updatedAt": datetime.now(timezone.utc).isoformat()},
                "$setOnInsert": {
                    "creditAccountId": str(uuid.uuid4()),
                    "createdAt": datetime.now(timezone.utc).isoformat()
                }
            },
            upsert=True
        )
        logging.info(f"✅ Wallet updated for user {user_id}: +${amount}")

    except Exception as e:
        logging.error(f"❌ Database Update Failed: {str(e)}")


def main(req: func.HttpRequest) -> func.HttpResponse:
    """
    Main Entry Point
    """
    action = req.route_params.get('action')

    if action == "create-checkout":
        return create_checkout_session(req)
    elif action == "webhook":
        return handle_webhook(req)
    else:
        return func.HttpResponse("Invalid action", status_code=404)