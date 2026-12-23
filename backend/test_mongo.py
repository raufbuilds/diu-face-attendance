from dotenv import load_dotenv
from pymongo import MongoClient
import os

load_dotenv(override=True)

uri = os.getenv("MONGODB_URI")

if not uri:
    print("ERROR: MONGODB_URI was not loaded from .env")
    raise SystemExit(1)

try:
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    client.admin.command("ping")
    print("SUCCESS: MongoDB Atlas connection works!")
    print("Database:", os.getenv("DATABASE_NAME", "default"))
    client.close()
except Exception as e:
    print("CONNECTION FAILED:", type(e).__name__)
    print(str(e).split(", full error:")[0])
