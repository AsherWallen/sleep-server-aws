"""
breath_analysis.py

CPAP flow analysis module for the Sleep Lab Monitoring System.
Provides functions to convert raw ADC pressure data into flow measurements
and detect breaths and apnea events.

Intended to be called from a GUI or server module via analyze_cpap_file().
"""

import logging
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks


# ---------------------------------------------------------------------------
# ADC / Pressure / Flow conversion
# ---------------------------------------------------------------------------

def adc_to_pressure(adc_value):
    """Convert ADC values to pressure readings using a given linear equation.

    The function converts a raw ADC count from the pressure sensor into a
    pressure value in cm of water. This is based on a linear relationship:
    Pressure (cm-H2O) = [(25.4) / (14745 - 1638)] * (ADC_value - 1638).

    Args:
        adc_value (float): raw ADC reading from the pressure sensor

    Returns:
        float: calculated pressure in cm-H2O
    """
    return (25.4 / (14745 - 1638)) * (adc_value - 1638)


def compute_venturi_flow(p2_adc, p1_ins_adc, p1_exp_adc):
    """Compute the signed volumetric flow through the V1 venturi
    at one time point.

    The function converts three ADC pressure readings into a volumetric flow
    rate using the Bernoulli-derived venturi equation. The sign of the result
    indicates flow direction: positive values represent inspiration (flow
    toward the patient) and negative values represent expiration (flow away
    from the patient). Direction is determined by comparing p1_ins_adc and
    p1_exp_adc — whichever is larger identifies the active flow port.

    Physical constants used:
        rho = 1.199 kg/m^3  (moist air density)
        d1  = 15 mm         (upstream tube diameter)
        d2  = 12 mm         (constriction diameter)

    Args:
        p2_adc (float): raw ADC reading at the venturi constriction (P2)
        p1_ins_adc (float): raw ADC reading at the upstream inspiration
            port (P1-ins)
        p1_exp_adc (float): raw ADC reading at the upstream expiration
            port (P1-exp)

    Returns:
        float: signed volumetric flow rate in m^3/s. Returns 0.0 if the
            computed pressure differential is non-positive.
    """
    RHO = 1.199
    D1 = 0.015
    D2 = 0.012
    A1 = np.pi * (D1 / 2) ** 2
    A2 = np.pi * (D2 / 2) ** 2
    COEFF = A1 * A2 / np.sqrt(A1 ** 2 - A2 ** 2)
    PA_PER_CMH2O = 98.0665

    p2 = adc_to_pressure(p2_adc) * PA_PER_CMH2O
    p1_ins = adc_to_pressure(p1_ins_adc) * PA_PER_CMH2O
    p1_exp = adc_to_pressure(p1_exp_adc) * PA_PER_CMH2O

    if p1_ins >= p1_exp:
        delta_p = p1_ins - p2
        sign = 1.0
    else:
        delta_p = p1_exp - p2
        sign = -1.0

    if delta_p <= 0:
        return 0.0

    return sign * COEFF * np.sqrt(2 * delta_p / RHO)


def compute_flow_series(times, v1_p2, v1_p1_ins, v1_p1_exp):
    """Compute the signed V1 flow time series from raw ADC column arrays.

    The function applies compute_venturi_flow to each time point in the
    recording, producing a flow signal where positive values correspond to
    inspiration and negative values to expiration. Only the V1 (patient-side)
    venturi columns are used here, as V1 captures the patient's breathing
    directly.

    Args:
        times (np.ndarray): time stamps in seconds, shape (N,)
        v1_p2 (np.ndarray): V1 constriction pressure ADC values, shape (N,)
        v1_p1_ins (np.ndarray): V1 upstream inspiration ADC values, shape (N,)
        v1_p1_exp (np.ndarray): V1 upstream expiration ADC values, shape (N,)

    Returns:
        tuple: a two-element tuple (times, flow) where both are np.ndarray
            of shape (N,) and flow is in m^3/s
    """
    flow = np.array([
        compute_venturi_flow(p2, ins, exp)
        for p2, ins, exp in zip(v1_p2, v1_p1_ins, v1_p1_exp)
    ])
    return times, flow


# ---------------------------------------------------------------------------
# Breath / apnea detection
# ---------------------------------------------------------------------------

def detect_breaths(times, flow, smoothing_sigma_s=0.15,
                   min_peak_distance_s=3.0, prominence_fraction=0.15):
    """Detect inspiratory breath peaks from a signed flow time series.

    The function identifies individual breaths by locating positive peaks in
    the flow signal, which correspond to inhalation events. Before peak
    detection, a Gaussian filter is applied to suppress high-frequency sensor
    noise. The signal is then clipped to its positive portion so that
    expiratory flow does not interfere with breath identification. Peaks are
    found using scipy's find_peaks with constraints on height, inter-peak
    distance, prominence, and minimum width — all tuned for data sampled at
    approximately 100 Hz with normal adult breathing rates (8–20 breaths/min).

    Apnea events are counted as any gap between consecutive breath peaks that
    exceeds 10 seconds, per the assignment specification.

    Default parameter tuning guidance:
        smoothing_sigma_s   -- increase toward 0.3 s if noise is heavy;
                               decrease toward 0.05 s if peaks are being merged
        min_peak_distance_s -- 3.0 s enforces a ceiling of ~20 breaths/min;
                               lower only if analyzing exercise/
                               hyperventilation
        prominence_fraction -- raise toward 0.25 to reject noise bumps;
                               lower toward 0.08 to catch shallow breaths

    Args:
        times (np.ndarray): time stamps in seconds, assumed uniformly spaced
        flow (np.ndarray): signed volumetric flow in m^3/s
        smoothing_sigma_s (float): standard deviation of the Gaussian smoothing
            kernel in seconds. Defaults to 0.15.
        min_peak_distance_s (float): minimum required time between consecutive
            detected peaks in seconds. Defaults to 3.0.
        prominence_fraction (float): minimum peak prominence expressed as a
            fraction of the maximum positive flow value. Defaults to 0.15.

    Returns:
        tuple: a two-element tuple containing
            - breath_times (list of float): time in seconds of each detected
              breath peak
            - apnea_count (int): number of inter-breath intervals exceeding
              10 seconds
    """
    dt = float(np.median(np.diff(times)))
    fs = 1.0 / dt

    flow_smooth = gaussian_filter1d(flow.astype(float),
                                    sigma=smoothing_sigma_s * fs)
    insp = np.clip(flow_smooth, 0, None)

    if insp.max() == 0:
        logging.warning("No positive inspiratory flow detected in signal.")
        return [], 0

    height_threshold = prominence_fraction * insp.max()
    min_distance_samples = int(min_peak_distance_s * fs)

    peak_indices, _ = find_peaks(
        insp,
        height=height_threshold,
        distance=min_distance_samples,
        prominence=height_threshold,
        width=int(0.3 * fs),
    )

    breath_times = times[peak_indices].tolist()

    apnea_count = 0
    if len(breath_times) > 1:
        gaps = np.diff(breath_times)
        apnea_count = int(np.sum(gaps > 10.0))

    return breath_times, apnea_count


# ---------------------------------------------------------------------------
# File parsing
# ---------------------------------------------------------------------------

def parse_cpap_file(input_file):
    """Read and validate a CPAP data file, returning its columns as arrays.

    The function opens a comma-separated text file, validates the header
    against the expected seven-column format, and parses each data row into
    floating-point values. Any row that is missing values, contains a
    non-numeric string, or includes a NaN is skipped and logged as an error,
    consistent with the assignment specification. A single info log entry is
    created at the start of analysis.

    The expected header columns, in order, are:
        Time [s], Pressure V1-P2 [ADC], Pressure V1-P1-Ins [ADC],
        Pressure V1-P1-Exp [ADC], Pressure V2-P2 [ADC],
        Pressure V2-P1-Ins [ADC], Pressure V2-P1-Exp [ADC]

    Args:
        input_file (str): path to the .txt CPAP data file

    Returns:
        tuple: a seven-element tuple of np.ndarray objects
            (times, v1_p2, v1_p1_ins, v1_p1_exp, v2_p2, v2_p1_ins, v2_p1_exp),
            each of shape (N,). Returns None if the header is invalid or no
            valid data rows are found.
    """
    EXPECTED_HEADERS = [
        'Time [s]',
        'Pressure V1-P2 [ADC]',
        'Pressure V1-P1-Ins [ADC]',
        'Pressure V1-P1-Exp [ADC]',
        'Pressure V2-P2 [ADC]',
        'Pressure V2-P1-Ins [ADC]',
        'Pressure V2-P1-Exp [ADC]',
    ]

    rows = []

    with open(input_file, 'r') as f:
        raw_header = f.readline()
        headers = [h.strip() for h in raw_header.strip().split(',')]
        if headers != EXPECTED_HEADERS:
            logging.error(f"Invalid headers in {input_file}: {headers}")
            return None

        logging.info(f"Beginning data analysis, input file: {input_file}")

        for line_num, line in enumerate(f, start=2):
            line = line.strip()
            if not line:
                continue

            parts = line.split(',')
            if len(parts) != 7:
                logging.error(
                    f"Line {line_num}: expected 7 values, got {len(parts)}"
                )
                continue

            try:
                values = [float(p) for p in parts]
            except ValueError:
                logging.error(
                    f"Line {line_num}: non-numeric value in '{line}'"
                )
                continue

            if any(np.isnan(v) for v in values):
                logging.error(
                    f"Line {line_num}: NaN value in '{line}'"
                )
                continue

            rows.append(values)

    if not rows:
        logging.error(f"No valid data rows found in {input_file}")
        return None

    data = np.array(rows)
    return (
        data[:, 0],  # times
        data[:, 1],  # v1_p2
        data[:, 2],  # v1_p1_ins
        data[:, 3],  # v1_p1_exp
        data[:, 4],  # v2_p2
        data[:, 5],  # v2_p1_ins
        data[:, 6],  # v2_p1_exp
    )


# ---------------------------------------------------------------------------
# Public interface — call this from your GUI
# ---------------------------------------------------------------------------

def analyze_cpap_file(input_file):
    """Run the full CPAP analysis pipeline on a data file.

    This is the primary entry point intended to be called from the patient-side
    GUI. The function parses the input file, computes the V1 flow time series,
    detects breath peaks, and assembles all results into a single dictionary.
    The returned time and flow arrays are included so the GUI can pass them
    directly to a plotting function without re-running the computation.

    Args:
        input_file (str): path to the CPAP .txt data file

    Returns:
        dict: a dictionary containing the following keys, or None if the file
            cannot be parsed:

            - "duration" (float): total recording length in seconds
            - "breaths" (int): number of detected breath peaks
            - "breath_rate_bpm" (float): average breathing rate in breaths
              per minute
            - "breath_times" (list of float): time in seconds of each detected
              breath
            - "apnea_count" (int): number of apnea events (inter-breath gaps
              exceeding 10 seconds)
            - "times" (np.ndarray): time stamps in seconds, for plotting
            - "flow" (np.ndarray): signed flow values in m^3/s, for plotting
    """
    parsed = parse_cpap_file(input_file)
    if parsed is None:
        return None

    times, v1_p2, v1_p1_ins, v1_p1_exp, _, _, _ = parsed

    times, flow = compute_flow_series(times, v1_p2, v1_p1_ins, v1_p1_exp)

    breath_times, apnea_count = detect_breaths(times, flow)

    duration = float(times[-1] - times[0])
    n_breaths = len(breath_times)
    breath_rate_bpm = (n_breaths / duration * 60) if duration > 0 else 0.0

    return {
        "duration": duration,
        "breaths": n_breaths,
        "breath_rate_bpm": round(breath_rate_bpm, 2),
        "breath_times": breath_times,
        "apnea_count": apnea_count,
        "times": times,
        "flow": flow,
    }


# ---------------------------------------------------------------------------
# Standalone entry point (for testing only — not used by the GUI)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) < 2:
        print("Usage: python breath_analysis.py <input_file.txt>")
        sys.exit(1)

    results = analyze_cpap_file(sys.argv[1])

    if results is None:
        print("Analysis failed — check log output above.")
        sys.exit(1)

    print(f"Duration:        {results['duration']:.1f} s")
    print(f"Breaths:         {results['breaths']}")
    print(f"Breathing rate:  {results['breath_rate_bpm']} bpm")
    print(f"Apnea events:    {results['apnea_count']}")
    print(f"Breath times:    {results['breath_times']}")
