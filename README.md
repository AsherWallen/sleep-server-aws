# Sleep Lab Monitoring System

**Authors:** Perisa Ashar and Asher Wallen
**Course:** BME 547 Medical Software Design, Spring 2026

Licensed under the [MIT License](LICENSE).

## Description

A client/server Sleep Lab Monitoring System that allows patient-side CPAP
machines to upload breathing data to a central server, and a monitoring
station to view patient data and command CPAP pressure changes in real time.

The system has three parts:

- **Server** (`server.py`, `database.py`): a Flask REST API that stores
  patient data in MongoDB Atlas. Deployed on an AWS EC2 instance.
- **Patient-side GUI** (`patient_gui.py`, `breath_analysis.py`): runs on
  the user's machine, analyzes CPAP files and uploads results. Created in BME547 during S26, no functional modifications since then. 
- **Monitoring-station GUI** (`monitoring_gui.py`): runs on the user's
  machine, displays patient data and sends CPAP pressure commands. Created in BME547 during S26, no functional modifications since then. 

## Server URL

The server is deployed on AWS EC2 (region `us-east-2`) at:
`http://<EC2-public-IPv4>:5000/`. For example:
`http://<EC2-public-IPv4>:5000/rooms`.

The instance is stopped when not in use. Its public IPv4 address changes
each time it is started, so check the current address on the instance's
page in the EC2 console before connecting (see
[Restarting for a demo](#restarting-for-a-demo)).

## Video Demo

[Link to video demo — to be added]

## How to Run

### Prerequisites

Install dependencies:

```bash
pip install -r requirements.txt
```

### Database credentials

The server reads its MongoDB connection string from the `MONGO_URI`
environment variable. `database.py` loads it from a `.env` file in the
project folder using `python-dotenv`, and raises a `RuntimeError` at
connection time if it is not set.

Create a `.env` file next to `database.py` containing one line:

```
MONGO_URI=mongodb+srv://<db-user>:<db-password>@cluster0.hq8onht.mongodb.net/?appName=Cluster0
```

- Do not put quotes or spaces around the value.
- If the password contains special characters such as `@`, `:`, `/` or
  `%`, percent-encode them (for example, `@` becomes `%40`).
- `.env` is listed in `.gitignore` and must never be committed.

Only the server needs `.env`. The GUIs talk to the server over HTTP and
never connect to the database directly.

### Pointing the GUIs at the server

Both GUIs have the server address hardcoded near the top of the file.
Update both whenever the server's address changes:

- `patient_gui.py`: `SERVER_URL = "http://<EC2-public-IPv4>:5000"`
- `monitoring_gui.py`: `SERVER = "http://<EC2-public-IPv4>:5000"`

To test against a server running on your own machine, use
`http://127.0.0.1:5000` instead.

### Running the server locally

With `.env` in place:

```bash
python server.py
```

The server listens on port 5000 on all interfaces. Check it with
`http://127.0.0.1:5000/rooms`.

### Running the tests

```bash
pytest -v
```

The tests mock the database, so they do not need `.env` or network
access.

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

## Deployment (AWS EC2)

The server runs on a single Ubuntu EC2 instance as a `systemd` service,
so it starts automatically on boot and restarts if it crashes. The
database stays on MongoDB Atlas.

### 1. Launch the instance

In the EC2 console (region `us-east-2`):

- **AMI:** Ubuntu Server (64-bit; x86 or Arm, matching the instance type)
- **Instance type:** a Free Tier eligible type
- **Key pair:** create one and download `<key-pair>.pem`. In WSL, keep it
  in your Linux home folder (for example `~/.ssh/`) and run
  `chmod 400 ~/.ssh/<key-pair>.pem`. SSH rejects keys stored under
  `/mnt/c` because their permissions cannot be restricted.
- **Network:** default VPC, auto-assign public IP enabled
- **Security group inbound rules:**

| Type       | Port | Source                    | Purpose            |
| ---------- | ---- | ------------------------- | ------------------ |
| SSH        | 22   | `<your-home-IPv4>/32`     | Admin access       |
| Custom TCP | 5000 | `0.0.0.0/0` (anywhere)    | GUI access to API  |

Use your IPv4 address for the SSH rule (`curl -4 ifconfig.me` shows it).
The console's "My IP" option may pick an IPv6 address, which will not
match because the instance only has an IPv4 address.

### 2. Allow the instance in MongoDB Atlas

In Atlas, under **Network Access**, make sure the instance's public IPv4
address is allowed (or that access from anywhere, `0.0.0.0/0`, is
allowed). If the server log shows `ServerSelectionTimeoutError`, check
this first.

### 3. Copy the server files

```bash
ssh -i ~/.ssh/<key-pair>.pem ubuntu@<EC2-public-IPv4> "mkdir -p ~/app"
scp -i ~/.ssh/<key-pair>.pem server.py database.py .env \
    ubuntu@<EC2-public-IPv4>:~/app/
```

### 4. Install dependencies on the instance

```bash
ssh -i ~/.ssh/<key-pair>.pem ubuntu@<EC2-public-IPv4>
sudo apt update && sudo apt install -y python3-venv
python3 -m venv ~/app/venv
~/app/venv/bin/pip install flask pymongo python-dotenv
```

The server only needs these three packages; the analysis and GUI
libraries in `requirements.txt` are not required on the instance.

### 5. Test it manually

```bash
~/app/venv/bin/python ~/app/server.py
```

Open `http://<EC2-public-IPv4>:5000/rooms` in a browser, then stop the
server with Ctrl+C.

### 6. Run it as a service

Create `/etc/systemd/system/sleeplab.service` (note the leading `/`):

```bash
sudo nano /etc/systemd/system/sleeplab.service
```

```ini
[Unit]
Description=Sleep lab server
After=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/app
EnvironmentFile=/home/ubuntu/app/.env
ExecStart=/home/ubuntu/app/venv/bin/python server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Then enable and start it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sleeplab
```

Do not add an `Environment=MONGO_URI=...` line as well. A variable set
by systemd takes priority over `.env`, because `load_dotenv()` does not
overwrite variables that are already set.

### Managing the service

| Task                      | Command                                       |
| ------------------------- | --------------------------------------------- |
| Check status              | `systemctl status sleeplab`                   |
| View recent logs          | `sudo journalctl -u sleeplab -n 30 --no-pager` |
| Restart after code change | `sudo systemctl restart sleeplab`             |
| Reload after editing unit | `sudo systemctl daemon-reload`                |
| Test from the instance    | `curl localhost:5000/rooms`                   |

A status line like `restart counter is at N` means the server keeps
crashing at startup; the logs show why.

To deploy a code change, copy the updated file with `scp` as in step 3,
then restart the service.

### Restarting for a demo

The instance is **stopped**, not terminated, between uses. Stopping keeps
the disk, including the code, `.env`, virtual environment and service
file. The service starts automatically when the instance starts.

After starting the instance from the EC2 console:

1. Note the new public IPv4 address on the instance's page.
2. Update `SERVER_URL` in `patient_gui.py`, `SERVER` in
   `monitoring_gui.py`, and the [Server URL](#server-url) section above.
3. In Atlas **Network Access**, add the new address (not needed if access
   from anywhere is allowed).
4. If your home IP has changed and you need to SSH in, update the SSH rule
   in the security group.
5. Check `http://<EC2-public-IPv4>:5000/rooms` in a browser. The server
   only starts listening after it connects to Atlas, so allow up to a
   minute after the instance boots.

Stop the instance from the EC2 console when the demo is over.

### Security note

The API has no authentication. Anyone who knows the address can read and
change data while the instance is running, so only use the sample data in
`sample_data/`.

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