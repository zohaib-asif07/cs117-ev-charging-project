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


# login


# 3 tries, returns the User or None
def login(users):
    utils.print_title("LOGIN")
    tries = 0
    while tries < MAX_LOGIN_TRIES:
        user_id = input("User ID: ").strip().upper()
        password = getpass.getpass("Password (hidden): ")
        if user_id in users and users[user_id].password == password:
            storage.log_event("INFO", "Login: " + user_id)
            print("Welcome,", users[user_id].name + "!")
            return users[user_id]
        tries += 1
        storage.log_event("WARNING", "Failed login for user ID '" + user_id + "'")
        print("Wrong user ID or password.", MAX_LOGIN_TRIES - tries, "tries left.")
    return None


# admin: users


def show_users(users):
    utils.print_title("ALL USERS")
    print("ID".ljust(7) + "Name".ljust(18) + "Role".ljust(10) + "Budget (Rs)".rjust(12)
          + "Target %".rjust(10) + "Vehicles".rjust(10))
    utils.print_line()
    for user_id in sorted(users):
        user = users[user_id]
        print(user.user_id.ljust(7) + user.name[0:17].ljust(18) + user.role.ljust(10)
              + str(user.monthly_budget).rjust(12) + str(user.target_soc).rjust(10)
              + str(len(user.vehicles)).rjust(10))


def add_user(users):
    utils.print_title("ADD USER")
    user_id = utils.next_user_id(users)
    print("The new user's ID will be", user_id)
    name = utils.get_text("Name: ")
    for existing_id in users:
        if users[existing_id].name.lower() == name.lower():
            print("A user called", name, "already exists (" + existing_id + "). User not added.")
            return

    print("Role: 1. Customer   2. Admin")
    if utils.get_int("Choose the role: ", 1, 2) == 1:
        role = "customer"
    else:
        role = "admin"
    password = get_new_password()

    budget = 0
    target = 80
    if role == "customer":
        budget = utils.get_float("Monthly charging budget in Rs (0 for no budget): ", 0, 10000000)
        target = utils.get_int("Target charge level (20-100 %): ", 20, 100)

    try:
        user = User(user_id, name, role, password, budget, target)
    except ValueError as error:
        print("Could not add the user:", error)
        return
    users[user_id] = user
    storage.save_users(users)
    storage.log_event("INFO", "User added: " + user_id + " (" + role + ")")
    print("User", user_id, "added.")


# change name, password, budget or target
def edit_user(users):
    utils.print_title("EDIT USER")
    user = choose_user(users, "User ID to edit: ")
    if user is None:
        return
    print("Editing", user)
    print("1. Name")
    print("2. Password")
    print("3. Monthly budget")
    print("4. Target charge level")
    print("0. Cancel")
    choice = utils.get_int("What do you want to change? ", 0, 4)
    if choice == 0:
        return
    if choice == 1:
        user.name = utils.get_text("New name: ")
    elif choice == 2:
        user.password = get_new_password()
    elif choice == 3:
        user.monthly_budget = utils.get_float("New monthly budget (Rs): ", 0, 10000000)
    elif choice == 4:
        user.target_soc = utils.get_int("New target charge level (20-100 %): ", 20, 100)
    storage.save_users(users)
    storage.log_event("INFO", "User edited: " + user.user_id)
    print("Saved.")


# can't remove yourself
def remove_user(users, admin):
    utils.print_title("REMOVE USER")
    user = choose_user(users, "User ID to remove: ")
    if user is None:
        return
    if user.user_id == admin.user_id:
        print("You cannot remove your own account.")
        return
    if not utils.confirm("Remove " + str(user) + "?"):
        return
    del users[user.user_id]
    storage.save_users(users)
    storage.log_event("INFO", "User removed: " + user.user_id)
    print("User", user.user_id, "removed.")


# admin: tariff


# asks for new slabs and rates
def ask_for_slabs():
    count = utils.get_int("How many slabs (1-5)? ", 1, 5)
    slabs = []
    previous_max = 0
    for number in range(1, count + 1):
        print("Slab", number, "starts at", previous_max + 1, "units")
        if number == count:
            slab_max = 999999  # last slab, no upper limit
            print("  This is the last slab, so it has no upper limit.")
        else:
            # leave room for the next slabs
            largest = 99999 - (count - number)
            slab_max = utils.get_int("  Upper limit (units): ", previous_max + 1, largest)
        offpeak_rate = utils.get_float("  Off-peak rate (Rs per kWh): ", 1, 1000)
        # peak rate can't be lower than off-peak
        peak_rate = utils.get_float("  Peak rate (Rs per kWh): ", offpeak_rate, 1000)
        slabs.append({"min": previous_max + 1, "max": slab_max,
                      "offpeak_rate": offpeak_rate, "peak_rate": peak_rate})
        previous_max = slab_max
    return slabs


def tariff_menu():
    while True:
        tariff = load_tariff()
        utils.print_title("CHARGING TARIFF")
        for line in tariff.describe():
            print(line)
        print()
        print("1. Enter new slabs and rates")
        print("2. Change the fixed monthly charge")
        print("3. Change the tax percentage")
        print("4. Change the peak hours")
        print("0. Back")
        choice = utils.get_int("Choose an option: ", 0, 4)
        if choice == 0:
            return
        if choice == 1:
            tariff.slabs = ask_for_slabs()
        elif choice == 2:
            tariff.fixed_charge = utils.get_float("New fixed monthly charge (Rs): ", 0, 100000)
        elif choice == 3:
            tariff.tax_percent = utils.get_float("New tax percentage: ", 0, 100)
        elif choice == 4:
            start = utils.get_int("Peak start hour (0-23): ", 0, 23)
            end = utils.get_int("Peak end hour (0-23): ", 0, 23)
            if start == end:
                print("The start and end hour cannot be the same.")
                continue
            tariff.peak_start = start
            tariff.peak_end = end
        if storage.save_tariff_rows(tariff.to_rows()):
            storage.log_event("INFO", "Tariff changed")
            print("Tariff saved.")


# admin: logs, bills, alerts, report


def view_user_log(users):
    utils.print_title("CHARGING LOG")
    user = choose_user(users, "User ID: ")
    if user is None:
        return
    month = current_month()
    rows = storage.load_charging_log(user.user_id, month)
    if len(rows) == 0:
        print("No charging log for", user.user_id, "in", month)
        return
    print("Charging log for", user.name, "-", month)
    print_log_table(rows)


def view_user_bill(users):
    utils.print_title("VIEW BILL")
    user = choose_user(users, "User ID: ")
    if user is None:
        return
    month = current_month()
    rows = storage.load_charging_log(user.user_id, month)
    if len(rows) == 0:
        print("No charging data for", user.user_id, "in", month)
        return
    bill = BillingEngine(load_tariff()).generate_bill(user, rows, month)
    previous = storage.load_bill(user.user_id, utils.previous_month(month))
    print_receipt(bill, user.name, previous)


def view_alerts():
    month = current_month()
    utils.print_title("ALERTS - " + month)
    count = 0
    for alert in storage.load_alerts():
        if alert["date"].startswith(month):
            print(alert["date"] + "  " + alert["user_id"].ljust(6) + alert["vehicle_name"][0:17].ljust(18)
                  + alert["alert_type"].ljust(13) + alert["message"])
            count += 1
    if count == 0:
        print("No alerts in", month)
    else:
        print("Total alerts:", count)


def show_consolidated_report(users):
    month = current_month()
    engine = BillingEngine(load_tariff())
    bills = []
    for user_id in sorted(users):
        user = users[user_id]
        if user.is_admin():
            continue
        rows = storage.load_charging_log(user_id, month)
        if len(rows) > 0:
            bills.append(engine.generate_bill(user, rows, month))
    if len(bills) == 0:
        print("No customer has charging data for", month)
        return
    report = consolidated_report(bills)
    print_consolidated_report(report, users, month)
    storage.log_event("INFO", "Consolidated report viewed for " + month)


# admin: backups and settings


def backup_menu():
    try:
        name = storage.backup_data()
        print("Backup saved in backups/" + name)
    except OSError as error:
        print("Could not make the backup:", error)
        storage.log_event("ERROR", "Backup failed: " + str(error))


def restore_menu(users):
    utils.print_title("RESTORE BACKUP")
    backups = storage.list_backups()
    if len(backups) == 0:
        print("There are no backups yet.")
        return
    number = 1
    for name in backups:
        print(str(number) + ". " + name)
        number += 1
    choice = utils.get_int("Choose a backup (0 to cancel): ", 0, len(backups))
    if choice == 0:
        return
    if not utils.confirm("This will replace all current data. Continue?"):
        return
    try:
        restored = storage.restore_backup(backups[choice - 1])
    except OSError as error:
        print("Could not restore the backup:", error)
        storage.log_event("ERROR", "Restore failed: " + str(error))
        return
    if not restored:
        print("That backup is empty or damaged.")
        return
    # reload users into the same dict so the rest of the program sees it
    new_users = storage.load_users()
    users.clear()
    users.update(new_users)
    print("Backup restored.")


# bonus: change settings in config.json
def settings_menu():
    while True:
        settings = storage.load_config()
        utils.print_title("SETTINGS (config.json)")
        number = 1
        for item in EDITABLE_SETTINGS:
            print(str(number).rjust(2) + ". " + item[1].ljust(45) + str(settings[item[0]]))
            number += 1
        print(" 0. Back")
        choice = utils.get_int("Choose a setting to change: ", 0, len(EDITABLE_SETTINGS))
        if choice == 0:
            return
        item = EDITABLE_SETTINGS[choice - 1]
        value = utils.get_float("New value (" + str(item[2]) + " to " + str(item[3]) + "): ",
                                item[2], item[3])
        settings[item[0]] = value
        storage.save_config(settings)
        storage.log_event("INFO", "Setting changed: " + item[0] + " = " + str(value))
        print("Saved.")


def admin_menu(admin, users):
    while True:
        utils.print_title("ADMIN MENU - " + admin.name + " (" + current_month() + ")")
        print(" 1. View users")
        print(" 2. Add user")
        print(" 3. Edit user")
        print(" 4. Remove user")
        print(" 5. View / change tariff")
        print(" 6. View a user's charging log")
        print(" 7. View a user's bill")
        print(" 8. View alerts")
        print(" 9. Consolidated report")
        print("10. Backup data")
        print("11. Restore a backup")
        print("12. View / change settings")
        print("13. Change month")
        print(" 0. Logout")
        choice = utils.get_int("Choose an option: ", 0, 13)

        if choice == 0:
            storage.log_event("INFO", "Logout: " + admin.user_id)
            return
        if choice == 1:
            show_users(users)
        elif choice == 2:
            add_user(users)
        elif choice == 3:
            edit_user(users)
        elif choice == 4:
            remove_user(users, admin)
        elif choice == 5:
            tariff_menu()
        elif choice == 6:
            view_user_log(users)
        elif choice == 7:
            view_user_bill(users)
        elif choice == 8:
            view_alerts()
        elif choice == 9:
            show_consolidated_report(users)
        elif choice == 10:
            backup_menu()
        elif choice == 11:
            restore_menu(users)
        elif choice == 12:
            settings_menu()
        elif choice == 13:
            change_month()
        utils.pause()
