# storage.py - the only file that reads and writes files

import csv
import json
import os
import shutil
from datetime import datetime

import utils
from models import User, Vehicle, InvalidVehicleError, DuplicateVehicleError


# folder and file names
DATA_FOLDER = "data"
LOGS_FOLDER = os.path.join("data", "charging_logs")
BILLS_FOLDER = os.path.join("data", "bills")
PREDICTIONS_FOLDER = os.path.join("data", "predictions")
PLOTS_FOLDER = "plots"
BACKUP_FOLDER = "backups"
EXPORT_FOLDER = "exports"

USERS_FILE = os.path.join("data", "users.csv")
VEHICLES_FILE = os.path.join("data", "vehicles.csv")
TARIFF_FILE = os.path.join("data", "tariff.csv")
ALERTS_FILE = os.path.join("data", "alerts.csv")
CONFIG_FILE = "config.json"
SYSTEM_LOG_FILE = "system_log.txt"


# csv columns (same as the brief)
USER_COLUMNS = ["user_id", "name", "role", "password", "monthly_budget", "target_soc"]
VEHICLE_COLUMNS = ["user_id", "vehicle_name", "category", "battery_kwh",
                   "efficiency_wh_per_km", "charger_kw", "fixed_route", "route_km"]
TARIFF_COLUMNS = ["slab_min_units", "slab_max_units", "offpeak_rate", "peak_rate",
                  "fixed_charge", "tax_percent", "peak_start", "peak_end"]
LOG_COLUMNS = ["date", "day_no", "vehicle_name", "distance_km", "kwh_used", "start_hour",
               "kwh_charged", "peak_kwh", "offpeak_kwh", "soc_end"]
BILL_COLUMNS = ["user_id", "month", "total_km", "offpeak_kwh", "peak_kwh", "total_kwh",
                "energy_charge", "fixed_charge", "tax", "total_payable", "cost_per_km", "due_date"]
ALERT_COLUMNS = ["date", "user_id", "vehicle_name", "alert_type", "value", "threshold", "message"]
PREDICTION_COLUMNS = ["day_no", "predicted_kwh"]


# columns that hold numbers
LOG_NUMBER_COLUMNS = ["distance_km", "kwh_used", "kwh_charged", "peak_kwh", "offpeak_kwh", "soc_end"]
BILL_NUMBER_COLUMNS = ["total_km", "offpeak_kwh", "peak_kwh", "total_kwh", "energy_charge",
                       "fixed_charge", "tax", "total_payable", "cost_per_km"]


# settings that must be numbers
NUMBER_SETTINGS = ["charging_efficiency", "low_soc_limit", "daily_charge_limit_kwh",
                   "summer_extra_percent", "winter_extra_percent", "peak_charging_chance",
                   "long_trip_chance", "long_trip_factor", "due_days_after_month", "petrol_km_per_litre",
                   "petrol_price_per_litre", "petrol_co2_per_litre", "grid_co2_per_kwh"]


# system log


# adds a line to system_log.txt
def log_event(level, message):
    time_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(SYSTEM_LOG_FILE, "a", encoding="utf-8") as file:
            file.write(time_text + " | " + level + " | " + message + "\n")
    except OSError:
        print("  Warning: could not write to", SYSTEM_LOG_FILE)


# shows and logs a bad row (row is skipped)
def report_problem(path, where, reason):
    print("  Warning:", path, "-", where, "skipped:", reason)
    log_event("ERROR", path + " - " + where + " skipped: " + reason)


# settings (config.json)


# default settings, used when config.json is missing
def default_config():
    settings = {
        "current_month": "2026-11",
        "charging_efficiency": 0.9,
        "low_soc_limit": 20,
        "daily_charge_limit_kwh": 30,
        "summer_extra_percent": 10,
        "winter_extra_percent": 20,
        "peak_charging_chance": 40,
        "long_trip_chance": 15,
        "long_trip_factor": 2.5,
        "due_days_after_month": 14,
        "petrol_km_per_litre": 15,
        "petrol_price_per_litre": 265,
        "petrol_co2_per_litre": 2.31,
        "grid_co2_per_kwh": 0.45,
        "distance_ranges_km": {
            "Car": [15, 90],
            "Motorbike": [5, 40],
            "Rickshaw": [30, 90],
            "Van": [40, 150],
            "Bus": [60, 200],
            "Other": [10, 60],
        },
        "default_tariff": {
            "slabs": [[1, 100, 40, 55], [101, 300, 50, 70], [301, 999999, 60, 85]],
            "fixed_charge": 500,
            "tax_percent": 17,
            "peak_start": 18,
            "peak_end": 22,
        },
    }
    return settings


# loads config.json, makes or repairs it if needed
def load_config():
    defaults = default_config()
    if not os.path.exists(CONFIG_FILE):
        save_config(defaults)
        log_event("INFO", "Created config.json with default settings")
        return defaults

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            settings = json.load(file)
    except (ValueError, OSError):
        settings = None
    if not isinstance(settings, dict):
        # keep a copy of the broken file and start fresh
        print("  Warning: config.json was broken. A copy was saved as config.json.broken")
        print("  and a new config.json with default settings was created.")
        log_event("ERROR", "config.json was broken, replaced with default settings")
        try:
            shutil.copy(CONFIG_FILE, CONFIG_FILE + ".broken")
        except OSError:
            pass
        save_config(defaults)
        return defaults

    # fill in missing or wrong settings
    changed = False
    for key in defaults:
        if key not in settings:
            settings[key] = defaults[key]
            changed = True
    for key in NUMBER_SETTINGS:
        value = settings[key]
        if type(value) != int and type(value) != float:
            print("  Warning: setting", key, "in config.json is not a number, so the default is used.")
            log_event("ERROR", "Setting " + key + " is not a number, default used")
            settings[key] = defaults[key]
            changed = True
    if type(settings["current_month"]) != str or not utils.is_valid_month(settings["current_month"]):
        settings["current_month"] = defaults["current_month"]
        changed = True
    if changed:
        save_config(settings)
    return settings


def save_config(settings):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=4)
        return True
    except OSError:
        print("  Error: could not save", CONFIG_FILE)
        log_event("ERROR", "Could not save " + CONFIG_FILE)
        return False


# csv helpers


# writes rows to a csv (replaces old content)
def write_rows(path, columns, rows):
    try:
        with open(path, "w", newline="", encoding="utf-8") as file:
            # ignore keys that aren't columns
            writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        return True
    except OSError:
        print("  Error: could not save", path, "- close it if it is open in another program.")
        log_event("ERROR", "Could not save " + path)
        return False


# makes an empty csv with just the header
def create_file_if_missing(path, columns):
    if not os.path.exists(path):
        write_rows(path, columns, [])
        log_event("INFO", "Created missing file " + path)


# reads a csv into a list of dicts, skips broken lines
def read_rows(path, columns):
    if not os.path.exists(path):
        create_file_if_missing(path, columns)
        return []

    rows = []
    # utf-8-sig so Excel files work too
    with open(path, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        line_number = 0
        for values in reader:
            line_number += 1
            if line_number == 1:
                if values != columns:
                    report_problem(path, "line 1", "header row is not correct")
                continue  # header
            if len(values) == 0:
                continue
            if len(values) != len(columns):
                report_problem(path, "line " + str(line_number), "wrong number of values")
                continue
            row = {}
            for i in range(len(columns)):
                row[columns[i]] = values[i].strip()
            rows.append(row)
    return rows


# '21.0' -> 21
def to_int(text):
    return int(float(text))


# 'True'/'False' text -> bool
def text_to_bool(text):
    if text.strip().lower() == "true":
        return True
    if text.strip().lower() == "false":
        return False
    raise ValueError("fixed_route must be True or False")
