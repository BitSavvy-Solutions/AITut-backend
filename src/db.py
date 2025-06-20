import os
from pymongo import MongoClient
from dotenv import load_dotenv

# load variables from .env
load_dotenv()

# connect to MongoDB
MONGODB_URI = os.getenv("MONGODB_URI")
DATABASE_NAME = os.getenv("DATABASE_NAME")
COLLECTION_NAME = os.getenv("COLLECTION_NAME")

client = MongoClient(MONGODB_URI)
db = client[DATABASE_NAME]
collection = db[COLLECTION_NAME]

print("Connected to MongoDB Database")