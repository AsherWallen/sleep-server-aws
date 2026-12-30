"""
database.py

MongoDB database connection and collection access for the Sleep Lab
Monitoring System.

This module initializes the connection to the MongoDB Atlas instance
and exposes the patients collection used throughout the server. All
server-side modules should import from here rather than connecting
independently.

Expected patient document structure:
{
    "_id": 1001,
    "name": "Jane Smith",
    "room": "101",
    "upload_timestamp": <datetime object>,
    "cpap_measurements": [
        {
            "pressure": 10,
            "breathing_rate": 14.5,
            "apnea_count": 1,
            "flow_image": "<base64 string>",
            "timestamp": <datetime object>
        }
    ],
    "commanded_pressure": null
}

Datetime objects are stored internally as timezone-aware UTC datetimes.
When serialized to the API, timestamps use the format "%Y-%m-%dT%H:%M:%S"
(no timezone suffix) to ensure URL-safe strings in routes.

A datetime object can be generated as follows:
    date_obj_str = "2004-06-16T13:13:00"
    date_obj = datetime.fromisoformat(date_obj_str)
or:
    date_obj = datetime.strptime(date_obj_str, "%Y-%m-%dT%H:%M:%S")

Alternatively, a timestamp for the current time can be generated with:
    date_obj = datetime.now(timezone.utc)
and converted back to an API-safe string:
    date_obj_str = date_obj.strftime("%Y-%m-%dT%H:%M:%S")
"""

import os
from pymongo import MongoClient
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

URI = os.environ.get("MONGO_URI")

client = None
database = None
patient_collection = None


def make_connection(uri=URI):
    """Connect to MongoDB and initialize the patient collection.

    Establishes a connection to the MongoDB Atlas cluster and sets
    the global client, database, and patient_collection variables
    for use by all server routes. Should be called once at server
    startup.

    Args:
        uri (str): MongoDB connection string. Defaults to the Atlas
            URI defined in the MONGO_URI environment variable, without
            a hardcoded fallback.

    Returns:
        None
    
    Raises:
        RuntimeError: If no connection string is set.
    """
    global client, database, patient_collection

    if uri is None:
        raise RuntimeError(
            "MONGO_URI is not set. Add it to .env or the environment.")

    client = MongoClient(uri)
    client.admin.command({"ping": 1})
    database = client["final_project"]
    patient_collection = database["patients"]


def main():
    """Run database connection setup.

    Calls make_connection to establish the MongoDB connection.
    Intended for manual testing of the database connection only.

    Returns:
        None
    """
    make_connection()


if __name__ == "__main__":
    main()
