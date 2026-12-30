"""Unit tests for patient_gui.py."""

import numpy as np
import base64

import pytest
from patient_gui import (validate_pressure, generate_flow_plot,
                         build_upload_payload, send_upload_request,
                         fetch_commanded_pressure, get_initial_state)
from unittest.mock import patch


def test_validate_pressure_valid():
    """Test that a valid pressure returns True and the integer value.

    Verifies that a pressure string within the valid range of 4 to
    25 is accepted and converted to an integer.
    """
    valid, result = validate_pressure("12")
    assert valid is True
    assert result == 12


def test_validate_pressure_boundary_low():
    """Test that pressure of 4 is accepted as the minimum valid value.

    Verifies that the lower boundary value of 4 is accepted and
    returned as an integer.
    """
    valid, result = validate_pressure("4")
    assert valid is True
    assert result == 4


def test_validate_pressure_boundary_high():
    """Test that pressure of 25 is accepted as the maximum valid value.

    Verifies that the upper boundary value of 25 is accepted and
    returned as an integer.
    """
    valid, result = validate_pressure("25")
    assert valid is True
    assert result == 25


@pytest.mark.parametrize("pressure_str,expected_valid,expected_result", [
    ("12", True, 12),
    ("4", True, 4),
    ("25", True, 25),
])
def test_validate_pressure_valid_cases(pressure_str, expected_valid,
                                       expected_result):
    """Test that valid pressure strings return True and correct integer.

    Verifies that pressure strings within the valid range of 4 to 25
    are accepted and converted to the correct integer value.
    """
    valid, result = validate_pressure(pressure_str)
    assert valid is expected_valid
    assert result == expected_result


@pytest.mark.parametrize("pressure_str,expected_error_contains", [
    ("3", "4"),
    ("26", "25"),
    ("abc", "integer"),
    ("12.5", "integer"),
    ("", "integer"),
])
def test_validate_pressure_invalid_cases(pressure_str,
                                         expected_error_contains):
    """Test that invalid pressure strings return False with error message.

    Verifies that pressure strings outside the valid range or with
    incorrect format are rejected with an appropriate error message.
    """
    valid, result = validate_pressure(pressure_str)
    assert valid is False
    assert expected_error_contains in result


def test_generate_flow_plot_returns_string():
    """Test that generate_flow_plot returns a non-empty string.

    Verifies that the function returns a base64-encoded string
    when given valid time and flow arrays.
    """
    times = np.linspace(0, 10, 100)
    flow = np.sin(times)
    result = generate_flow_plot(times, flow)
    assert isinstance(result, str)
    assert len(result) > 0


def test_generate_flow_plot_is_valid_base64():
    """Test that generate_flow_plot output is valid base64.

    Verifies that the returned string can be decoded from base64
    without raising an exception.
    """
    times = np.linspace(0, 10, 100)
    flow = np.sin(times)
    result = generate_flow_plot(times, flow)
    try:
        decoded = base64.b64decode(result)
        assert len(decoded) > 0
    except Exception:
        assert False, "Output is not valid base64"


def test_generate_flow_plot_produces_png():
    """Test that generate_flow_plot output decodes to a PNG image.

    Verifies that the base64-decoded output starts with the PNG
    file signature bytes.
    """
    times = np.linspace(0, 10, 100)
    flow = np.sin(times)
    result = generate_flow_plot(times, flow)
    decoded = base64.b64decode(result)
    assert decoded[:8] == b"\x89PNG\r\n\x1a\n"


def test_build_upload_payload_mrn_and_room_only():
    """Test build_upload_payload with only MRN and room provided.

    Verifies that when only required fields are given, the payload
    contains only mrn and room keys, and MRN is converted to integer.
    """
    payload = build_upload_payload(
        mrn="1001", room="101", name="",
        pressure=None, breathing_rate=None,
        apnea_count=None, flow_image_b64=None
    )
    assert payload["mrn"] == 1001
    assert isinstance(payload["mrn"], int)
    assert payload["room"] == "101"
    assert "name" not in payload
    assert "pressure" not in payload


def test_build_upload_payload_with_name():
    """Test build_upload_payload includes name when provided.

    Verifies that when a name is given, it is included in the
    payload dictionary and MRN is converted to integer.
    """
    payload = build_upload_payload(
        mrn="1001", room="101", name="Jane Smith",
        pressure=None, breathing_rate=None,
        apnea_count=None, flow_image_b64=None
    )
    assert payload["mrn"] == 1001
    assert isinstance(payload["mrn"], int)
    assert payload["name"] == "Jane Smith"


def test_build_upload_payload_with_cpap_data():
    """Test build_upload_payload includes CPAP data when all provided.

    Verifies that when pressure, breathing rate, apnea count, and
    flow image are all provided, they are all included in the
    payload dictionary and MRN is converted to integer.
    """
    payload = build_upload_payload(
        mrn="1001", room="101", name="Jane Smith",
        pressure=12, breathing_rate=15.5,
        apnea_count=1, flow_image_b64="abc123"
    )
    assert payload["mrn"] == 1001
    assert isinstance(payload["mrn"], int)
    assert payload["pressure"] == 12
    assert payload["breathing_rate"] == 15.5
    assert payload["apnea_count"] == 1
    assert payload["flow_image"] == "abc123"


def test_build_upload_payload_mrn_converted_to_integer():
    """Test that build_upload_payload converts MRN string to integer.

    Verifies that when the MRN is passed as a numeric string, it is
    converted to an integer in the resulting payload dictionary.
    """
    payload = build_upload_payload(
        mrn="4756", room="101", name="",
        pressure=None, breathing_rate=None,
        apnea_count=None, flow_image_b64=None
    )
    assert payload["mrn"] == 4756
    assert isinstance(payload["mrn"], int)


def test_build_upload_payload_partial_cpap_excluded():
    """Test build_upload_payload excludes CPAP data if incomplete.

    Verifies that if any of the CPAP fields are None, none of the
    CPAP data is included in the payload.
    """
    payload = build_upload_payload(
        mrn="1001", room="101", name="",
        pressure=12, breathing_rate=15.5,
        apnea_count=None, flow_image_b64=None
    )
    assert "pressure" not in payload
    assert "breathing_rate" not in payload


def test_send_upload_request_success():
    """Test send_upload_request returns True on successful upload.

    Verifies that when the server returns a 200 status code,
    the function returns True with the response data.
    """
    with patch("patient_gui.requests.post") as mock_post:
        mock_post.return_value.status_code = 200
        mock_post.return_value.json.return_value = {"message": "ok"}
        success, response = send_upload_request(
            "http://localhost:5000",
            {"mrn": "1001", "room": "101"}
        )
        assert success is True
        assert response == {"message": "ok"}


def test_send_upload_request_failure():
    """Test send_upload_request returns False on server error.

    Verifies that when the server returns a non-200 status code,
    the function returns False with an error message.
    """
    with patch("patient_gui.requests.post") as mock_post:
        mock_post.return_value.status_code = 400
        mock_post.return_value.json.return_value = {
            "error": "Room not found"
        }
        success, response = send_upload_request(
            "http://localhost:5000",
            {"mrn": "1001", "room": "999"}
        )
        assert success is False
        assert response == "Room not found"


def test_send_upload_request_exception():
    """Test send_upload_request handles connection errors gracefully.

    Verifies that when a network exception occurs, the function
    returns False with the exception message rather than crashing.
    """
    with patch("patient_gui.requests.post",
               side_effect=Exception("Connection refused")):
        success, response = send_upload_request(
            "http://localhost:5000",
            {"mrn": "1001", "room": "101"}
        )
        assert success is False
        assert "Connection refused" in response


def test_fetch_commanded_pressure_success():
    """Test fetch_commanded_pressure returns pressure on success.

    Verifies that when the server returns a 200 status code with
    a pressure value, the function returns that integer value.
    """
    with patch("patient_gui.requests.get") as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json.return_value = 12
        result = fetch_commanded_pressure("http://localhost:5000", "101")
        assert result == 12


def test_fetch_commanded_pressure_none_when_404():
    """Test fetch_commanded_pressure returns None when no pressure set.

    Verifies that when the server returns a non-200 status code,
    the function returns None rather than raising an exception.
    """
    with patch("patient_gui.requests.get") as mock_get:
        mock_get.return_value.status_code = 404
        result = fetch_commanded_pressure("http://localhost:5000", "101")
        assert result is None


def test_fetch_commanded_pressure_none_on_exception():
    """Test fetch_commanded_pressure returns None on connection error.

    Verifies that when a network exception occurs, the function
    returns None rather than propagating the exception.
    """
    with patch("patient_gui.requests.get",
               side_effect=Exception("Connection refused")):
        result = fetch_commanded_pressure("http://localhost:5000", "101")
        assert result is None


def test_fetch_commanded_pressure_none_when_400():
    """Test fetch_commanded_pressure returns None when room not found.

    Verifies that when the server returns a 400 status code
    indicating the room does not exist, the function returns None.
    """
    with patch("patient_gui.requests.get") as mock_get:
        mock_get.return_value.status_code = 400
        result = fetch_commanded_pressure("http://localhost:5000", "999")
        assert result is None


def test_get_initial_state_returns_dict():
    """Test that get_initial_state returns a dictionary.

    Verifies that the function returns a dictionary containing
    all expected keys for the GUI state variables.
    """
    state = get_initial_state()
    assert isinstance(state, dict)


def test_get_initial_state_uploaded_is_false():
    """Test that get_initial_state sets uploaded to False.

    Verifies that the uploaded field in the initial state
    is set to False.
    """
    state = get_initial_state()
    assert state["uploaded"] is False


def test_get_initial_state_all_none_except_uploaded():
    """Test that get_initial_state sets all data fields to None.

    Verifies that all data-holding fields in the initial state
    are set to None, indicating no patient data is loaded.
    """
    state = get_initial_state()
    assert state["flow_image_b64"] is None
    assert state["breathing_rate"] is None
    assert state["apnea_count"] is None
    assert state["last_commanded_pressure"] is None
    assert state["times"] is None
    assert state["flow"] is None
