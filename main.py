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
        password = getpass.getpass("Password (hidden): ", echo_char="*")
        if password == "":
            print("Password cannot be empty.")
            continue
        again = getpass.getpass("Type the password again: ", echo_char="*")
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
        password = getpass.getpass("Password (hidden): ", echo_char="*")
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


# customer: vehicles


def show_vehicles(user):
    utils.print_title("MY VEHICLES")
    if len(user.vehicles) == 0:
        print("You have no vehicles yet. Choose option 2 to add one.")
        return
    print("Name".ljust(20) + "Category".ljust(11) + "Battery".rjust(9) + "Wh/km".rjust(8)
          + "Charger".rjust(9) + "Range".rjust(9) + "  Route")
    utils.print_line()
    for name in user.vehicles:
        vehicle = user.vehicles[name]
        # unpack the spec tuple
        vehicle_name, battery, efficiency, charger = vehicle.spec()
        route = "-"
        if vehicle.fixed_route:
            route = "fixed " + str(vehicle.route_km) + " km"
        print(vehicle_name[0:19].ljust(20) + vehicle.category.ljust(11)
              + (str(battery) + " kWh").rjust(9) + str(efficiency).rjust(8)
              + (str(charger) + " kW").rjust(9) + (str(round(vehicle.range_km(), 1)) + " km").rjust(9)
              + "  " + route)


def add_vehicle(user, users):
    utils.print_title("ADD VEHICLE")
    name = utils.get_text("Vehicle name: ")
    if name in user.vehicle_names():
        print("You already have a vehicle called", name)
        return

    categories = sorted(Vehicle.CATEGORIES)
    number = 1
    for category in categories:
        print(str(number) + ". " + category)
        number += 1
    category = categories[utils.get_int("Choose the category: ", 1, len(categories)) - 1]

    battery = utils.get_float("Battery capacity (1-500 kWh): ", 1, 500)
    efficiency = utils.get_float("Energy use (20-2000 Wh per km): ", 20, 2000)
    charger = utils.get_float("Charger power (1-350 kW, e.g. 3.3 home socket, 7.4 wall box): ", 1, 350)
    fixed_route = utils.confirm("Does it drive the same fixed route every day?")
    route_km = 0
    if fixed_route:
        print("Full-battery range:", round(battery * 1000 / efficiency, 1), "km")
        route_km = utils.get_float("Daily route distance (km): ", 1, 100000)

    try:
        vehicle = Vehicle(name, category, battery, efficiency, charger, fixed_route, route_km)
        user.add_vehicle(vehicle)
    except (InvalidVehicleError, DuplicateVehicleError) as error:
        print("Could not add the vehicle:", error)
        return
    storage.save_users(users)
    storage.log_event("INFO", "Vehicle added for " + user.user_id + ": " + vehicle.name)
    print("Added:", vehicle)


def remove_vehicle(user, users):
    show_vehicles(user)
    if len(user.vehicles) == 0:
        return
    name = utils.get_text("Name of the vehicle to remove: ")
    try:
        vehicle = user.get_vehicle(name)
        if not utils.confirm("Remove " + vehicle.name + "?"):
            return
        user.remove_vehicle(name)
    except VehicleNotFoundError as error:
        print(error)
        return
    storage.save_users(users)
    storage.log_event("INFO", "Vehicle removed for " + user.user_id + ": " + name)
    print("Vehicle removed.")


def set_budget_and_target(user, users):
    utils.print_title("BUDGET AND TARGET CHARGE")
    print("Current budget:", utils.money(user.monthly_budget))
    print("Current target charge level:", user.target_soc, "%")
    user.monthly_budget = utils.get_float("New monthly budget in Rs (0 for no budget): ", 0, 10000000)
    user.target_soc = utils.get_int("New target charge level (20-100 %): ", 20, 100)
    storage.save_users(users)
    storage.log_event("INFO", "Budget and target changed for " + user.user_id)
    print("Saved.")


# customer: simulation


def choose_season():
    print("Season: 1. Normal   2. Summer (+AC use)   3. Winter (+heating)")
    return SEASONS[utils.get_int("Choose the season: ", 1, 3) - 1]


# asks before replacing this month's data
def ok_to_replace(user, month):
    if len(storage.load_charging_log(user.user_id, month)) == 0:
        return True
    return utils.confirm("You already have data for " + month + ". Replace it?")


# saves log and alerts, prints a summary
def save_and_show_simulation(user, month, log_rows, alerts):
    storage.save_charging_log(user.user_id, month, log_rows)
    storage.save_alerts(user.user_id, month, alerts)
    storage.log_event("INFO", "Simulation saved for " + user.user_id + " " + month
                      + " (" + str(len(log_rows)) + " rows)")

    total_km = 0
    total_kwh = 0
    peak_kwh = 0
    for row in log_rows:
        total_km += row["distance_km"]
        total_kwh += row["kwh_charged"]
        peak_kwh += row["peak_kwh"]
    print()
    print("Simulation finished and saved.")
    print("Log rows:", len(log_rows))
    print("Total distance:", round(total_km, 1), "km")
    print("Energy charged:", round(total_kwh, 1), "kWh (peak", round(peak_kwh, 1),
          "kWh, off-peak", round(total_kwh - peak_kwh, 1), "kWh)")

    # set so each date counts once
    alert_days = set()
    for alert in alerts:
        alert_days.add(alert["date"])
    print("Alerts:", len(alerts), "on", len(alert_days), "different days")
    shown = 0
    for alert in alerts:
        if shown == 10:
            print("  ... and", len(alerts) - 10, "more (see View alerts or data/alerts.csv)")
            break
        print("  [" + alert["alert_type"] + "] " + alert["date"] + " " + alert["vehicle_name"]
              + ": " + alert["message"])
        shown += 1


# random trips for the whole month
def simulate_month(user):
    utils.print_title("SIMULATE MONTH")
    if len(user.vehicles) == 0:
        print("Add a vehicle first (option 2).")
        return
    month = current_month()
    if not ok_to_replace(user, month):
        return
    season = choose_season()
    days = utils.days_in_month(month)
    simulator = EVSimulator(user, load_tariff(), season)
    log_rows, alerts = simulator.run(days, month + "-01")
    save_and_show_simulation(user, month, log_rows, alerts)


# user types in trips and start hours
def manual_entry(user):
    utils.print_title("ENTER TRIPS MANUALLY")
    if len(user.vehicles) == 0:
        print("Add a vehicle first (option 2).")
        return
    month = current_month()
    if not ok_to_replace(user, month):
        return
    max_days = utils.days_in_month(month)
    days = utils.get_int("How many days do you want to enter (1-" + str(max_days) + ")? ", 1, max_days)

    trips = []
    for day_no in range(1, days + 1):
        print("Day", day_no)
        for name in user.vehicles:
            distance = utils.get_float("  " + name + " - distance driven (km): ", 0, 2000)
            start_hour = utils.get_int("  " + name + " - charging start hour (0-23): ", 0, 23)
            trips.append({"day_no": day_no, "vehicle_name": name,
                          "distance_km": distance, "start_hour": start_hour})

    season = choose_season()
    simulator = EVSimulator(user, load_tariff(), season)
    try:
        log_rows, alerts = simulator.run_manual(trips, month + "-01")
    except (InvalidTripError, VehicleNotFoundError) as error:
        print("Could not use these trips:", error)
        storage.log_event("ERROR", "Manual entry failed for " + user.user_id + ": " + str(error))
        return
    save_and_show_simulation(user, month, log_rows, alerts)


# customer: bill, charts, prediction


def load_month_log(user):
    month = current_month()
    rows = storage.load_charging_log(user.user_id, month)
    if len(rows) == 0:
        print("No charging data for", month + ". Run a simulation first (option 5 or 6).")
    return rows


# totals per vehicle, week and day
def show_consumption_report(user, rows, month):
    utils.print_title("CONSUMPTION REPORT - " + month)
    km_by_vehicle = utils.sum_by_vehicle(rows, "distance_km")
    kwh_by_vehicle = utils.sum_by_vehicle(rows, "kwh_charged")
    print("Vehicle".ljust(20) + "Distance (km)".rjust(15) + "Charged (kWh)".rjust(15)
          + "Charging (h)".rjust(14))
    utils.print_line()
    for name in kwh_by_vehicle:
        hours = "-"
        if name in user.vehicles:
            # charging time = kWh / charger kW
            hours = str(round(kwh_by_vehicle[name] / user.vehicles[name].charger_kw, 1))
        print(name[0:19].ljust(20) + str(round(km_by_vehicle[name], 1)).rjust(15)
              + str(round(kwh_by_vehicle[name], 1)).rjust(15) + hours.rjust(14))

    print()
    weekly = utils.sum_by_week(rows, "kwh_charged")
    for week in sorted(weekly.keys()):
        print("Week", week, "energy charged:", round(weekly[week], 1), "kWh")

    daily = utils.sum_by_day(rows, "kwh_charged")
    total = 0
    for day in daily:
        total += daily[day]
    top_day = busiest_day(rows)
    print("Average per day:", round(total / len(daily), 1), "kWh")
    print("Busiest day: day", top_day, "with", round(daily[top_day], 1), "kWh")


# consumption report + bill, then saves the bill
def view_bill(user):
    rows = load_month_log(user)
    if len(rows) == 0:
        return
    month = current_month()
    show_consumption_report(user, rows, month)

    bill = BillingEngine(load_tariff()).generate_bill(user, rows, month)
    previous = storage.load_bill(user.user_id, utils.previous_month(month))
    print()
    print_receipt(bill, user.name, previous)

    storage.save_bill(bill)
    storage.save_receipt_text(user.user_id, month, make_receipt_lines(bill, user.name, previous))
    print("Bill saved in data/bills/ as a CSV file and a text receipt.")
    if user.monthly_budget > 0 and bill["total_payable"] > user.monthly_budget:
        print("WARNING: this bill is", utils.money(bill["total_payable"] - user.monthly_budget),
              "over your monthly budget of", utils.money(user.monthly_budget))
    storage.log_event("INFO", "Bill generated for " + user.user_id + " " + month)


# day with the most kWh (for chart 1)
def busiest_day(rows):
    daily = utils.sum_by_day(rows, "kwh_charged")
    best = 0
    for day in daily:
        if best == 0 or daily[day] > daily[best]:
            best = day
    return best


def charts_menu(user):
    rows = load_month_log(user)
    if len(rows) == 0:
        return
    month = current_month()
    tariff = load_tariff()
    last_day = rows[len(rows) - 1]["day_no"]
    while True:
        utils.print_title("CHARTS - " + month)
        print("1. Daily charging energy per vehicle")
        print("2. Total charging energy over the month")
        print("3. Peak vs off-peak charging")
        print("4. Top energy-consuming vehicles")
        print("5. Battery level heatmap")
        print("6. Weekly charging cost vs budget")
        print("7. Charging share by vehicle category")
        print("8. Current vs predicted month")
        print("9. Show all charts")
        print("0. Back")
        print("(Close the chart window to come back to this menu.)")
        choice = utils.get_int("Choose a chart: ", 0, 9)
        if choice == 0:
            return

        if choice == 1:
            day = utils.get_int("Which day (1-" + str(last_day) + ")? ", 1, last_day)
            visualization.plot_daily(user.user_id, rows, day)
        if choice == 9:
            visualization.plot_daily(user.user_id, rows, busiest_day(rows))
        if choice == 2 or choice == 9:
            visualization.plot_monthly_trend(user.user_id, rows)
        if choice == 3 or choice == 9:
            visualization.plot_peak_offpeak(user.user_id, rows)
        if choice == 4 or choice == 9:
            visualization.plot_top_vehicles(user.user_id, rows)
        if choice == 5 or choice == 9:
            visualization.plot_soc_heatmap(user.user_id, rows)
        if choice == 6 or choice == 9:
            bill = BillingEngine(tariff).generate_bill(user, rows, month)
            visualization.plot_weekly_cost(user.user_id, rows, bill, user.monthly_budget)
        if choice == 7 or choice == 9:
            visualization.plot_category_share(user.user_id, rows, user)
        if choice == 8 or choice == 9:
            result = prediction.predict_next_month(user, rows, tariff, month)
            if result is None:
                print("Not enough data for a prediction (at least 2 days are needed).")
            else:
                visualization.plot_prediction(user.user_id, result)
        storage.log_event("INFO", "Charts made for " + user.user_id + " " + month)


def prediction_menu(user):
    rows = load_month_log(user)
    if len(rows) == 0:
        return
    month = current_month()
    result = prediction.predict_next_month(user, rows, load_tariff(), month)
    if result is None:
        print("Not enough data for a prediction (at least 2 days are needed).")
        return
    prediction.print_prediction(result)
    path = storage.save_prediction(user.user_id, result["next_month"], prediction.prediction_rows(result))
    if path is not None:
        print("Daily forecast saved in", path)
    storage.log_event("INFO", "Prediction made for " + user.user_id + " " + result["next_month"])
    if utils.confirm("Show the prediction chart?"):
        visualization.plot_prediction(user.user_id, result)


def recommendations_menu(user):
    rows = load_month_log(user)
    if len(rows) == 0:
        return
    month = current_month()
    utils.print_title("SAVING RECOMMENDATIONS - " + month)
    tips = prediction.recommendations(user, rows, load_tariff(), month)
    number = 1
    for tip in tips:
        print(str(number) + ". " + tip)
        print()
        number += 1


# copies this month's log and bill to exports/
def export_menu(user):
    rows = load_month_log(user)
    if len(rows) == 0:
        return
    month = current_month()
    bill = BillingEngine(load_tariff()).generate_bill(user, rows, month)
    previous = storage.load_bill(user.user_id, utils.previous_month(month))
    storage.save_bill(bill)
    storage.save_receipt_text(user.user_id, month, make_receipt_lines(bill, user.name, previous))
    paths = storage.export_user_files(user.user_id, month)
    print("Files exported:")
    for path in paths:
        print("  " + os.path.abspath(path))


def user_menu(user, users):
    while True:
        utils.print_title("CUSTOMER MENU - " + user.name + " (" + current_month() + ")")
        print(" 1. View my vehicles")
        print(" 2. Add a vehicle")
        print(" 3. Remove a vehicle")
        print(" 4. Set budget and target charge")
        print(" 5. Simulate the month (automatic)")
        print(" 6. Enter trips manually")
        print(" 7. View bill and consumption report")
        print(" 8. Charts")
        print(" 9. Next-month prediction")
        print("10. Saving recommendations")
        print("11. Export my log and bill (CSV)")
        print("12. Change month")
        print(" 0. Logout")
        choice = utils.get_int("Choose an option: ", 0, 12)

        if choice == 0:
            storage.log_event("INFO", "Logout: " + user.user_id)
            return
        if choice == 1:
            show_vehicles(user)
        elif choice == 2:
            add_vehicle(user, users)
        elif choice == 3:
            remove_vehicle(user, users)
        elif choice == 4:
            set_budget_and_target(user, users)
        elif choice == 5:
            simulate_month(user)
        elif choice == 6:
            manual_entry(user)
        elif choice == 7:
            view_bill(user)
        elif choice == 8:
            charts_menu(user)
        elif choice == 9:
            prediction_menu(user)
        elif choice == 10:
            recommendations_menu(user)
        elif choice == 11:
            export_menu(user)
        elif choice == 12:
            change_month(user)
        utils.pause()


# start


def main():
    # run from the project folder so data/ paths work
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    storage.ensure_files()
    users = storage.load_users()
    storage.log_event("INFO", "Program started")
    utils.print_title("SMART EV CHARGING, BILLING AND DEMAND PREDICTION SYSTEM")

    while True:
        print()
        print("1. Login")
        print("2. Exit")
        choice = utils.get_int("Choose an option: ", 1, 2)
        if choice == 2:
            break
        user = login(users)
        if user is None:
            print("Too many wrong tries. The program will now close.")
            storage.log_event("WARNING", "Program closed after 3 failed logins")
            break
        if user.is_admin():
            admin_menu(user, users)
        else:
            user_menu(user, users)

    storage.log_event("INFO", "Program closed")
    print("Goodbye!")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
        print("Program stopped. Goodbye!")
        storage.log_event("INFO", "Program stopped with Ctrl+C")
    except Exception as error:
        # unexpected error, save details in the log
        print("An unexpected error happened:", error)
        print("The details were saved in system_log.txt")
        storage.log_event("ERROR", "Unexpected error: " + traceback.format_exc())
