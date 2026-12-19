# main.py - login, admin menu and customer menu (run this file)

import getpass
import os
import traceback

import prediction
import storage
import utils
import visualization
from billing import (BillingEngine, print_receipt, make_receipt_lines,
                     consolidated_report, print_consolidated_report)
from models import (User, Vehicle, InvalidVehicleError, DuplicateVehicleError,
                    VehicleNotFoundError, UserNotFoundError, InvalidTripError)
from simulation import EVSimulator, SEASONS
from tariff import tariff_from_rows


MAX_LOGIN_TRIES = 3


# settings the admin can change: [key, description, min, max]
EDITABLE_SETTINGS = [
    ["low_soc_limit", "Low battery alert limit (%)", 1, 99],
    ["daily_charge_limit_kwh", "Daily charging alert limit (kWh)", 1, 1000],
    ["charging_efficiency", "Charging efficiency (0.5 to 1)", 0.5, 1],
    ["summer_extra_percent", "Summer extra energy use (%)", 0, 100],
    ["winter_extra_percent", "Winter extra energy use (%)", 0, 100],
    ["peak_charging_chance", "Chance a session starts in peak hours (%)", 0, 100],
    ["long_trip_chance", "Chance of a long trip on a day (%)", 0, 100],
    ["long_trip_factor", "Long trip distance multiplier", 1, 5],
    ["due_days_after_month", "Bill due days after month end", 1, 60],
    ["petrol_km_per_litre", "Petrol vehicle km per litre", 1, 100],
    ["petrol_price_per_litre", "Petrol price (Rs per litre)", 1, 5000],
    ["petrol_co2_per_litre", "CO2 per litre of petrol (kg)", 0, 10],
    ["grid_co2_per_kwh", "CO2 per kWh of electricity (kg)", 0, 5],
]


# small helpers


def load_tariff():
    return tariff_from_rows(storage.load_tariff_rows())


# month we're working on, kept in config.json
def current_month():
    return storage.load_config()["current_month"]


# raises UserNotFoundError if not found
def find_user(users, user_id):
    if user_id not in users:
        raise UserNotFoundError("No user with ID " + user_id)
    return users[user_id]


# asks for a user ID, None if it doesn't exist
def choose_user(users, prompt):
    user_id = input(prompt).strip().upper()
    try:
        return find_user(users, user_id)
    except UserNotFoundError as error:
        print(error)
        return None


def change_month(user=None):
    utils.print_title("CHANGE MONTH")
    print("Current month:", current_month())
    if user is not None:
        months = storage.list_log_months(user.user_id)
        if len(months) > 0:
            print("Months with charging data:", ", ".join(months))
    new_month = utils.get_month("Enter the month to work on (YYYY-MM): ")
    settings = storage.load_config()
    settings["current_month"] = new_month
    storage.save_config(settings)
    storage.log_event("INFO", "Current month changed to " + new_month)
    print("Now working on", new_month)


# asks twice until both match
def get_new_password():
    while True:
        password = getpass.getpass("Password (hidden): ")
        if password == "":
            print("Password cannot be empty.")
            continue
        again = getpass.getpass("Type the password again: ")
        if password == again:
            return password
        print("The passwords do not match. Please try again.")


def print_log_table(rows):
    print("Date".ljust(12) + "Vehicle".ljust(18) + "km".rjust(7) + "Used".rjust(8)
          + "Start".rjust(7) + "Charged".rjust(9) + "Peak".rjust(8) + "Off-pk".rjust(8)
          + "SoC%".rjust(7))
    utils.print_line()
    for row in rows:
        print(row["date"].ljust(12) + row["vehicle_name"][0:17].ljust(18)
              + str(row["distance_km"]).rjust(7) + str(row["kwh_used"]).rjust(8)
              + (str(row["start_hour"]) + ":00").rjust(7) + str(row["kwh_charged"]).rjust(9)
              + str(row["peak_kwh"]).rjust(8) + str(row["offpeak_kwh"]).rjust(8)
              + str(row["soc_end"]).rjust(7))
    print("Rows:", len(rows), "(Used, Charged, Peak and Off-pk are in kWh)")
