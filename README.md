# Sleep Lab Monitoring System

**Authors:** Perisa Ashar and Asher Wallen
**Course:** BME 547 Medical Software Design, Spring 2026

Licensed under the [MIT License](LICENSE).

## Description

A client/server Sleep Lab Monitoring System that allows patient-side CPAP
machines to upload breathing data to a central server, and a monitoring
station to view patient data and command CPAP pressure changes in real time.

## Server URL

The server is deployed at: http://vcm-52544.vm.duke.edu:5000/. For example: http://vcm-52544.vm.duke.edu:5000/rooms. 

## Video Demo

[Link to video demo — to be added]

## How to Run

### Prerequisites

Install dependencies:

```bash
pip install -r requirements.txt
```

### Patient-side GUI

```bash
python patient_gui.py
```

1. Enter patient name, MRN, room number, and CPAP pressure
2. Click **Select CPAP File** to load and analyze a CPAP data file
3. Breathing rate, apnea count, and flow plot will be displayed
4. Click **Upload to Server** to send data (MRN and room required)
5. After the first upload, MRN and room fields are locked and cannot
   be changed — their values remain visible in the GUI
6. You can update the patient name, change the CPAP pressure, or
   select a new CPAP file and upload again without changing the MRN
   or room
7. The GUI polls the server every 30 seconds for commanded pressure
   updates from the monitoring station — the pressure field will
   update automatically if a new command is received
8. Click **Reset** to clear all fields and reactivate the MRN and
   room inputs for a new patient
9. Click **Quit** to exit the application

### Monitoring-station GUI

```bash
python monitoring_gui.py
```

1. Select a room from the dropdown to view the latest patient data
2. MRN, name, latest CPAP pressure, breathing rate, apnea count, and
   flow image are displayed
3. Select a historical timestamp to view a past flow image side by side
4. Use **Save Image** to save either flow image to your local machine
5. Enter a new CPAP pressure and click **Send** to command the patient GUI

## Database Structure

The system uses MongoDB Atlas with a single collection called `patients`
inside the `final_project` database.

Each patient document has the following structure:

```json
{
    "_id": 1001,
    "name": "Jane Smith",
    "room": "101",
    "upload_timestamp": "<datetime object>",
    "cpap_measurements": [
        {
            "pressure": 10,
            "breathing_rate": 14.5,
            "apnea_count": 1,
            "flow_image": "<base64 string>",
            "timestamp": "<datetime object>"
        }
    ],
    "commanded_pressure": null
}
```

- `_id` is the patient MRN (integer)
- `cpap_measurements` is a list — multiple measurements can exist per patient
- `commanded_pressure` is `null` until set by the monitoring station
- The most recent patient in a room is determined by `upload_timestamp`

## API Reference

### `POST /patient/upload`
Upload patient data from the patient-side GUI.

**Request body:**
```json
{
    "mrn": 1001,
    "room": "101",
    "name": "Jane Smith",
    "pressure": 10,
    "breathing_rate": 14.5,
    "apnea_count": 1,
    "flow_image": "<base64 string>"
}
```
`mrn` and `room` are required. All other fields are optional.

---

### `GET /rooms`
Returns a list of all room numbers that have been uploaded to.

**Response:** `["101", "102", "103"]`

---

### `GET /room/<room_number>`
Returns the most recent patient info for the given room.

**Response:**
```json
{
    "mrn": 1001,
    "name": "Jane Smith",
    "room": "101",
    "upload_timestamp": "2026-04-19T10:30:00",
    "latest_cpap": {
        "pressure": 10,
        "breathing_rate": 14.5,
        "apnea_count": 1,
        "flow_image": "<base64 string>",
        "timestamp": "2026-04-19T10:30:00"
    }
}
```

---

### `GET /room/<room_number>/timestamps`
Returns a list of all CPAP data timestamps for the current patient in the room.

**Response:** `["2026-04-19T10:30:00", "2026-04-19T11:00:00"]`

---

### `GET /room/<room_number>/cpap/<timestamp>`
Returns the base64-encoded flow image for the given timestamp.

**Response:** `"<base64 string>"`

---

### `GET /room/<room_number>/commanded_pressure`
Returns the most recently commanded CPAP pressure for the room.

**Response:** `12`

Returns 404 if no commanded pressure has been set.

---

### `POST /room/<room_number>/commanded_pressure`
Sets a new commanded CPAP pressure for the room.

**Request body:**
```json
{
    "commanded_pressure": 12
}
```
Value must be an integer between 4 and 25 inclusive.