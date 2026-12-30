import requests
from datetime import datetime, timezone
import database

server = 'http://vcm-52544.vm.duke.edu:5000/'

database.make_connection()


patient_json = {
    "mrn": 907298,
    "name": "Asher Wallen",
    "room": "67",
    "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
    "pressure": 10,
    "breathing_rate": 14.5,
    "apnea_count": 1,
    "flow_image": "hello",
    "commanded_pressure": 0
}
# r = requests.post(server+"/patient/upload",
#                   json=patient_json)
# print(r.status_code)
# print(r.text)


pressure_json = {
    "commanded_pressure": 20
}
# r = requests.post(server+"/room/67/commanded_pressure", json=pressure_json)
# print(r.status_code)
# print(r.text)
