import base64
import io
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import requests
import database
from PIL import Image, ImageDraw, ImageTk

# SERVER = "http://vcm-52544.vm.duke.edu:5000"
SERVER = "http://3.148.208.94:5000"
big_font = ("arial", 24)
base_font = ("arial", 16)
combo_font = ("arial", 12)


def validate_pressure(value):
    """Return value as int if between 4 and 25 inclusive, else None."""
    try:
        pressure = int(value)
    except (ValueError, TypeError):
        return None
    return pressure if 4 <= pressure <= 25 else None


def load_tk_image(filename):
    pillow_image = Image.open(filename)

    width, height = pillow_image.size
    alpha = 100/width if width > height else 100/height
    new_width = round(width*alpha)
    new_height = round(height*alpha)
    pillow_image = pillow_image.resize((new_width, new_height))

    tk_image = ImageTk.PhotoImage(pillow_image)

    return tk_image


def main_window():
    def quit_btn_cmd():
        root.destroy()

    def fetch_rooms():
        """Return list of room number strings from the server,
        or empty list on failure."""
        try:
            response = requests.get(f"{SERVER}/rooms")
            if response.status_code == 200:
                return response.json()
        except Exception:
            return []

    def fetch_room_info(room_number):
        """Return patient info dict from the server for the given room,
        or None on failure."""
        try:
            response = requests.get(f"{SERVER}/room/{room_number}")
            if response.status_code == 200:
                return response.json()
        except Exception:
            pass
        return None

    def fetch_timestamps(room_number):
        """Return list of timestamp strings for the room's patient,
        or empty list on failure."""
        try:
            response = requests.get(
                f"{SERVER}/room/{room_number}/timestamps")
            if response.status_code == 200:
                return response.json()
        except Exception:
            pass
        return []

    def fetch_cpap_image(room_number, timestamp):
        """Return b64 image string for the given room and timestamp,
        or None on failure."""
        ts_url = timestamp.replace(" ", "T")
        try:
            response = requests.get(
                f"{SERVER}/room/{room_number}/cpap/{ts_url}")
            if response.status_code == 200:
                return response.json()
        except Exception:
            pass
        return None

    def fetch_commanded_pressure(room):
        """Return commanded pressure int for the room, or None if unset."""
        try:
            response = requests.get(
                f"{SERVER}/room/{room}/commanded_pressure")
            if response.status_code == 200:
                return response.json()
        except Exception:
            pass
        return None

    def send_commanded_pressure(room, pressure):
        try:
            response = requests.post(
                f"{SERVER}/room/{room}/commanded_pressure",
                json={"commanded_pressure": pressure}
            )
            return response.status_code == 200
        except Exception:
            return False

    def pressure_btn_cmd():
        room = room_var.get()
        if not room:
            messagebox.showwarning("No Room", "Please select a room first.")
            return
        pressure = validate_pressure(pressure_entry.get())
        if pressure is None:
            messagebox.showerror(
                "Invalid Input",
                "Pressure must be an integer between 4 and 25 cmH2O."
            )
            return
        if send_commanded_pressure(room, pressure):
            messagebox.showinfo(
                "Success", f"Commanded pressure set to {pressure} cmH2O.")
            pressure_entry.delete(0, tk.END)
            cmd_p = fetch_commanded_pressure(room)
            commanded_pressure_var.set(str(cmd_p) if cmd_p is not None
                                       else "N/A")
        else:
            messagebox.showerror("Error", "Failed to send commanded pressure.")

    hist_b64 = [None]
    latest_b64 = [None]

    def save_image_cmd(b64_ref):
        b64 = b64_ref[0]
        if b64 is None:
            messagebox.showwarning("No Image", "No image loaded to save.")
            return
        filepath = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG files", "*.png"),
                       ("JPEG files", "*.jpg *.jpeg"),
                       ("All files", "*.*")]
        )
        if not filepath:
            return
        try:
            img_bytes = base64.b64decode(b64)
            pillow_image = Image.open(io.BytesIO(img_bytes))
            pillow_image.save(filepath)
        except Exception as e:
            messagebox.showerror("Save Failed", str(e))

    def decode_cpap_image(b64_string):
        """Decode a base64 image string and return an ImageTk.PhotoImage,
        or a blank white image if the data cannot be identified."""
        try:
            img_bytes = base64.b64decode(b64_string)
            pillow_image = Image.open(io.BytesIO(img_bytes))
            pillow_image = pillow_image.resize((400, 300), Image.LANCZOS)
        except Image.UnidentifiedImageError:
            pillow_image = Image.new("RGB", (400, 300), color="white")
            draw = ImageDraw.Draw(pillow_image)
            text = "No flow graph found"
            bbox = draw.textbbox((0, 0), text)
            x = (400 - (bbox[2] - bbox[0])) // 2
            y = (300 - (bbox[3] - bbox[1])) // 2
            draw.text((x, y), text, fill="black")
        return ImageTk.PhotoImage(pillow_image)

    def set_image(label, b64_string):
        """Decode b64_string and display it on label, or clear label."""
        if b64_string:
            tk_image = decode_cpap_image(b64_string)
            label.config(image=tk_image)
            label.image = tk_image
        else:
            label.config(image="")
            label.image = None

    def set_timestamp(event):
        room = room_var.get()
        ts = ts_dropdown.get()
        if not room or not ts:
            return
        b64 = fetch_cpap_image(room, ts)
        hist_b64[0] = b64
        set_image(historical_image_label, b64)
        hist_ts_label.config(text=ts)

    def set_current_room(event):
        room = room_var.get()
        if not room:
            return
        data = fetch_room_info(room)
        if data is None:
            for var in (name_var, mrn_var, pressure_var, br_var, apnea_var):
                var.set("N/A")
            apnea_label.config(foreground="black")
            apnea_value.config(foreground="black")
            ts_dropdown["values"] = []
            ts_dropdown.set("")
            hist_b64[0] = None
            latest_b64[0] = None
            set_image(historical_image_label, None)
            set_image(latest_image_label, None)
            hist_ts_label.config(text="")
            latest_ts_label.config(text="")
            commanded_pressure_var.set("N/A")
            return

        name_var.set(data.get("name", "N/A") or "N/A")
        mrn_var.set(str(data.get("mrn", "N/A")))

        timestamps = fetch_timestamps(room)
        display_ts = [ts.replace("T", " ") for ts in timestamps]
        ts_dropdown["values"] = display_ts
        if display_ts:
            ts_dropdown.current(len(display_ts) - 1)
            b64_hist = fetch_cpap_image(room, display_ts[-1])
            hist_b64[0] = b64_hist
            set_image(historical_image_label, b64_hist)
            hist_ts_label.config(text=display_ts[-1])
        else:
            ts_dropdown.set("")
            hist_b64[0] = None
            set_image(historical_image_label, None)
            hist_ts_label.config(text="")

        cpap = data.get("latest_cpap")
        if cpap:
            pressure_var.set(str(cpap.get("pressure", "N/A")))
            br_var.set(str(cpap.get("breathing_rate", "N/A")))
            apnea_count = cpap.get("apnea_count")
            apnea_var.set(str(apnea_count) if apnea_count is not None
                          else "N/A")
            if apnea_count is not None and apnea_count >= 2:
                apnea_label.config(foreground="red")
                apnea_value.config(foreground="red")
            else:
                apnea_label.config(foreground="black")
                apnea_value.config(foreground="black")
            latest_b64[0] = cpap.get("flow_image")
            set_image(latest_image_label, cpap.get("flow_image"))
            latest_ts_label.config(
                text=cpap.get("timestamp", "").replace("T", " "))
        else:
            for var in (pressure_var, br_var, apnea_var):
                var.set("N/A")
            apnea_label.config(foreground="black")
            apnea_value.config(foreground="black")
            latest_b64[0] = None
            set_image(latest_image_label, None)
            latest_ts_label.config(text="")

        cmd_p = fetch_commanded_pressure(room)
        commanded_pressure_var.set(str(cmd_p) if cmd_p is not None else "N/A")

    root = tk.Tk()
    root.title("Monitoring GUI")
    root.state("zoomed")
    root.columnconfigure(3, weight=1)
    root.columnconfigure(4, weight=1)

    label_room = tk.Label(root, text="Select Room:", font=base_font)
    label_room.grid(column=0, row=0, sticky=tk.E, padx=5, pady=5)

    room_var = tk.StringVar()
    room_dropdown = ttk.Combobox(root, font=combo_font,
                                 textvariable=room_var, state="readonly")
    room_dropdown["values"] = fetch_rooms()
    room_dropdown.state(['readonly'])
    room_dropdown.grid(column=1, row=0, sticky=tk.W, padx=5, pady=5)

    button_quit = tk.Button(root, text="Quit", font=big_font,
                            background="black", foreground="white",
                            command=quit_btn_cmd)
    button_quit.grid(column=2, row=0, columnspan=2, sticky=tk.EW,
                     padx=5, pady=5)

    lbl_historical = tk.Label(root, text="Historical", font=big_font)
    lbl_historical.grid(column=3, row=1, padx=10, pady=5)

    lbl_latest = tk.Label(root, text="Latest", font=big_font)
    lbl_latest.grid(column=2, row=1, padx=10, pady=5)

    fields = [
        ("Patient Name:", "name_var"),
        ("MRN:", "mrn_var"),
        ("Latest Pressure (cmH2O):", "pressure_var"),
        ("Latest Breathing Rate (br/min):", "br_var"),
        ("Latest Apnea Count:", "apnea_var"),
    ]
    name_var = tk.StringVar(value="N/A")
    mrn_var = tk.StringVar(value="N/A")
    pressure_var = tk.StringVar(value="N/A")
    br_var = tk.StringVar(value="N/A")
    apnea_var = tk.StringVar(value="N/A")
    var_map = {
        "name_var": name_var,
        "mrn_var": mrn_var,
        "pressure_var": pressure_var,
        "br_var": br_var,
        "apnea_var": apnea_var,
    }

    apnea_label = None
    apnea_value = None
    for row_idx, (label_text, var_key) in enumerate(fields, start=1):
        lbl = tk.Label(root, text=label_text, font=base_font)
        lbl.grid(column=0, row=row_idx, sticky=tk.E, padx=5, pady=5)
        val = tk.Label(root, textvariable=var_map[var_key], font=base_font)
        val.grid(column=1, row=row_idx, sticky=tk.W, padx=5, pady=5)
        if var_key == "apnea_var":
            apnea_label = lbl
            apnea_value = val

    lbl_ts = tk.Label(root, text="Select Timestamp:", font=base_font)
    lbl_ts.grid(column=0, row=6, sticky=tk.E, padx=5, pady=5)
    ts_dropdown = ttk.Combobox(root, font=combo_font, state="readonly")
    ts_dropdown.grid(column=1, row=6, sticky=tk.W, padx=5, pady=5)

    historical_image_label = tk.Label(root)
    historical_image_label.grid(column=3, row=2, rowspan=4, padx=10, pady=5,
                                sticky=tk.NSEW)

    latest_image_label = tk.Label(root)
    latest_image_label.grid(column=2, row=2, rowspan=4, padx=10, pady=5,
                            sticky=tk.NSEW)

    hist_ts_label = tk.Label(root, text="", font=base_font)
    hist_ts_label.grid(column=3, row=6, padx=10, pady=5)

    latest_ts_label = tk.Label(root, text="", font=base_font)
    latest_ts_label.grid(column=2, row=6, padx=10, pady=5)

    commanded_pressure_var = tk.StringVar(value="N/A")
    btn_save_latest = tk.Button(
        root, text="Save Latest Image", font=base_font,
        command=lambda: save_image_cmd(latest_b64))
    btn_save_latest.grid(column=2, row=7, sticky=tk.EW, padx=10, pady=5)

    btn_save_hist = tk.Button(
        root, text="Save Historical Image", font=base_font,
        command=lambda: save_image_cmd(hist_b64))
    btn_save_hist.grid(column=3, row=7, sticky=tk.EW, padx=10, pady=5)

    lbl_cmd_p = tk.Label(root, text="Commanded Pressure (cmH2O):",
                         font=base_font)
    lbl_cmd_p.grid(column=0, row=8, sticky=tk.E, padx=5, pady=5)
    val_cmd_p = tk.Label(root, textvariable=commanded_pressure_var,
                         font=base_font)
    val_cmd_p.grid(column=1, row=8, sticky=tk.W, padx=5, pady=5)

    lbl_pressure_cmd = tk.Label(root, text="Set Pressure (cmH2O):",
                                font=base_font)
    lbl_pressure_cmd.grid(column=0, row=9, sticky=tk.E, padx=5, pady=5)
    pressure_entry = tk.Entry(root, font=base_font, width=6)
    pressure_entry.grid(column=1, row=9, sticky=tk.EW, padx=5, pady=5)
    btn_send_pressure = tk.Button(root, text="Send", font=base_font,
                                  command=pressure_btn_cmd)
    btn_send_pressure.grid(column=2, row=9, sticky=tk.EW, padx=5, pady=5)

    def periodic_update():
        if room_var.get():
            set_current_room(None)
        root.after(30000, periodic_update)

    room_dropdown.bind("<<ComboboxSelected>>", set_current_room)
    ts_dropdown.bind("<<ComboboxSelected>>", set_timestamp)

    root.after(30000, periodic_update)
    root.mainloop()
    print("Finished")


if __name__ == "__main__":
    main_window()
