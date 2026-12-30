"""Unit tests for server.py routes."""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from server import (app,
                    get_all_rooms,
                    get_latest_patient_in_room,
                    get_all_timestamps_for_room,
                    get_b64_image_from_room_and_timestamp,
                    get_commanded_pressure_for_room,
                    set_commanded_pressure_for_room,
                    validate_patient_data,
                    update_patient)


@pytest.fixture
def client():
    """Create a Flask test client.

    Configures the Flask app in testing mode and returns a test
    client for making requests to the server routes.

    Returns:
        FlaskClient: A test client for the Flask application.
    """
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_get_all_rooms_returns_list():
    """Test that get_all_rooms returns a list and 200 status.

    Verifies that when the database contains patient documents,
    get_all_rooms returns a list of room numbers with a 200
    status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.distinct.return_value = ["101", "102"]
        result, status = get_all_rooms()
        assert status == 200
        assert result == ["101", "102"]


def test_get_all_rooms_returns_empty_list():
    """Test that get_all_rooms returns empty list when no patients.

    Verifies that when the database has no patient documents,
    get_all_rooms returns an empty list with a 200 status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.distinct.return_value = []
        result, status = get_all_rooms()
        assert status == 200
        assert result == []


def test_get_all_rooms_handles_exception():
    """Test that get_all_rooms handles database errors gracefully.

    Verifies that when the database raises an exception,
    get_all_rooms returns a 400 status code with an error message
    rather than crashing.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.distinct.side_effect = Exception("DB error")
        result, status = get_all_rooms()
        assert status == 400
        assert "error" in result


def test_get_rooms_route_success(client):
    """Test that GET /rooms route returns 200 with room list.

    Verifies that the /rooms endpoint returns a 200 status code
    and a JSON list of room numbers when the database query
    succeeds.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.distinct.return_value = ["101", "102"]
        response = client.get("/rooms")
        assert response.status_code == 200
        assert response.get_json() == ["101", "102"]


def test_get_rooms_route_empty(client):
    """Test that GET /rooms route returns empty list when no rooms.

    Verifies that the /rooms endpoint returns a 200 status code
    and an empty JSON list when no patients exist in the database.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.distinct.return_value = []
        response = client.get("/rooms")
        assert response.status_code == 200
        assert response.get_json() == []


def test_get_latest_patient_in_room_success():
    """Test that get_latest_patient_in_room returns patient data.

    Verifies that when a room has patients, the function returns
    the most recent patient's data with a 200 status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [
                    {
                        "pressure": 10,
                        "breathing_rate": 14.5,
                        "apnea_count": 1,
                        "flow_image": "abc123",
                        "timestamp": datetime.fromisoformat(
                            "2026-04-19T10:30:00+00:00")
                    }
                ],
                "commanded_pressure": None
            }
        ]
        result, status = get_latest_patient_in_room("101")
        assert status == 200
        assert result["mrn"] == 1001
        assert result["name"] == "Jane Smith"
        assert result["latest_cpap"] is not None


def test_get_latest_patient_in_room_no_cpap():
    """Test get_latest_patient_in_room when no CPAP data exists.

    Verifies that when a patient has no CPAP measurements, the
    function still returns 200 with latest_cpap set to None.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1002,
                "name": "John Doe",
                "room": "102",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T11:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        result, status = get_latest_patient_in_room("102")
        assert status == 200
        assert result["latest_cpap"] is None


def test_get_latest_patient_in_room_not_found():
    """Test get_latest_patient_in_room when room does not exist.

    Verifies that when no patients are found for the given room
    number, the function returns a 400 status code with an error
    message.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = []
        result, status = get_latest_patient_in_room("999")
        assert status == 400
        assert "error" in result


def test_get_latest_patient_in_room_returns_most_recent():
    """Test that get_latest_patient_in_room returns most recent patient.

    Verifies that when multiple patients have been in the same room,
    the function returns the one with the most recent upload_timestamp.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T09:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            },
            {
                "_id": 1002,
                "name": "John Doe",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T11:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        result, status = get_latest_patient_in_room("101")
        assert status == 200
        assert result["mrn"] == 1002


def test_get_room_info_route_success(client):
    """Test that GET /room/<room_number> returns 200 with patient data.

    Verifies that the route returns a 200 status code and correct
    patient data when the room exists in the database.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:30:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        response = client.get("/room/101")
        assert response.status_code == 200
        assert response.get_json()["mrn"] == 1001


def test_get_room_info_route_not_found(client):
    """Test that GET /room/<room_number> returns 400 when room missing.

    Verifies that the route returns a 400 status code when the
    requested room number does not exist in the database.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = []
        response = client.get("/room/999")
        assert response.status_code == 400


def test_get_all_timestamps_for_room_success():
    with patch("database.patient_collection") as mock_col:
        ts1_str = "2026-04-19T10:30:00"
        ts1 = datetime.fromisoformat(ts1_str)
        ts2_str = "2026-04-19T11:00:00"
        ts2 = datetime.fromisoformat(ts2_str)
        ts3_str = "2026-04-19T11:30:00"
        ts3 = datetime.fromisoformat(ts3_str)
        expected = [ts1, ts2, ts3]

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {"timestamp": ts1},
                    {"timestamp": ts2},
                    {"timestamp": ts3}
                ],
                "commanded_pressure": None
            }
        ]
        result, status = get_all_timestamps_for_room("67")
        assert status == 200
        assert result == expected


def test_get_all_timestamps_for_room_no_measurements():
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        result, status = get_all_timestamps_for_room("67")
        assert status == 200
        assert result == []


def test_get_all_timestamps_for_room_not_found():
    result, status = get_all_timestamps_for_room("999")
    assert status == 400
    assert "error" in result


def test_get_all_timestamps_for_room_most_recent_patient():
    with patch("database.patient_collection") as mock_col:
        ts1 = datetime.fromisoformat("2026-04-19T10:00:00+00:00")
        ts2 = datetime.fromisoformat("2026-04-19T11:00:00+00:00")

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T09:00:00+00:00"
                ),
                "cpap_measurements": [{"timestamp": ts1}],
                "commanded_pressure": None
            },
            {
                "_id": 1001,
                "name": "John Doe",
                "room": "67",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T12:00:00+00:00"
                ),
                "cpap_measurements": [{"timestamp": ts2}],
                "commanded_pressure": None
            }
        ]
        result, status = get_all_timestamps_for_room("67")
        assert status == 200
        assert result == [ts2]


def test_get_all_timestamps_for_room_handles_exception():
    with patch("database.patient_collection") as mock_col:
        mock_col.find.side_effect = Exception("DB error")
        result, status = get_all_timestamps_for_room("67")
        assert status == 400
        assert "error" in result


def test_get_room_timestamps_route_success(client):
    with patch("database.patient_collection") as mock_col:
        ts1_str = "2026-04-19T10:30:00"
        ts1 = datetime.fromisoformat(ts1_str)
        ts2_str = "2026-04-19T11:00:00"
        ts2 = datetime.fromisoformat(ts2_str)

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {"timestamp": ts1},
                    {"timestamp": ts2}
                ],
                "commanded_pressure": None
            }
        ]
        response = client.get("/room/67/timestamps")
        assert response.status_code == 200
        assert response.get_json() == [ts1_str, ts2_str]


def test_get_room_timestamps_route_not_found(client):
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = []
        response = client.get("/room/999/timestamps")
        assert response.status_code == 400
        assert "error" in response.get_json()


def test_get_room_timestamps_route_no_measurements(client):
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        response = client.get("/room/67/timestamps")
        assert response.status_code == 200
        assert response.get_json() == []


def test_get_b64_image_from_room_and_timestamp_success():
    with patch("database.patient_collection") as mock_col:
        ts = datetime.now(timezone.utc)
        expected_b64 = "alw107"

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {
                        "timestamp": ts,
                        "flow_image": expected_b64
                    }
                ],
                "commanded_pressure": None
            }
        ]
        result, status = get_b64_image_from_room_and_timestamp(
            "67", ts.strftime("%Y-%m-%dT%H:%M:%S"))
        assert status == 200
        assert result == expected_b64


def test_get_b64_image_from_room_and_timestamp_no_room():
    with patch("database.patient_collection") as mock_col:
        ts = datetime.now(timezone.utc)

        result, status = get_b64_image_from_room_and_timestamp(
            "67", ts.strftime("%Y-%m-%dT%H:%M:%S"))
        assert status == 400
        assert "Room not found" in result["error"]


def test_get_b64_image_from_room_and_timestamp_key_missing():
    with patch("database.patient_collection") as mock_col:
        ts = datetime.now(timezone.utc)

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "commanded_pressure": None
            }
        ]

        result, status = get_b64_image_from_room_and_timestamp(
            "67", ts.strftime("%Y-%m-%dT%H:%M:%S"))
        assert status == 400
        assert "Key not found" in result["error"]


@pytest.mark.parametrize("cpap_measurements", [
    [],   # empty list
    {},   # dict not list
    None  # None not list
])
def test_get_b64_image_from_room_and_timestamp_bad_cpap(cpap_measurements):
    with patch("database.patient_collection") as mock_col:
        ts = datetime.now(timezone.utc)

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": cpap_measurements,
                "commanded_pressure": None
            }
        ]

        result, status = get_b64_image_from_room_and_timestamp(
            "67", ts.strftime("%Y-%m-%dT%H:%M:%S"))
        assert status == 400
        assert "No CPAP data found" in result["error"]


def test_get_b64_image_from_room_and_timestamp_no_match():
    with patch("database.patient_collection") as mock_col:
        ts = datetime.now(timezone.utc)

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {
                        "timestamp": None
                    }
                ],
                "commanded_pressure": None
            }
        ]

        result, status = get_b64_image_from_room_and_timestamp(
            "67", ts.strftime("%Y-%m-%dT%H:%M:%S"))
        assert status == 400
        assert "Timestamp not found" in result["error"]


def test_get_b64_image_from_room_and_timestamp_multiple_measurements():
    with patch("database.patient_collection") as mock_col:
        ts = datetime.now(timezone.utc)
        expected_b64 = "alw107"
        red_herring_b64 = "walash5331"

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {
                        "timestamp": ts - timedelta(minutes=5),
                        "flow_image": red_herring_b64
                    },
                    {
                        "timestamp": ts,
                        "flow_image": expected_b64
                    }
                ],
                "commanded_pressure": None
            }
        ]
        result, status = get_b64_image_from_room_and_timestamp(
            "67", ts.strftime("%Y-%m-%dT%H:%M:%S"))
        assert status == 200
        assert result == expected_b64


def test_get_b64_image_from_room_and_timestamp_exception():
    with patch("database.patient_collection") as mock_col:
        mock_col.find.side_effect = Exception("DB error")
        result, status = get_b64_image_from_room_and_timestamp(
            "67", "2026-01-01T00:00:00"
        )
        assert status == 400 and "error" in result


def test_get_flow_image_route_success(client):
    with patch("database.patient_collection") as mock_col:
        ts_str = "2026-04-19T10:30:00"
        ts = datetime.fromisoformat(ts_str)

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {
                        "timestamp": ts,
                        "flow_image": ts_str
                    }
                ],
                "commanded_pressure": None
            }
        ]
        response = client.get(f"/room/67/cpap/{ts_str}")
        assert response.status_code == 200
        assert response.get_json() == ts_str


def test_get_flow_image_route_room_not_found(client):
    with patch("database.patient_collection") as mock_col:
        ts_str = "2026-04-19T10:30:00"
        ts = datetime.fromisoformat(ts_str)

        mock_col.find.return_value = []

        response = client.get(f"/room/67/cpap/{ts_str}")
        assert response.status_code == 400
        assert "Room not found" in response.get_json()["error"]


def test_get_flow_image_route_timestamp_not_found(client):
    with patch("database.patient_collection") as mock_col:
        ts_str = "2026-04-19T10:30:00"
        ts = datetime.fromisoformat(ts_str)

        mock_col.find.return_value = [
            {
                "_id": 907298,
                "name": "Asher Wallen",
                "room": "67",
                "upload_timestamp": datetime.now(timezone.utc),
                "cpap_measurements": [
                    {
                        "timestamp": datetime.now(timezone.utc),
                        "flow_image": ts_str
                    }
                ],
                "commanded_pressure": None
            }
        ]
        response = client.get(f"/room/67/cpap/{ts_str}")
        assert response.status_code == 400
        assert "Timestamp not found" in response.get_json()["error"]


def test_get_commanded_pressure_for_room_success():
    """Test get_commanded_pressure_for_room returns pressure and 200.

    Verifies that when a commanded pressure exists for the current
    patient in a room, the function returns the pressure value with
    a 200 status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": 12
            }
        ]
        result, status = get_commanded_pressure_for_room("101")
        assert status == 200
        assert result == 12


def test_get_commanded_pressure_for_room_none_set():
    """Test get_commanded_pressure_for_room returns 404 when not set.

    Verifies that when no commanded pressure has been set for the
    current patient, the function returns a 404 status code with
    an error message.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        result, status = get_commanded_pressure_for_room("101")
        assert status == 404
        assert "error" in result


def test_get_commanded_pressure_for_room_not_found():
    """Test get_commanded_pressure_for_room returns 400 if room missing.

    Verifies that when no patients exist for the given room number,
    the function returns a 400 status code with an error message.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = []
        result, status = get_commanded_pressure_for_room("999")
        assert status == 400
        assert "error" in result


def test_get_commanded_pressure_for_room_most_recent():
    """Test get_commanded_pressure_for_room uses most recent patient.

    Verifies that when multiple patients have been in the same room,
    the commanded pressure from the most recent patient is returned.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T09:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": 8
            },
            {
                "_id": 1002,
                "name": "John Doe",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T11:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": 14
            }
        ]
        result, status = get_commanded_pressure_for_room("101")
        assert status == 200
        assert result == 14


def test_get_commanded_pressure_for_room_handles_exception():
    """Test get_commanded_pressure_for_room handles database errors.

    Verifies that when the database raises an exception, the function
    returns a 400 status code with an error message rather than
    crashing.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.side_effect = Exception("DB error")
        result, status = get_commanded_pressure_for_room("101")
        assert status == 400
        assert "error" in result


def test_get_commanded_pressure_route_success(client):
    """Test GET /room/<room_number>/commanded_pressure returns 200.

    Verifies that the route returns a 200 status code and the
    commanded pressure value when one exists for the room.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": 12
            }
        ]
        response = client.get("/room/101/commanded_pressure")
        assert response.status_code == 200
        assert response.get_json() == 12


def test_get_commanded_pressure_route_not_set(client):
    """Test GET /room/<room_number>/commanded_pressure returns 404.

    Verifies that the route returns a 404 status code when no
    commanded pressure has been set for the current patient.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        response = client.get("/room/101/commanded_pressure")
        assert response.status_code == 404


def test_get_commanded_pressure_route_room_not_found(client):
    """Test GET /room/<room_number>/commanded_pressure returns 400.

    Verifies that the route returns a 400 status code when the
    requested room does not exist in the database.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = []
        response = client.get("/room/999/commanded_pressure")
        assert response.status_code == 400


def test_set_commanded_pressure_for_room_success():
    """Test set_commanded_pressure_for_room updates pressure successfully.

    Verifies that when valid pressure and room are provided, the
    function updates the database and returns a 200 status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        mock_col.update_one.return_value = None
        result, status = set_commanded_pressure_for_room(
            "101", {"commanded_pressure": 12}
        )
        assert status == 200
        assert "message" in result


def test_set_commanded_pressure_for_room_missing_field():
    """Test set_commanded_pressure_for_room returns 400 if field missing.

    Verifies that when the input dictionary does not contain the
    commanded_pressure key, the function returns a 400 status code.
    """
    result, status = set_commanded_pressure_for_room("101", {})
    assert status == 400
    assert "error" in result


def test_set_commanded_pressure_for_room_none_data():
    """Test set_commanded_pressure_for_room returns 400 if data is None.

    Verifies that when no JSON data is provided, the function
    returns a 400 status code with an error message.
    """
    result, status = set_commanded_pressure_for_room("101", None)
    assert status == 400
    assert "error" in result


def test_set_commanded_pressure_for_room_not_integer():
    """Test set_commanded_pressure_for_room returns 400 if not integer.

    Verifies that when the commanded_pressure value is not an
    integer, the function returns a 400 status code.
    """
    result, status = set_commanded_pressure_for_room(
        "101", {"commanded_pressure": 12.5}
    )
    assert status == 400
    assert "error" in result


def test_set_commanded_pressure_for_room_too_low():
    """Test set_commanded_pressure_for_room returns 400 if below range.

    Verifies that when the commanded_pressure value is below 4,
    the function returns a 400 status code.
    """
    result, status = set_commanded_pressure_for_room(
        "101", {"commanded_pressure": 3}
    )
    assert status == 400
    assert "error" in result


def test_set_commanded_pressure_for_room_too_high():
    """Test set_commanded_pressure_for_room returns 400 if above range.

    Verifies that when the commanded_pressure value is above 25,
    the function returns a 400 status code.
    """
    result, status = set_commanded_pressure_for_room(
        "101", {"commanded_pressure": 26}
    )
    assert status == 400
    assert "error" in result


def test_set_commanded_pressure_for_room_boundary_low():
    """Test set_commanded_pressure_for_room accepts pressure of 4.

    Verifies that the minimum valid pressure value of 4 is accepted
    and returns a 200 status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        mock_col.update_one.return_value = None
        result, status = set_commanded_pressure_for_room(
            "101", {"commanded_pressure": 4}
        )
        assert status == 200


def test_set_commanded_pressure_for_room_boundary_high():
    """Test set_commanded_pressure_for_room accepts pressure of 25.

    Verifies that the maximum valid pressure value of 25 is accepted
    and returns a 200 status code.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        mock_col.update_one.return_value = None
        result, status = set_commanded_pressure_for_room(
            "101", {"commanded_pressure": 25}
        )
        assert status == 200


def test_set_commanded_pressure_for_room_not_found():
    """Test set_commanded_pressure_for_room returns 400 if room missing.

    Verifies that when no patients exist for the given room number,
    the function returns a 400 status code with an error message.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = []
        result, status = set_commanded_pressure_for_room(
            "999", {"commanded_pressure": 12}
        )
        assert status == 400
        assert "error" in result


def test_post_commanded_pressure_route_success(client):
    """Test POST /room/<room_number>/commanded_pressure returns 200.

    Verifies that the route returns a 200 status code when a valid
    pressure is posted for an existing room.
    """
    with patch("database.patient_collection") as mock_col:
        mock_col.find.return_value = [
            {
                "_id": 1001,
                "name": "Jane Smith",
                "room": "101",
                "upload_timestamp": datetime.fromisoformat(
                    "2026-04-19T10:00:00+00:00"),
                "cpap_measurements": [],
                "commanded_pressure": None
            }
        ]
        mock_col.update_one.return_value = None
        response = client.post(
            "/room/101/commanded_pressure",
            json={"commanded_pressure": 12}
        )
        assert response.status_code == 200


def test_post_commanded_pressure_route_invalid(client):
    """Test POST /room/<room_number>/commanded_pressure returns 400.

    Verifies that the route returns a 400 status code when the
    pressure value is outside the valid range.
    """
    response = client.post(
        "/room/101/commanded_pressure",
        json={"commanded_pressure": 30}
    )
    assert response.status_code == 400


@pytest.mark.parametrize("mrn", ["1001", 1.5, [], None])
def test_validate_patient_data_invalid_mrn(mrn):
    result, status = validate_patient_data({"mrn": mrn, "room": "101"})
    assert status == 400
    assert "MRN must be an integer" in result["error"]


def test_validate_patient_data_existing_mrn_delegates_to_update():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = {"_id": 1001}
        mock_col.update_one.return_value = None
        result, status = validate_patient_data({"mrn": 1001, "room": "101"})
        assert status == 200
        assert "updated successfully" in result["message"]


@pytest.mark.parametrize("room", [None, 123, "", "   "])
def test_validate_patient_data_invalid_room(room):
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        result, status = validate_patient_data({"mrn": 1001, "room": room})
        assert status == 400
        assert "Room number must be a non-empty string" in result["error"]


def test_validate_patient_data_new_patient_minimal():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        result, status = validate_patient_data({"mrn": 1001, "room": "101"})
        assert status == 200
        fake_patient_json = mock_col.insert_one.call_args[0][0]
        assert fake_patient_json["_id"] == 1001
        assert fake_patient_json["room"] == "101"
        assert "name" not in fake_patient_json
        assert isinstance(fake_patient_json["upload_timestamp"], datetime)
        assert "cpap_measurements" not in fake_patient_json
        assert "commanded_pressure" not in fake_patient_json


def test_validate_patient_data_new_patient_with_name():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        result, status = validate_patient_data({"mrn": 1001,
                                                "room": "101",
                                                "name": "Jane Smith"})
        assert status == 200
        fake_patient_json = mock_col.insert_one.call_args[0][0]
        assert fake_patient_json["_id"] == 1001
        assert fake_patient_json["room"] == "101"
        assert fake_patient_json["name"] == "Jane Smith"


def test_validate_patient_data_new_patient_with_timestamp():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        ts_str = "2026-04-19T10:30:00"
        validate_patient_data({"mrn": 1001,
                               "room": "101",
                               "timestamp": ts_str})
        doc = mock_col.insert_one.call_args[0][0]
        assert isinstance(doc["upload_timestamp"], datetime)


def test_validate_patient_data_new_patient_with_commanded_pressure():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        validate_patient_data(
            {"mrn": 1001, "room": "101", "commanded_pressure": 12})
        doc = mock_col.insert_one.call_args[0][0]
        assert doc["commanded_pressure"] == 12


def test_validate_patient_data_new_patient_with_cpap():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        validate_patient_data({
            "mrn": 1001, "room": "101",
            "pressure": 10, "breathing_rate": 14.5,
            "apnea_count": 2, "flow_image": "abc123"
        })
        doc = mock_col.insert_one.call_args[0][0]
        assert "cpap_measurements" in doc
        cpap = doc["cpap_measurements"][0]
        assert cpap["pressure"] == 10
        assert cpap["breathing_rate"] == 14.5
        assert cpap["apnea_count"] == 2
        assert cpap["flow_image"] == "abc123"


def test_validate_patient_data_cpap_includes_timestamp():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        ts_str = "2026-04-19T10:30:00"
        validate_patient_data({
            "mrn": 1001, "room": "101",
            "timestamp": ts_str, "pressure": 10
        })
        doc = mock_col.insert_one.call_args[0][0]
        cpap = doc["cpap_measurements"][0]
        assert cpap["timestamp"] == datetime.strptime(
            ts_str, "%Y-%m-%dT%H:%M:%S")


def test_validate_patient_data_cpap_without_timestamp():
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        validate_patient_data({"mrn": 1001, "room": "101", "pressure": 10})
        doc = mock_col.insert_one.call_args[0][0]
        cpap = doc["cpap_measurements"][0]
        assert isinstance(cpap["timestamp"], datetime)


@pytest.mark.parametrize("field,value,expected_key", [
    ("name", "Jane Smith", "name"),
    ("timestamp", "2026-04-19T10:30:00", "upload_timestamp"),
    ("commanded_pressure", 12, "commanded_pressure"),
])
def test_update_patient_scalar_fields(field, value, expected_key):
    with patch("database.patient_collection") as mock_col:
        update_patient({"mrn": 1001, field: value})
        set_call = mock_col.update_one.call_args_list[0]
        assert expected_key in set_call[0][1]["$set"]


def test_update_patient_no_scalar_fields_skips_set():
    with patch("database.patient_collection") as mock_col:
        update_patient({"mrn": 1001, "pressure": 10})
        for call in mock_col.update_one.call_args_list:
            assert "$set" not in call[0][1]


def test_update_patient_with_cpap():
    with patch("database.patient_collection") as mock_col:
        ts_str = "2026-04-19T10:30:00"
        update_patient({
            "mrn": 1001, "timestamp": ts_str,
            "pressure": 10, "breathing_rate": 14.5,
            "apnea_count": 2, "flow_image": "abc123"
        })
        push_call = next(
            c for c in mock_col.update_one.call_args_list
            if "$push" in c[0][1]
        )
        cpap = push_call[0][1]["$push"]["cpap_measurements"]
        assert cpap["pressure"] == 10
        assert cpap["breathing_rate"] == 14.5
        assert cpap["apnea_count"] == 2
        assert cpap["flow_image"] == "abc123"
        assert cpap["timestamp"] == datetime.strptime(
            ts_str, "%Y-%m-%dT%H:%M:%S")


def test_update_patient_cpap_without_timestamp():
    with patch("database.patient_collection") as mock_col:
        update_patient({"mrn": 1001, "pressure": 10})
        push_call = next(
            c for c in mock_col.update_one.call_args_list
            if "$push" in c[0][1]
        )
        cpap = push_call[0][1]["$push"]["cpap_measurements"]
        assert isinstance(cpap["timestamp"], datetime)


def test_update_patient_no_cpap_skips_push():
    with patch("database.patient_collection") as mock_col:
        update_patient({"mrn": 1001, "name": "Jane Smith"})
        for call in mock_col.update_one.call_args_list:
            assert "$push" not in call[0][1]


def test_update_patient_returns_200():
    with patch("database.patient_collection") as mock_col:
        result, status = update_patient({"mrn": 1001})
        assert status == 200
        assert "message" in result


def test_post_patient_upload_new_patient_success(client):
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        response = client.post(
            "/patient/upload",
            json={"mrn": 1001, "room": "101"}
        )
        assert response.status_code == 200


def test_post_patient_upload_existing_patient_success(client):
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = {"_id": 1001}
        mock_col.update_one.return_value = None
        response = client.post(
            "/patient/upload",
            json={"mrn": 1001, "room": "101"}
        )
        assert response.status_code == 200


def test_post_patient_upload_invalid_mrn(client):
    response = client.post(
        "/patient/upload",
        json={"mrn": "not_an_int", "room": "101"}
    )
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_post_patient_upload_invalid_room(client):
    with patch("database.patient_collection") as mock_col:
        mock_col.find_one.return_value = None
        response = client.post(
            "/patient/upload",
            json={"mrn": 1001, "room": ""}
        )
        assert response.status_code == 400
        assert "error" in response.get_json()
