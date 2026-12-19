# visualization.py - the 8 charts (matplotlib and seaborn)

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

import storage
import utils

sns.set_theme(style="whitegrid")


# saves the chart in plots/ then shows it
def save_and_show(user_id, chart_name):
    path = storage.plot_path(user_id, chart_name)
    plt.tight_layout()
    plt.savefig(path)
    print("  Chart saved:", path)
    plt.show()
    plt.close()


# chart 1: kWh per vehicle on one day
def plot_daily(user_id, log_rows, day_no):
    names = []
    values = []
    for row in log_rows:
        if row["day_no"] == day_no:
            names.append(row["vehicle_name"])
            values.append(row["kwh_charged"])
    if len(names) == 0:
        print("  No data for day", day_no)
        return

    plt.figure(figsize=(8, 5))
    plt.bar(names, values, color="steelblue", label="Energy charged")
    plt.title("Charging energy per vehicle on day " + str(day_no))
    plt.xlabel("Vehicle")
    plt.ylabel("Energy charged (kWh)")
    plt.legend()
    save_and_show(user_id, "daily_day" + str(day_no))


# chart 2: total kWh each day
def plot_monthly_trend(user_id, log_rows):
    totals = utils.sum_by_day(log_rows, "kwh_charged")
    days = sorted(totals.keys())
    values = []
    for day in days:
        values.append(totals[day])

    plt.figure(figsize=(10, 5))
    plt.plot(days, values, marker="o", color="darkorange", label="Total energy charged")
    plt.title("Total charging energy per day")
    plt.xlabel("Day of the month")
    plt.ylabel("Energy charged (kWh)")
    plt.legend()
    save_and_show(user_id, "monthly_trend")
    

# chart 3: stacked peak / off-peak per day
def plot_peak_offpeak(user_id, log_rows):
    peak_totals = utils.sum_by_day(log_rows, "peak_kwh")
    offpeak_totals = utils.sum_by_day(log_rows, "offpeak_kwh")
    days = sorted(peak_totals.keys())
    peak_values = []
    offpeak_values = []
    for day in days:
        peak_values.append(peak_totals[day])
        offpeak_values.append(offpeak_totals[day])

    plt.figure(figsize=(10, 5))
    plt.bar(days, offpeak_values, color="seagreen", label="Off-peak")
    plt.bar(days, peak_values, bottom=offpeak_values, color="tomato", label="Peak")
    highest = 0
    for i in range(len(days)):
        if peak_values[i] + offpeak_values[i] > highest:
            highest = peak_values[i] + offpeak_values[i]
    if highest == 0:
        highest = 1  # no charging at all
    plt.ylim(0, highest * 1.25)  # room for the legend
    plt.title("Peak vs off-peak charging per day")
    plt.xlabel("Day of the month")
    plt.ylabel("Energy charged (kWh)")
    plt.legend(loc="upper right")
    save_and_show(user_id, "peak_offpeak")
