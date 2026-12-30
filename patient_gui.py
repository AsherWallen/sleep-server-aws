"""
patient_gui.py

Patient-side GUI client for the Sleep Lab Monitoring System.

This module implements the tkinter-based graphical user interface
for the patient-side CPAP machine client. It allows users to enter
patient information, analyze CPAP data files, upload data to the
server, and receive updated CPAP pressure commands from the
monitoring station.
"""

import io
import base64
import requests
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image, ImageTk
import matplotlib
matplotlib.use("Agg")  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from breath_analysis import analyze_cpap_file

# SERVER_URL = "http://vcm-52544.vm.duke.edu:5000"
SERVER_URL = "http://3.148.208.94:5000"


def validate_pressure(pressure_str):
    """Validate that a CPAP pressure string is an integer between 4 and 25.

    Attempts to convert the given string to an integer and checks
    that it falls within the valid CPAP operating range of 4 to 25
    cmH2O inclusive.

    Args:
        pressure_str (str): The pressure value as a string from the
            GUI entry field.

    Returns:
        tuple: A tuple containing a boolean indicating validity and
            either the integer pressure value on success or an error
            message string on failure.
    """
    try:
        pressure = int(pressure_str)
    except ValueError:
        return False, "CPAP pressure must be an integer"
    if pressure < 4 or pressure > 25:
        return False, "CPAP pressure must be between 4 and 25"
    return True, pressure


def generate_flow_plot(times, flow):
    """Generate a base64-encoded PNG image of the flow rate vs. time plot.

    Creates a matplotlib figure of the signed flow rate signal over
    time, saves it to an in-memory buffer as a PNG, and encodes it
    as a base64 string suitable for upload to the server or display
    in the GUI.

    Args:
        times (np.ndarray): Time stamps in seconds.
        flow (np.ndarray): Signed flow values in m^3/s.

    Returns:
        str: A base64-encoded PNG image string of the flow plot.
    """
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.plot(times, flow)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Flow (m^3/s)")
    ax.set_title("Flow Rate vs. Time")
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)

    encoded = base64.b64encode(buf.read()).decode("utf-8")
    return encoded


def build_upload_payload(mrn, room, name, pressure,
                         breathing_rate, apnea_count, flow_image_b64):
    """Build the JSON payload dictionary for a patient upload request.

    Assembles all available patient data into a dictionary for
    sending to the server. Converts the MRN to an integer before
    including it in the payload.

    Args:
        mrn (str): Patient medical record number as a string.
        room (str): Patient room number.
        name (str): Patient name, or empty string if not provided.
        pressure (int or None): CPAP pressure value, or None if
            not provided.
        breathing_rate (float or None): Breathing rate in bpm, or
            None if no CPAP file has been analyzed.
        apnea_count (int or None): Number of apnea events, or None
            if no CPAP file has been analyzed.
        flow_image_b64 (str or None): Base64-encoded flow plot image,
            or None if no CPAP file has been analyzed.

    Returns:
        dict: A dictionary containing the upload payload with all
            available fields populated.
    """
    payload = {
        "mrn": int(mrn),
        "room": room,
    }
    if name:
        payload["name"] = name
    if (pressure is not None and breathing_rate is not None
            and apnea_count is not None and flow_image_b64 is not None):
        payload["pressure"] = pressure
        payload["breathing_rate"] = breathing_rate
        payload["apnea_count"] = apnea_count
        payload["flow_image"] = flow_image_b64
    return payload


def send_upload_request(server_url, payload):
    """Send a POST request to upload patient data to the server.

    Makes a POST request to the server's patient upload endpoint
    with the given payload dictionary encoded as JSON.

    Args:
        server_url (str): The base URL of the server.
        payload (dict): The patient data payload to upload.

    Returns:
        tuple: A tuple containing a boolean indicating success and
            either the response JSON on success or an error message
            string on failure.
    """
    try:
        response = requests.post(
            f"{server_url}/patient/upload",
            json=payload
        )
        if response.status_code == 200:
            return True, response.json()
        return False, response.json().get("error", "Upload failed")
    except Exception as e:
        return False, str(e)


def fetch_commanded_pressure(server_url, room):
    """Fetch the current commanded CPAP pressure for a room from the server.

    Makes a GET request to the server to retrieve the most recently
    commanded CPAP pressure for the given room number. Returns None
    if no commanded pressure has been set or if the request fails.

    Args:
        server_url (str): The base URL of the server.
        room (str): The room number to query.

    Returns:
        int or None: The commanded pressure integer if one exists,
            or None if no pressure has been commanded or the request
            fails.
    """
    try:
        response = requests.get(
            f"{server_url}/room/{room}/commanded_pressure"
        )
        if response.status_code == 200:
            return response.json()
        return None
    except Exception:
        return None


def get_initial_state():
    """Return a dictionary representing the initial GUI state.

    Creates and returns a dictionary containing all the default
    values used to initialize or reset the patient GUI state
    variables.

    Returns:
        dict: A dictionary with keys for each GUI state variable
            and their default initial values.
    """
    return {
        "uploaded": False,
        "flow_image_b64": None,
        "breathing_rate": None,
        "apnea_count": None,
        "last_commanded_pressure": None,
        "times": None,
        "flow": None,
    }


class PatientGUI:
    """Patient-side GUI for the Sleep Lab Monitoring System.

    Provides a tkinter interface for entering patient information,
    selecting and analyzing CPAP data files, uploading data to the
    server, and receiving commanded pressure updates from the
    monitoring station.
    """

    def __init__(self, root):
        """Initialize the PatientGUI with all widgets and layout.

        Sets up all tkinter widgets including entry fields for patient
        name, MRN, room number, and CPAP pressure. Initializes all
        instance variables used to track GUI state.

        Args:
            root (tk.Tk): The root tkinter window.

        Returns:
            None
        """
        self.root = root
        self.root.title("Sleep Lab - Patient Side")
        self.root.state("zoomed")

        state = get_initial_state()
        self.uploaded = state["uploaded"]
        self.flow_image_b64 = state["flow_image_b64"]
        self.breathing_rate = state["breathing_rate"]
        self.apnea_count = state["apnea_count"]
        self.last_commanded_pressure = state["last_commanded_pressure"]
        self.times = state["times"]
        self.flow = state["flow"]

        self._build_widgets()

    def _build_widgets(self):
        """Build and arrange all tkinter widgets in the GUI.

        Creates and places all labels, entry fields, and buttons
        using the tkinter grid layout manager.

        Returns:
            None
        """
        tk.Label(self.root, text="Patient Name:").grid(
            row=0, column=0, sticky="e", padx=5, pady=5
        )
        self.name_entry = tk.Entry(self.root, width=30)
        self.name_entry.grid(row=0, column=1, padx=5, pady=5)

        tk.Label(self.root, text="MRN:").grid(
            row=1, column=0, sticky="e", padx=5, pady=5
        )
        self.mrn_entry = tk.Entry(self.root, width=30)
        self.mrn_entry.grid(row=1, column=1, padx=5, pady=5)

        tk.Label(self.root, text="Room Number:").grid(
            row=2, column=0, sticky="e", padx=5, pady=5
        )
        self.room_entry = tk.Entry(self.root, width=30)
        self.room_entry.grid(row=2, column=1, padx=5, pady=5)

        tk.Label(self.root, text="CPAP Pressure (cmH2O):").grid(
            row=3, column=0, sticky="e", padx=5, pady=5
        )
        self.pressure_entry = tk.Entry(self.root, width=30)
        self.pressure_entry.grid(row=3, column=1, padx=5, pady=5)

        tk.Label(self.root, text="Breathing Rate:").grid(
            row=4, column=0, sticky="e", padx=5, pady=5
        )
        self.breathing_rate_label = tk.Label(self.root, text="--")
        self.breathing_rate_label.grid(row=4, column=1, sticky="w", padx=5)

        tk.Label(self.root, text="Apnea Events:").grid(
            row=5, column=0, sticky="e", padx=5, pady=5
        )
        self.apnea_label = tk.Label(self.root, text="--")
        self.apnea_label.grid(row=5, column=1, sticky="w", padx=5)

        self.select_file_btn = tk.Button(
            self.root, text="Select CPAP File",
            command=self.select_cpap_file
        )
        self.select_file_btn.grid(row=6, column=0, columnspan=2, pady=5)

        self.upload_btn = tk.Button(
            self.root, text="Upload to Server",
            command=self.upload_to_server
        )
        self.upload_btn.grid(row=7, column=0, columnspan=2, pady=5)

        self.reset_btn = tk.Button(
            self.root, text="Reset",
            command=self.reset_gui
        )
        self.reset_btn.grid(row=8, column=0, columnspan=2, pady=5)

        self.quit_btn = tk.Button(
            self.root, text="Quit",
            command=self.root.quit
        )
        self.quit_btn.grid(row=9, column=0, columnspan=2, pady=5)

        tk.Label(self.root, text="Flow Rate Plot:").grid(
            row=10, column=0, sticky="e", padx=5, pady=5
        )
        self.flow_plot_label = tk.Label(self.root)
        self.flow_plot_label.grid(row=10, column=1, padx=5, pady=5)

    def select_cpap_file(self):
        """Handle CPAP file selection and trigger analysis.

        Opens a file dialog for the user to select a CPAP data file,
        runs the CPAP analysis pipeline, and displays the resulting
        breathing rate, apnea count, and flow rate plot in the GUI.
        Displays apnea count in red if the value is two or greater.

        Returns:
            None
        """
        filepath = filedialog.askopenfilename(
            title="Select CPAP Data File",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not filepath:
            return

        results = analyze_cpap_file(filepath)
        if results is None:
            messagebox.showerror(
                "Analysis Failed",
                "Could not analyze the selected file. "
                "Please check the file format."
            )
            return

        self.breathing_rate = results["breath_rate_bpm"]
        self.apnea_count = results["apnea_count"]
        self.times = results["times"]
        self.flow = results["flow"]

        self.breathing_rate_label.config(
            text=f"{self.breathing_rate} bpm"
        )

        if self.apnea_count >= 2:
            self.apnea_label.config(
                text=str(self.apnea_count), fg="red"
            )
        else:
            self.apnea_label.config(
                text=str(self.apnea_count), fg="black"
            )

        self.flow_image_b64 = generate_flow_plot(self.times, self.flow)

        buf = base64.b64decode(self.flow_image_b64)
        image = Image.open(io.BytesIO(buf))
        photo = ImageTk.PhotoImage(image)
        self.flow_plot_label.config(image=photo)
        self.flow_plot_label.image = photo

    def upload_to_server(self):
        """Handle upload to server button click.

        Validates that MRN and room number have been entered and that
        the MRN is a valid integer and CPAP pressure is valid if
        provided. Builds and sends the upload payload to the server.
        Locks the MRN and room fields after the first successful upload.

        Returns:
            None
        """
        mrn = self.mrn_entry.get().strip()
        room = self.room_entry.get().strip()

        if not mrn or not room:
            messagebox.showerror(
                "Missing Information",
                "MRN and Room Number are required before uploading."
            )
            return

        try:
            int(mrn)
        except ValueError:
            messagebox.showerror(
                "Invalid MRN",
                "MRN must be a whole number."
            )
            return

        pressure_str = self.pressure_entry.get().strip()
        pressure = None
        if pressure_str:
            valid, result = validate_pressure(pressure_str)
            if not valid:
                messagebox.showerror("Invalid Pressure", result)
                return
            pressure = result

        name = self.name_entry.get().strip()

        payload = build_upload_payload(
            mrn=mrn,
            room=room,
            name=name,
            pressure=pressure,
            breathing_rate=self.breathing_rate,
            apnea_count=self.apnea_count,
            flow_image_b64=self.flow_image_b64
        )

        success, response = send_upload_request(SERVER_URL, payload)
        if not success:
            messagebox.showerror("Upload Failed", str(response))
            return

        messagebox.showinfo("Upload Successful", "Data uploaded successfully.")

        if not self.uploaded:
            self.uploaded = True
            self.mrn_entry.config(state="disabled")
            self.room_entry.config(state="disabled")
            self.start_polling()

    def start_polling(self):
        """Start periodic polling for commanded pressure updates.

        Schedules the poll_commanded_pressure method to run every
        30 seconds using the tkinter after mechanism. Should be
        called once after the first successful upload.

        Returns:
            None
        """
        self.poll_commanded_pressure()

    def poll_commanded_pressure(self):
        """Poll the server for a new commanded CPAP pressure.

        Queries the server for the most recently commanded pressure
        for the current room. If a new pressure is received that
        differs from the last known commanded pressure, updates the
        CPAP pressure entry field automatically. Reschedules itself
        to run again after 30 seconds.

        Returns:
            None
        """
        room = self.room_entry.get().strip()
        if not room:
            self.root.after(30000, self.poll_commanded_pressure)
            return

        pressure = fetch_commanded_pressure(SERVER_URL, room)

        if pressure is not None and pressure != self.last_commanded_pressure:
            self.last_commanded_pressure = pressure
            self.pressure_entry.config(state="normal")
            self.pressure_entry.delete(0, tk.END)
            self.pressure_entry.insert(0, str(pressure))
            if self.uploaded:
                self.pressure_entry.config(state="normal")

        self.root.after(30000, self.poll_commanded_pressure)

    def reset_gui(self):
        """Handle reset button click.

        Clears all entry fields, displayed labels, and the flow plot
        image. Resets all instance variables to their initial state
        and reactivates the MRN and room number entry fields so the
        GUI can be used for a new patient.

        Returns:
            None
        """
        self.name_entry.delete(0, tk.END)

        self.mrn_entry.config(state="normal")
        self.mrn_entry.delete(0, tk.END)

        self.room_entry.config(state="normal")
        self.room_entry.delete(0, tk.END)

        self.pressure_entry.delete(0, tk.END)

        self.breathing_rate_label.config(text="--")
        self.apnea_label.config(text="--", fg="black")
        self.flow_plot_label.config(image="")
        self.flow_plot_label.image = None

        self.uploaded = False
        self.flow_image_b64 = None
        self.breathing_rate = None
        self.apnea_count = None
        self.last_commanded_pressure = None
        self.times = None
        self.flow = None


def main():
    """Launch the patient-side GUI application.

    Creates the root tkinter window, instantiates the PatientGUI,
    and starts the tkinter main event loop.

    Returns:
        None
    """
    root = tk.Tk()
    PatientGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
