# utils.py - input functions and small helpers

import calendar
import math


# input functions


# asks for a whole number, keeps asking until it's in range
def get_int(prompt, min_value, max_value):
    while True:
        text = input(prompt).strip()
        try:
            number = int(text)
        except ValueError:
            print("  Invalid input. Please enter a whole number.")
            continue
        if number < min_value or number > max_value:
            print("  Please enter a number from", min_value, "to", max_value)
            continue
        return number


# asks for a decimal number (e.g. 7.4), keeps asking until it's in range
def get_float(prompt, min_value, max_value):
    while True:
        text = input(prompt).strip()
        try:
            number = float(text)
        except ValueError:
            print("  Invalid input. Please enter a number, for example 7.4")
            continue
        if math.isnan(number):
            print("  Invalid input. Please enter a number, for example 7.4")
            continue
        if number < min_value or number > max_value:
            print("  Please enter a number from", min_value, "to", max_value)
            continue
        return number


# asks for text, doesn't accept empty
def get_text(prompt):
    while True:
        text = input(prompt).strip()
        if text == "":
            print("  This cannot be empty. Please try again.")
            continue
        return text


# yes/no question, returns True or False
def confirm(prompt):
    while True:
        answer = input(prompt + " (y/n): ").strip().lower()
        if answer == "y" or answer == "yes":
            return True
        if answer == "n" or answer == "no":
            return False
        print("  Please type y or n.")


# asks for a month like 2026-11, keeps asking until the format is right
def get_month(prompt):
    while True:
        text = input(prompt).strip()
        if is_valid_month(text):
            return text
        print("  Please use the format YYYY-MM, for example 2026-11.")


# waits for Enter so the user can read the screen before the menu comes back
def pause():
    input("\nPress Enter to continue...")


# month and date helpers


# checks if text looks like 2026-11 (right length, dash, month 1-12)
def is_valid_month(text):
    if len(text) != 7 or text[4] != "-":
        return False
    year = text[0:4]
    month = text[5:7]
    if not year.isdigit() or not month.isdigit():
        return False
    if int(month) < 1 or int(month) > 12:
        return False
    if int(year) < 2000 or int(year) > 2100:
        return False
    return True


# number of days in a month, e.g. 2026-02 gives 28
def days_in_month(month):
    year = int(month[0:4])
    month_number = int(month[5:7])
    # monthrange gives (first weekday, number of days), we only need the days
    return calendar.monthrange(year, month_number)[1]


# month before, e.g. 2026-01 gives 2025-12
def previous_month(month):
    year = int(month[0:4])
    month_number = int(month[5:7]) - 1
    if month_number == 0:  # went back past January
        month_number = 12
        year = year - 1
    # zfill(2) turns 1 into 01
    return str(year) + "-" + str(month_number).zfill(2)


# month after, e.g. 2026-12 gives 2027-01
def next_month(month):
    year = int(month[0:4])
    month_number = int(month[5:7]) + 1
    if month_number == 13:  # went past December
        month_number = 1
        year = year + 1
    return str(year) + "-" + str(month_number).zfill(2)


# totals from the charging log


# adds up one column for each vehicle, e.g. total kWh per vehicle
def sum_by_vehicle(log_rows, column):
    totals = {}
    for row in log_rows:
        name = row["vehicle_name"]
        if name not in totals:  # first time we see this vehicle
            totals[name] = 0
        totals[name] += row[column]
    return totals


# adds up one column for each day
def sum_by_day(log_rows, column):
    totals = {}
    for row in log_rows:
        day = row["day_no"]
        if day not in totals:
            totals[day] = 0
        totals[day] += row[column]
    return totals


# adds up one column for each week
def sum_by_week(log_rows, column):
    totals = {}
    for row in log_rows:
        # e.g. day 10: (10 - 1) // 7 + 1 = 2, so week 2
        week = (row["day_no"] - 1) // 7 + 1
        if week not in totals:
            totals[week] = 0
        totals[week] += row[column]
    return totals


# other helpers


# makes the next free user ID, e.g. U004 if U001 to U003 already exist
def next_user_id(users):
    biggest = 0
    for user_id in users:
        number_text = user_id[1:]  # "U003" -> "003"
        if user_id.startswith("U") and number_text.isdigit():
            if int(number_text) > biggest:
                biggest = int(number_text)
    # zfill(3) turns 4 into 004
    return "U" + str(biggest + 1).zfill(3)


# shows money nicely, e.g. 15093.4 -> Rs 15093.4
def money(amount):
    return "Rs " + str(round(amount, 2))


# prints a heading between two lines of =
def print_title(title):
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


# prints a separator line
def print_line():
    print("-" * 60)
