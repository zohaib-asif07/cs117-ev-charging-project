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

# folders and starting files


# makes any missing folders and files
def ensure_files():
    folders = [DATA_FOLDER, LOGS_FOLDER, BILLS_FOLDER, PREDICTIONS_FOLDER, PLOTS_FOLDER]
    for folder in folders:
        os.makedirs(folder, exist_ok=True)

    load_config()

    if not os.path.exists(USERS_FILE):
        admin = User("U001", "Admin", "admin", "admin123", 0, 80)
        write_rows(USERS_FILE, USER_COLUMNS, [admin.to_row()])
        print("  Created users.csv with the default admin (U001 / admin123)")
        log_event("INFO", "Created users.csv with the default admin")

    create_file_if_missing(VEHICLES_FILE, VEHICLE_COLUMNS)

    if not os.path.exists(TARIFF_FILE):
        save_tariff_rows(default_tariff_rows())
        log_event("INFO", "Created tariff.csv with the default tariff")

    create_file_if_missing(ALERTS_FILE, ALERT_COLUMNS)


# users and vehicles


def has_admin(users):
    for user_id in users:
        if users[user_id].is_admin():
            return True
    return False


# loads users.csv and vehicles.csv into a dict {user_id: User}
def load_users():
    users = {}
    for row in read_rows(USERS_FILE, USER_COLUMNS):
        user_id = row["user_id"].upper()
        if user_id in users:
            report_problem(USERS_FILE, "user " + user_id, "duplicate user ID")
            continue
        try:
            budget = float(row["monthly_budget"])
            target = to_int(row["target_soc"])
            user = User(user_id, row["name"], row["role"], row["password"], budget, target)
        except ValueError as error:
            report_problem(USERS_FILE, "user " + user_id, str(error))
            continue
        users[user_id] = user

    for row in read_rows(VEHICLES_FILE, VEHICLE_COLUMNS):
        user_id = row["user_id"].upper()
        where = "vehicle '" + row["vehicle_name"] + "'"
        if user_id not in users:
            report_problem(VEHICLES_FILE, where, "user " + user_id + " does not exist")
            continue
        try:
            vehicle = Vehicle(row["vehicle_name"], row["category"],
                              float(row["battery_kwh"]), float(row["efficiency_wh_per_km"]),
                              float(row["charger_kw"]), text_to_bool(row["fixed_route"]),
                              float(row["route_km"]))
            users[user_id].add_vehicle(vehicle)
        except (ValueError, InvalidVehicleError, DuplicateVehicleError) as error:
            report_problem(VEHICLES_FILE, where, str(error))

    # always keep an admin
    if not has_admin(users):
        new_id = utils.next_user_id(users)
        users[new_id] = User(new_id, "Admin", "admin", "admin123", 0, 80)
        print("  No admin was found, so a default admin was added:", new_id, "/ admin123")
        log_event("WARNING", "No admin found, default admin " + new_id + " added")
        save_users(users)
    return users


# saves users and their vehicles
def save_users(users):
    user_rows = []
    vehicle_rows = []
    for user_id in sorted(users):
        user = users[user_id]
        user_rows.append(user.to_row())
        for name in user.vehicles:
            vehicle_rows.append(user.vehicles[name].to_row(user_id))
    users_saved = write_rows(USERS_FILE, USER_COLUMNS, user_rows)
    vehicles_saved = write_rows(VEHICLES_FILE, VEHICLE_COLUMNS, vehicle_rows)
    return users_saved and vehicles_saved


# tariff


# tariff.csv rows from the default tariff in config
def tariff_rows_from_settings(tariff_settings):
    rows = []
    for slab in tariff_settings["slabs"]:
        row = {
            "slab_min_units": slab[0],
            "slab_max_units": slab[1],
            "offpeak_rate": slab[2],
            "peak_rate": slab[3],
            "fixed_charge": tariff_settings["fixed_charge"],
            "tax_percent": tariff_settings["tax_percent"],
            "peak_start": tariff_settings["peak_start"],
            "peak_end": tariff_settings["peak_end"],
        }
        rows.append(row)
    return rows


def default_tariff_rows():
    settings = load_config()
    try:
        rows = tariff_rows_from_settings(settings["default_tariff"])
    except (KeyError, IndexError, TypeError):
        log_event("ERROR", "default_tariff in config.json is broken, built-in tariff used")
        rows = []
    if len(rows) == 0:
        rows = tariff_rows_from_settings(default_config()["default_tariff"])
    return rows


# loads tariff.csv, falls back to default if broken
def load_tariff_rows():
    rows = []
    for row in read_rows(TARIFF_FILE, TARIFF_COLUMNS):
        try:
            new_row = {}
            for column in TARIFF_COLUMNS:
                new_row[column] = float(row[column])
            new_row["peak_start"] = int(new_row["peak_start"])
            new_row["peak_end"] = int(new_row["peak_end"])
            if new_row["peak_start"] < 0 or new_row["peak_start"] > 23:
                raise ValueError("peak hour must be 0-23")
            if new_row["peak_end"] < 0 or new_row["peak_end"] > 23:
                raise ValueError("peak hour must be 0-23")
            rows.append(new_row)
        except ValueError as error:
            report_problem(TARIFF_FILE, "a slab row", str(error))

    if len(rows) == 0:
        print("  The tariff file is empty or broken, so the default tariff is used.")
        log_event("WARNING", "Default tariff used because tariff.csv was empty or broken")
        rows = default_tariff_rows()
        save_tariff_rows(rows)
    return rows


def save_tariff_rows(rows):
    return write_rows(TARIFF_FILE, TARIFF_COLUMNS, rows)


# charging logs


def log_file_path(user_id, month):
    return os.path.join(LOGS_FOLDER, user_id + "_" + month + ".csv")


def save_charging_log(user_id, month, rows):
    os.makedirs(LOGS_FOLDER, exist_ok=True)
    return write_rows(log_file_path(user_id, month), LOG_COLUMNS, rows)


# loads a month's log with numbers converted, [] if none
def load_charging_log(user_id, month):
    path = log_file_path(user_id, month)
    if not os.path.exists(path):
        return []
    rows = []
    for row in read_rows(path, LOG_COLUMNS):
        try:
            for column in LOG_NUMBER_COLUMNS:
                row[column] = float(row[column])
            row["day_no"] = to_int(row["day_no"])
            row["start_hour"] = to_int(row["start_hour"])
            rows.append(row)
        except ValueError:
            report_problem(path, "day " + str(row["day_no"]), "a value is not a number")
    return rows


# months that have a log for this user
def list_log_months(user_id):
    months = []
    if not os.path.exists(LOGS_FOLDER):
        return months
    start = user_id + "_"
    for file_name in os.listdir(LOGS_FOLDER):
        if file_name.startswith(start) and file_name.endswith(".csv"):
            month = file_name[len(start):len(file_name) - 4]
            if utils.is_valid_month(month):
                months.append(month)
    months.sort()
    return months


# bills


# bills use YYYYMM in the file name
def bill_file_path(user_id, month, extension):
    return os.path.join(BILLS_FOLDER, user_id + "_" + month.replace("-", "") + extension)


def save_bill(bill):
    os.makedirs(BILLS_FOLDER, exist_ok=True)
    path = bill_file_path(bill["user_id"], bill["month"], ".csv")
    return write_rows(path, BILL_COLUMNS, [bill])


# None if there is no bill
def load_bill(user_id, month):
    path = bill_file_path(user_id, month, ".csv")
    if not os.path.exists(path):
        return None
    rows = read_rows(path, BILL_COLUMNS)
    if len(rows) == 0:
        return None
    bill = rows[0]
    try:
        for column in BILL_NUMBER_COLUMNS:
            bill[column] = float(bill[column])
    except ValueError:
        report_problem(path, "bill", "a value is not a number")
        return None
    return bill


# bonus: receipt as a .txt next to the bill
def save_receipt_text(user_id, month, lines):
    os.makedirs(BILLS_FOLDER, exist_ok=True)
    path = bill_file_path(user_id, month, ".txt")
    try:
        with open(path, "w", encoding="utf-8") as file:
            for line in lines:
                file.write(line + "\n")
        return path
    except OSError:
        print("  Error: could not save", path)
        log_event("ERROR", "Could not save " + path)
        return None


# alerts


def load_alerts():
    return read_rows(ALERTS_FILE, ALERT_COLUMNS)


# replaces this user's alerts for the month, keeps the rest
def save_alerts(user_id, month, new_alerts):
    kept = []
    for alert in read_rows(ALERTS_FILE, ALERT_COLUMNS):
        same_user = alert["user_id"] == user_id
        same_month = alert["date"].startswith(month)
        if same_user and same_month:
            continue  # old alert, replaced below
        kept.append(alert)
    for alert in new_alerts:
        kept.append(alert)
    return write_rows(ALERTS_FILE, ALERT_COLUMNS, kept)


# predictions and plots


def save_prediction(user_id, month, rows):
    os.makedirs(PREDICTIONS_FOLDER, exist_ok=True)
    path = os.path.join(PREDICTIONS_FOLDER, user_id + "_" + month + ".csv")
    if write_rows(path, PREDICTION_COLUMNS, rows):
        return path
    return None

def plot_path(user_id, chart_name):
    os.makedirs(PLOTS_FOLDER, exist_ok=True)
    return os.path.join(PLOTS_FOLDER, user_id + "_" + chart_name + ".png")


# backups


# copies data/ and config.json into backups/
def backup_data():
    os.makedirs(BACKUP_FOLDER, exist_ok=True)
    name = "backup_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    while os.path.exists(os.path.join(BACKUP_FOLDER, name)):
        name = name + "_2"
    target = os.path.join(BACKUP_FOLDER, name)
    shutil.copytree(DATA_FOLDER, os.path.join(target, "data"))
    if os.path.exists(CONFIG_FILE):
        shutil.copy(CONFIG_FILE, target)
    log_event("INFO", "Backup created: " + name)
    return name


def list_backups():
    names = []
    if not os.path.exists(BACKUP_FOLDER):
        return names
    for name in os.listdir(BACKUP_FOLDER):
        if os.path.isdir(os.path.join(BACKUP_FOLDER, name)):
            names.append(name)
    names.sort()
    return names


# puts a backup back in place of data/
def restore_backup(name):
    source = os.path.join(BACKUP_FOLDER, name, "data")
    if not os.path.exists(source):
        return False
    shutil.rmtree(DATA_FOLDER)
    shutil.copytree(source, DATA_FOLDER)
    config_copy = os.path.join(BACKUP_FOLDER, name, CONFIG_FILE)
    if os.path.exists(config_copy):
        shutil.copy(config_copy, CONFIG_FILE)
    log_event("INFO", "Backup restored: " + name)
    return True


# export


# copies a user's log and bill into exports/
def export_user_files(user_id, month):
    os.makedirs(EXPORT_FOLDER, exist_ok=True)
    copied = []
    log_path = log_file_path(user_id, month)
    if os.path.exists(log_path):
        new_path = os.path.join(EXPORT_FOLDER, "charging_log_" + user_id + "_" + month + ".csv")
        shutil.copy(log_path, new_path)
        copied.append(new_path)
    bill_path = bill_file_path(user_id, month, ".csv")
    if os.path.exists(bill_path):
        new_path = os.path.join(EXPORT_FOLDER, "bill_" + user_id + "_" + month + ".csv")
        shutil.copy(bill_path, new_path)
        copied.append(new_path)
    if len(copied) > 0:
        log_event("INFO", "Files exported for " + user_id + " " + month)
    return copied


