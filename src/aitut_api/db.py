import os
import logging
from pymongo import MongoClient
from dotenv import load_dotenv

# load variables from .env (local dev)
load_dotenv()

# Keep a single client instance to reuse across func calls
_client_cache ={}

def get_client():
    """
    Get or create a cached MongoDB client using the shared connection URI.

    Returns:
        MongoClient: A MongoClient instance connected via MONGODB_URI.
                     Returns None if the environment variable is missing.
    """
    uri = os.getenv("MONGODB_URI")
    if not uri:
        logging.error("Environment variable 'MONGODB_URI' is not set.")
        return None

    if uri in _client_cache:
        return _client_cache[uri]

    client = MongoClient(uri)
    _client_cache[uri] = client
    return client

def get_database(db_env_var):
    """
    Get a specific MongoDB database by using the provided database name env variable.

    Args:
        db_env_var (str): The name of the environment variable that stores the DB name.

    Returns:
        Database: A MongoDB database instance, or None if the DB name is missing.
    """
    client = get_client()
    if client is None:
        return None

    db_name = os.getenv(db_env_var)
    if not db_name:
        logging.error(f"Environment variable '{db_env_var}' is not set.")
        return None

    return client[db_name]

def get_collection(db_env_var, collection_env_var):
    logging.info(f"Connecting to DB: {os.getenv(db_env_var)} / Collection: {os.getenv(collection_env_var)}")

    """
    Get a specific collection from a specific MongoDB database.

    Args:
        db_env_var (str): The name of the environment variable for the database name.
        collection_env_var (str): The name of the environment variable for the collection name.

    Returns:
        Collection: A MongoDB collection instance, or None if env vars are missing.
    """
    db = get_database(db_env_var)
    if db is None:
        return None

    collection_name = os.getenv(collection_env_var)
    if not collection_name:
        logging.error(f"Environment variable '{collection_env_var}' is not set.")
        return None

    return db[collection_name]