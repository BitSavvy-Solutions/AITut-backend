import azure.functions as func
import logging
import json
import os
import stripe
import sys
import uuid
import math
from datetime import datetime, timezone

# Ensure sibling modules (auth, db) are importable
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))

from db import get_collection
from auth import validate_request_token

# ------------------------------------------------------------------
# CONFIG
# ------------------------------------------------------------------
stripe.api_key = os.environ.get("STRIPE_SECRET_KEY")
endpoint_secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
frontend_url = os.environ.get("FRONTEND_URL", "http://localhost:5173")

# Pricing rules
MIN_AMOUNT_USD = 1.00
MAX_AMOUNT_USD = 20.00
SERVICE_FEE_PERCENT = 0.15

SUPPORT_EMAIL = os.environ.get("SUPPORT_EMAIL", "bitsavvysolves@protonmail.com")


# ------------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------------
def _to_cents(dollars: float) -> int:
    """Convert dollars to Stripe cents, safely rounding away from FP noise."""
    return int(round(dollars * 100))


def _validate_credit_amount(raw_amount) -> float:
    """
    Server-side validation for the credit amount the user wants to buy.
    Raises ValueError with a user-friendly message if invalid.
    """
    try:
        amount = float(raw_amount)
    except (TypeError, ValueError):
        raise ValueError("Amount must be a valid number.")

    if math.isnan(amount) or math.isinf(amount) or amount <= 0:
        raise ValueError("Amount must be a positive number.")

    amount = round(amount, 2)

    if amount < MIN_AMOUNT_USD:
        raise ValueError(f"Minimum purchase is ${MIN_AMOUNT_USD:.2f} USD.")

    if amount > MAX_AMOUNT_USD:
        raise ValueError(f"Maximum purchase is ${MAX_AMOUNT_USD:.2f} USD.")

    return amount


# ------------------------------------------------------------------
# CHECKOUT
# ------------------------------------------------------------------
def create_checkout_session(req: func.HttpRequest) -> func.HttpResponse:
    """
    POST /api/payments/create-checkout

    Body: {
        "amount": 10.00,          // dollars of credits to buy
        "wantsInvoice": false     // optional, default false
    }

    Returns: {
        "success": true,
        "url": "https://checkout.stripe.com/...",
        "breakdown": {
            "creditsUsd": 10.00,
            "feeUsd": 1.50,
            "totalUsd": 11.50
        }
    }
    """
    try:
        # --- 1. Authenticate the caller (not the client-supplied userId) ---
        tokens_collection = get_collection("USER_DB_NAME", "API_TOKENS_COLLECTION_NAME")
        token_doc = validate_request_token(req, tokens_collection)

        if not token_doc:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Unauthorized. Please log in again."}),
                status_code=401,
                mimetype="application/json"
            )

        user_id = token_doc.get("userId")
        if not user_id:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Invalid token: no userId."}),
                status_code=401,
                mimetype="application/json"
            )

        # --- 2. Parse and validate amount server-side ---
        try:
            req_body = req.get_json()
        except ValueError:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Request body must be valid JSON."}),
                status_code=400,
                mimetype="application/json"
            )

        try:
            credits_amount = _validate_credit_amount(req_body.get("amount"))
        except ValueError as e:
            return func.HttpResponse(
                json.dumps({"success": False, "error": str(e)}),
                status_code=400,
                mimetype="application/json"
            )

        # --- 3. Compute pricing breakdown ---
        credits_cents = _to_cents(credits_amount)
        fee_cents = _to_cents(credits_amount * SERVICE_FEE_PERCENT)
        total_cents = credits_cents + fee_cents

        credits_usd = credits_cents / 100.0
        fee_usd = fee_cents / 100.0
        total_usd = total_cents / 100.0

        wants_invoice = bool(req_body.get("wantsInvoice", False))

        # --- 4. Build Stripe Checkout Session ---
        session_kwargs = {
            "payment_method_types": ["card"],
            "line_items": [
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": "AIDA Credits",
                            "description": f"${credits_usd:.2f} USD in platform credits",
                        },
                        "unit_amount": credits_cents,
                    },
                    "quantity": 1,
                },
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": "Service Fee",
                            "description": f"{int(SERVICE_FEE_PERCENT * 100)}% platform service fee",
                        },
                        "unit_amount": fee_cents,
                    },
                    "quantity": 1,
                },
            ],
            "mode": "payment",
            "success_url": f"{frontend_url}/?payment=success&session_id={{CHECKOUT_SESSION_ID}}",
            "cancel_url": f"{frontend_url}/?payment=cancelled",
            "client_reference_id": user_id,
            "metadata": {
                "userId": user_id,
                "creditsUsd": f"{credits_usd:.2f}",
                "feeUsd": f"{fee_usd:.2f}",
                "totalUsd": f"{total_usd:.2f}",
                "wantsInvoice": str(wants_invoice).lower(),
            },
        }

        if wants_invoice:
            session_kwargs["invoice_creation"] = {"enabled": True}

        session = stripe.checkout.Session.create(**session_kwargs)

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "url": session.url,
                "breakdown": {
                    "creditsUsd": credits_usd,
                    "feeUsd": fee_usd,
                    "totalUsd": total_usd,
                }
            }),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"Stripe checkout error: {str(e)}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Unable to create checkout session. Please try again."}),
            status_code=500,
            mimetype="application/json"
        )


# ------------------------------------------------------------------
# WEBHOOK
# ------------------------------------------------------------------
def handle_webhook(req: func.HttpRequest) -> func.HttpResponse:
    """
    POST /api/payments/webhook

    Stripe calls this when a checkout session completes.
    Signature-verified; idempotent; credits the user's balance.
    """
    logging.info("--- STRIPE WEBHOOK RECEIVED ---")

    try:
        payload = req.get_body()
        sig_header = req.headers.get("stripe-signature")
        event = stripe.Webhook.construct_event(payload, sig_header, endpoint_secret)
    except ValueError:
        return func.HttpResponse("Webhook Error: invalid payload", status_code=400)
    except stripe.SignatureVerificationError:
        return func.HttpResponse("Webhook Error: invalid signature", status_code=400)

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"].to_dict()

        # Prefer client_reference_id; fall back to metadata for safety
        user_id = session.get("client_reference_id") or session.get("metadata", {}).get("userId")
        metadata = session.get("metadata", {})

        try:
            credits_usd = float(metadata.get("creditsUsd", 0))
        except (TypeError, ValueError):
            credits_usd = 0.0

        stripe_session_id = session.get("id")

        if not user_id or credits_usd <= 0:
            logging.warning("Skipping event: missing userId or credits amount")
            return func.HttpResponse("Missing metadata", status_code=200)

        ok = update_user_balance(user_id, credits_usd, stripe_session_id, session)
        if not ok:
            # Return 500 so Stripe retries
            return func.HttpResponse("Balance update failed", status_code=500)

    return func.HttpResponse(status_code=200)


def update_user_balance(user_id: str, credits_usd: float, stripe_session_id: str, session: dict) -> bool:
    """
    Idempotently credits a user's balance after a successful Stripe payment.

    Returns:
        True on success or duplicate (already processed).
        False on failure (Stripe will retry).
    """
    try:
        credits_collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")
        transactions_collection = get_collection("USER_DB_NAME", "CREDIT_TRANSACTION_COLLECTION_NAME")

        if credits_collection is None or transactions_collection is None:
            logging.error("ERROR: DB connection failed in update_user_balance")
            return False

        # --- Idempotency: skip if this Stripe session was already processed ---
        existing_transaction = transactions_collection.find_one({"chargeId": stripe_session_id})
        if existing_transaction:
            logging.info(f"Duplicate webhook received for session {stripe_session_id}. Skipping update.")
            return True

        # --- Current balance ---
        current_record = credits_collection.find_one({"userId": user_id})
        balance_before = current_record.get("balance", 0.0) if current_record else 0.0
        balance_after = balance_before + credits_usd

        # --- Pull full breakdown from metadata ---
        metadata = session.get("metadata", {})
        fee_usd = float(metadata.get("feeUsd", 0))
        total_usd = float(metadata.get("totalUsd", 0))

        # --- Record the transaction ---
        transaction_doc = {
            "transactionId": str(uuid.uuid4()),
            "chargeId": stripe_session_id,
            "userId": user_id,
            "creditChange": credits_usd,
            "balanceBefore": balance_before,
            "balanceAfter": balance_after,
            "transactionDate": datetime.now(timezone.utc).isoformat(),
            "type": "CREDIT",
            "reason": "Stripe Top-up",
            "details": {
                "description": f"Purchased ${credits_usd:.2f} USD in credits",
                "provider": "Stripe",
                "currency": "usd",
                "creditsUsd": credits_usd,
                "serviceFeeUsd": fee_usd,
                "totalChargedUsd": total_usd,
                "stripeSessionId": stripe_session_id,
                "wantsInvoice": metadata.get("wantsInvoice", "false") == "true",
            }
        }
        transactions_collection.insert_one(transaction_doc)

        # --- Update user balance ---
        credits_collection.update_one(
            {"userId": user_id},
            {
                "$inc": {"balance": credits_usd},
                "$set": {"updatedAt": datetime.now(timezone.utc).isoformat()},
                "$setOnInsert": {
                    "creditAccountId": str(uuid.uuid4()),
                    "createdAt": datetime.now(timezone.utc).isoformat()
                }
            },
            upsert=True
        )

        logging.info(f"✅ Wallet updated for user {user_id}: +${credits_usd:.2f} (session {stripe_session_id})")
        return True

    except Exception as e:
        logging.error(f"❌ Database update failed: {str(e)}", exc_info=True)
        return False


# ------------------------------------------------------------------
# ENTRYPOINT
# ------------------------------------------------------------------
def main(req: func.HttpRequest) -> func.HttpResponse:
    action = req.route_params.get("action")

    if action == "create-checkout":
        return create_checkout_session(req)
    elif action == "webhook":
        return handle_webhook(req)
    else:
        return func.HttpResponse("Invalid action", status_code=404)