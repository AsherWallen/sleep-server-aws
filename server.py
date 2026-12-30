"""
server.py

Flask server for the Sleep Lab Monitoring System.

This module defines the RESTful API routes that handle communication
between the patient-side client, the monitoring-station client, and
the MongoDB database.
"""

from datetime import datetime, timezone
from flask import Flask, jsonify, request
import database
from database import make_connection

app = Flask(__name__)


@app.route("/rooms", methods=["GET"])
def get_rooms():
    """Handle GET /rooms request.

    Retrieves a list of all room numbers that have been uploaded to
    the server by patient-side clients.

    Returns:
        Flask Response: JSON response containing a list of room number
            strings and a 200 status code, or an error message and
            400 status code if the request fails.
    """
    result, status = get_all_rooms()
    return jsonify(result), status


def get_all_rooms():
    """Return a list of all room numbers stored in the database.

    Queries the patients collection and retrieves the distinct room
    numbers across all patient documents. Returns an empty list if
    no patients have been uploaded yet.

    Returns:
        tuple: A tuple containing a list of room number strings and
            an integer HTTP status code (200 on success, 400 on
            failure).
    """
    try:
        rooms = database.patient_collection.distinct("room")
        return rooms, 200
    except Exception as e:
        return {"error": str(e)}, 400


@app.route("/room/<room_number>", methods=["GET"])
def get_room_info(room_number):
    """Handle GET /room/<room_number> request.

    Retrieves the most recent patient information for the given room
    number, including MRN, name, latest CPAP data, and timestamp.

    Args:
        room_number (str): The room number from the URL.

    Returns:
        Flask Response: JSON response containing patient data and a
            200 status code, or an error message and 400 status code
            if the room is not found.
    """
    result, status = get_latest_patient_in_room(room_number)
    if status == 200:
        result["upload_timestamp"] = result["upload_timestamp"].strftime(
            "%Y-%m-%dT%H:%M:%S")
        if result["latest_cpap"] is not None:
            result["latest_cpap"]["timestamp"] = (
                result["latest_cpap"]["timestamp"].strftime(
                    "%Y-%m-%dT%H:%M:%S")
            )
    return jsonify(result), status


def get_latest_patient_in_room(room_number):
    """Return the most recent patient document for a given room.

    Queries the patients collection for all patients assigned to the
    given room number and returns the one with the most recent
    upload_timestamp. If the patient has CPAP measurements, the
    latest one is included in the response.

    Args:
        room_number (str): The room number to query.

    Returns:
        tuple: A tuple containing a dictionary of patient data and
            an integer HTTP status code (200 on success, 400 if
            room not found or on failure).
    """
    try:
        patients = list(database.patient_collection.find(
            {"room": room_number}))
        if not patients:
            return {"error": "Room not found"}, 400

        latest = max(patients, key=lambda p: p["upload_timestamp"])

        latest_cpap = None
        if latest.get("cpap_measurements"):
            latest_cpap = max(
                latest["cpap_measurements"],
                key=lambda m: m["timestamp"]
            )

        result = {
            "mrn": latest["_id"],
            "name": latest.get("name", ""),
            "room": latest["room"],
            "upload_timestamp": latest["upload_timestamp"],
            "latest_cpap": latest_cpap
        }
        return result, 200
    except Exception as e:
        return {"error": str(e)}, 400


@app.route("/room/<room_number>/timestamps", methods=["GET"])
def get_room_timestamps(room_number):
    """Handle GET /room/<room_number>/timestamps request.

    Retrieves all CPAP data timestamps for the current patient in the
    room with the given room number.

    Args:
        room_number (str): The room number from the URL.

    Returns:
        Flask Response: JSON response containing a list of CPAP
            timestamps for the current patient in the given room and a
            200 status code, or an error message and 400 status code
            if the room is not found.
    """
    result, status = get_all_timestamps_for_room(room_number)
    if status == 200:
        result = [ts.strftime("%Y-%m-%dT%H:%M:%S") for ts in result]
    return jsonify(result), status


def get_all_timestamps_for_room(room_number):
    """Return all CPAP data timestamps for the current patient in a room.

    Queries the patients collection for all patients assigned to the
    given room number and returns the one with the most recent
    upload_timestamp. Extracts all timestamps from the CPAP
    measurements for that patient.

    Args:
        room_number (str): The room number to query.

    Returns:
        tuple: A tuple containing a list of timestamps and an integer
            HTTP status code (200 on success, 400 if room not found
            or on failure).
    """
    try:
        patients = list(database.patient_collection.find(
            {"room": room_number}))
        if not patients:
            return {"error": "Room not found"}, 400

        latest = max(patients, key=lambda patient: patient["upload_timestamp"])

        timestamps = []
        if latest.get("cpap_measurements"):
            timestamps = [m["timestamp"] for m in latest["cpap_measurements"]]

        return timestamps, 200
    except Exception as e:
        return {"error": str(e)}, 400


@app.route("/room/<room_number>/cpap/<timestamp>", methods=["GET"])
def get_flow_image_room_number_cpap_timestamp(room_number, timestamp):
    """Handle GET /room/<room_number>/cpap/<timestamp> request.

    Retrieves the base64-encoded flow image representing CPAP data
    from the given timestamp for the current patient in the room
    with the given room number.

    Args:
        room_number (str): The room number from the URL.
        timestamp (str): The timestamp from the URL.

    Returns:
        Flask Response: JSON response containing the base64-encoded
            flow image for the requested CPAP data and a 200 status
            code, or an error message and 400 status code if the room or
            timestamp is not found.
    """

    result, status = get_b64_image_from_room_and_timestamp(
        room_number, timestamp)
    return jsonify(result), status


def get_b64_image_from_room_and_timestamp(room_number, timestamp):
    """Return the base64-encoded flow image for the current patient
    in a room, at a given timestamp.

    Determines the current/latest patient in the given room and
    iterates through their CPAP data to extract the base64-encoded
    flow image associated with the given timestamp.

    Args:
        room_number (str): The room number to query.
        timestamp (str): The timestamp to query.

    Returns:
        tuple: A tuple containing the base64-encoded flow image and
            an integer HTTP status code (200 on success, 400 if room
            not found or on failure).
    """
    try:
        patients = list(database.patient_collection.find(
            {"room": room_number}))
        if not patients or len(patients) == 0:
            return {"error": "Room not found"}, 400

        latest = max(patients, key=lambda p: p["upload_timestamp"])

        if "cpap_measurements" not in latest:
            return {"error": "Key not found"}, 400
        measurements = latest["cpap_measurements"]
        if not isinstance(measurements, list) or len(measurements) == 0:
            return {"error": "No CPAP data found"}, 400

        match = next(
            (m for m in measurements
             if m.get("timestamp") is not None
             and m["timestamp"].strftime("%Y-%m-%dT%H:%M:%S") == timestamp),
            None
        )
        if match is None:
            return {"error": "Timestamp not found"}, 400

        return match["flow_image"], 200
    except Exception as e:
        return {"error": str(e)}, 400


@app.route("/room/<room_number>/commanded_pressure", methods=["GET"])
def get_commanded_pressure(room_number):
    """Handle GET /room/<room_number>/commanded_pressure request.

    Retrieves the most recently commanded CPAP pressure for the
    current patient in the given room, if one has been set by the
    monitoring station.

    Args:
        room_number (str): The room number from the URL.

    Returns:
        Flask Response: JSON response containing the commanded
            pressure integer and a 200 status code, or an error
            message and 404 status code if no commanded pressure
            exists, or 400 if the room is not found.
    """
    result, status = get_commanded_pressure_for_room(room_number)
    return jsonify(result), status


def get_commanded_pressure_for_room(room_number):
    """Return the commanded CPAP pressure for the current patient in a room.

    Queries the patients collection for all patients assigned to the
    given room number and returns the commanded_pressure field from
    the most recent patient. Returns a 404 if no commanded pressure
    has been set yet.

    Args:
        room_number (str): The room number to query.

    Returns:
        tuple: A tuple containing the commanded pressure integer and
            an integer HTTP status code (200 on success, 404 if no
            commanded pressure exists, 400 if room not found or on
            failure).
    """
    try:
        patients = list(database.patient_collection.find(
            {"room": room_number}))
        if not patients:
            return {"error": "Room not found"}, 400

        latest = max(patients, key=lambda p: p["upload_timestamp"])

        commanded_pressure = latest.get("commanded_pressure")
        if commanded_pressure is None:
            return {"error": "No commanded pressure set"}, 404

        return commanded_pressure, 200
    except Exception as e:
        return {"error": str(e)}, 400


@app.route("/room/<room_number>/commanded_pressure", methods=["POST"])
def post_commanded_pressure(room_number):
    """Handle POST /room/<room_number>/commanded_pressure request.

    Accepts a new CPAP pressure value from the monitoring station
    and stores it as the commanded pressure for the most recent
    patient in the given room.

    Args:
        room_number (str): The room number from the URL.

    Returns:
        Flask Response: JSON response containing a success message
            and 200 status code, or an error message and 400 status
            code if validation fails or the room is not found.
    """
    data = request.get_json()
    result, status = set_commanded_pressure_for_room(room_number, data)
    return jsonify(result), status


def set_commanded_pressure_for_room(room_number, data):
    """Validate and store a new commanded pressure for a room.

    Validates that the input contains a pressure value that is an
    integer between 4 and 25 inclusive, then updates the commanded
    pressure field for the most recent patient in the given room.

    Args:
        room_number (str): The room number to update.
        data (dict): JSON input dictionary expected to contain a
            'commanded_pressure' key with an integer value.

    Returns:
        tuple: A tuple containing a result message dictionary and
            an integer HTTP status code (200 on success, 400 if
            validation fails or room is not found).
    """
    try:
        if data is None or "commanded_pressure" not in data:
            return {"error": "Missing commanded_pressure field"}, 400

        pressure = data["commanded_pressure"]

        if not isinstance(pressure, int):
            return {"error": "commanded_pressure must be an integer"}, 400

        if pressure < 4 or pressure > 25:
            return {
                "error": "commanded_pressure must be between 4 and 25"
            }, 400

        patients = list(database.patient_collection.find(
            {"room": room_number}))
        if not patients:
            return {"error": "Room not found"}, 400

        latest = max(patients, key=lambda p: p["upload_timestamp"])

        database.patient_collection.update_one(
            {"_id": latest["_id"]},
            {"$set": {"commanded_pressure": pressure}}
        )

        return {"message": "Commanded pressure updated successfully"}, 200
    except Exception as e:
        return {"error": str(e)}, 400


@app.route("/patient/upload", methods=["POST"])
def upload_patient_data():
    """Handle POST /patient/upload request.

    Accepts MRN, room number, and optionally name, CPAP pressure,
    breathing rate, apnea count, and flow image. Creates a new record
    if the MRN/room is not found, appends CPAP data if the patient
    already exists, and updates the name if provided. A timestamp is
    stored with each CPAP measurement.

    Returns:
        Flask Response: JSON response containing a success message and
            a 200 status code, or an error message and 400 status code
            on validation failure.
    """
    data = request.get_json()
    result, status = validate_patient_data(data)
    return jsonify(result), status


def validate_patient_data(data):
    """Validate fields and create a new patient record.

    Validates required fields, then checks if the MRN already exists.
    If it does, delegates to update_patient. Otherwise builds and
    inserts a new patient document. Optional fields (name,
    upload_timestamp, commanded_pressure) are included if provided.
    CPAP fields (pressure, breathing_rate, apnea_count, flow_image)
    are grouped into a cpap_measurements entry with the timestamp.

    Args:
        data (dict): The parsed JSON body from the upload request.

    Returns:
        tuple: A tuple containing a result dictionary and a status code
            (200 on success, 400 on failure).
    """
    mrn = data.get("mrn")
    name = data.get("name")
    room = data.get("room")
    timestamp = data.get("timestamp")
    pressure = data.get("pressure")
    breathing_rate = data.get("breathing_rate")
    apnea_count = data.get("apnea_count")
    flow_image = data.get("flow_image")
    commanded_pressure = data.get("commanded_pressure")

    if not isinstance(mrn, int):
        return {"error": "MRN must be an integer"}, 400

    if database.patient_collection.find_one({"_id": mrn}) is not None:
        return update_patient(data)

    if not isinstance(room, str) or not room.strip():
        return {"error": "Room number must be a non-empty string"}, 400

    patient = {"_id": mrn, "room": room}

    patient["upload_timestamp"] = datetime.now(timezone.utc)

    if name is not None:
        patient["name"] = name
    if commanded_pressure is not None:
        patient["commanded_pressure"] = commanded_pressure

    cpap = {}
    for key, val in [("pressure", pressure),
                     ("breathing_rate", breathing_rate),
                     ("apnea_count", apnea_count),
                     ("flow_image", flow_image)]:
        if val is not None:
            cpap[key] = val
    if cpap:
        cpap["timestamp"] = (datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S")
                             if timestamp is not None
                             else datetime.now(timezone.utc))
        patient["cpap_measurements"] = [cpap]

    database.patient_collection.insert_one(patient)
    return {"message": f"Patient with mrn {mrn} created successfully"}, 200


def update_patient(data):
    """Update an existing patient record.

    Updates name, upload_timestamp, and commanded_pressure if provided.
    Appends a new entry to cpap_measurements if any CPAP fields are
    present (pressure, breathing_rate, apnea_count, flow_image).

    Args:
        data (dict): The JSON dict received from the GET route

    Returns:
        tuple: A tuple containing a result dictionary and a status code
            (200 on success, 400 on failure).
    """
    mrn = data.get("mrn")
    name = data.get("name")
    timestamp = data.get("timestamp")
    pressure = data.get("pressure")
    breathing_rate = data.get("breathing_rate")
    apnea_count = data.get("apnea_count")
    flow_image = data.get("flow_image")
    commanded_pressure = data.get("commanded_pressure")

    updates = {}
    if name is not None:
        updates["name"] = name
    if timestamp is not None:
        updates["upload_timestamp"] = datetime.strptime(
            timestamp, "%Y-%m-%dT%H:%M:%S")
    if commanded_pressure is not None:
        updates["commanded_pressure"] = commanded_pressure
    if updates:
        database.patient_collection.update_one({"_id": mrn}, {"$set": updates})

    cpap = {}
    for key, val in [("pressure", pressure),
                     ("breathing_rate", breathing_rate),
                     ("apnea_count", apnea_count),
                     ("flow_image", flow_image)]:
        if val is not None:
            cpap[key] = val
    if cpap:
        cpap["timestamp"] = (datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S")
                             if timestamp is not None
                             else datetime.now(timezone.utc))
        database.patient_collection.update_one(
            {"_id": mrn},
            {"$push": {"cpap_measurements": cpap}}
        )

    return {"message": f"Patient with mrn {mrn} updated successfully"}, 200


if __name__ == "__main__":
    make_connection()
    app.run(host="0.0.0.0", port=5000)
