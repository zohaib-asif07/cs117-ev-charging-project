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


# chart 4: vehicles by kWh this month
def plot_top_vehicles(user_id, log_rows):
    totals = utils.sum_by_vehicle(log_rows, "kwh_charged")
    pairs = []
    for name in totals:
        pairs.append([totals[name], name])
    pairs.sort()  # biggest bar ends up on top

    names = []
    values = []
    for pair in pairs:
        values.append(pair[0])
        names.append(pair[1])

    plt.figure(figsize=(9, 5))
    plt.barh(names, values, color="mediumpurple", label="Energy charged this month")
    plt.title("Top energy-consuming vehicles")
    plt.xlabel("Energy charged this month (kWh)")
    plt.ylabel("Vehicle")
    plt.legend()
    save_and_show(user_id, "top_vehicles")


# chart 5: heatmap of battery % (vehicles x days)
def plot_soc_heatmap(user_id, log_rows):
    vehicles = []
    days = []
    for row in log_rows:
        if row["vehicle_name"] not in vehicles:
            vehicles.append(row["vehicle_name"])
        if row["day_no"] not in days:
            days.append(row["day_no"])
    days.sort()

    # one row per vehicle, one column per day
    grid = []
    for vehicle in vehicles:
        grid_row = []
        for day in days:
            grid_row.append(np.nan)
        grid.append(grid_row)
    for row in log_rows:
        r = vehicles.index(row["vehicle_name"])
        c = days.index(row["day_no"])
        grid[r][c] = row["soc_end"]

    plt.figure(figsize=(13, 2 + len(vehicles) * 0.8))
    sns.heatmap(grid, xticklabels=days, yticklabels=vehicles, cmap="RdYlGn",
                vmin=0, vmax=100, linewidths=0.5,
                cbar_kws={"label": "Battery after driving (%)"})
    plt.title("Battery level after driving (low days are red)")
    plt.xlabel("Day of the month")
    plt.ylabel("Vehicle")
    save_and_show(user_id, "soc_heatmap")


# chart 6: weekly cost with the weekly budget line
def plot_weekly_cost(user_id, log_rows, bill, monthly_budget):
    weekly_kwh = utils.sum_by_week(log_rows, "kwh_charged")
    # average cost of 1 kWh this month
    if bill["total_kwh"] > 0:
        cost_per_kwh = bill["total_payable"] / bill["total_kwh"]
    else:
        cost_per_kwh = 0

    last_day = 0
    for row in log_rows:
        if row["day_no"] > last_day:
            last_day = row["day_no"]

    labels = []
    costs = []
    for week in sorted(weekly_kwh.keys()):
        first = (week - 1) * 7 + 1
        last = min(week * 7, last_day)
        labels.append("Week " + str(week) + "\n(days " + str(first) + "-" + str(last) + ")")
        costs.append(weekly_kwh[week] * cost_per_kwh)

    plt.figure(figsize=(9, 5))
    plt.bar(labels, costs, color="steelblue", label="Charging cost")
    highest = max(costs)
    if monthly_budget > 0:
        weekly_budget = monthly_budget / 4.3  # ~4.3 weeks in a month
        plt.axhline(weekly_budget, color="red", linestyle="--",
                    label="Weekly budget (Rs " + str(round(weekly_budget)) + ")")
        if weekly_budget > highest:
            highest = weekly_budget
    if highest == 0:
        highest = 1  # no charging at all
    plt.ylim(0, highest * 1.25)  # room for the legend
    plt.title("Weekly charging cost vs budget")
    plt.xlabel("Week of the month")
    plt.ylabel("Cost (Rs)")
    plt.legend()
    save_and_show(user_id, "weekly_cost")


# chart 7: kWh share by vehicle category
def plot_category_share(user_id, log_rows, user):
    totals = {}
    for row in log_rows:
        name = row["vehicle_name"]
        if name in user.vehicles:
            category = user.vehicles[name].category
        else:
            category = "Removed vehicle"
        if category not in totals:
            totals[category] = 0
        totals[category] += row["kwh_charged"]

    labels = []
    values = []
    for category in totals:
        if totals[category] > 0:
            labels.append(category)
            values.append(totals[category])
    if len(values) == 0:
        print("  No charging energy to show.")
        return

    plt.figure(figsize=(7, 7))
    plt.pie(values, labels=labels, autopct="%1.1f%%", startangle=90,
            wedgeprops={"width": 0.45})  # donut chart
    plt.title("Share of charging energy by vehicle category")
    plt.legend(labels, title="Category", loc="center")
    save_and_show(user_id, "category_share")


# chart 8: actual, regression line and next month's prediction
def plot_prediction(user_id, result):
    plt.figure(figsize=(12, 5))
    plt.plot(result["days"], result["actual"], marker="o", color="steelblue",
             label="Actual (" + result["month"] + ")")
    plt.plot(result["days"], result["fitted"], linestyle="--", color="black",
             label="Regression line")
    plt.plot(result["future_days"], result["predicted"], linestyle="--", marker=".",
             color="darkorange", label="Predicted (" + result["next_month"] + ")")
    if len(result["ma_days"]) > 0:
        plt.plot(result["ma_days"], result["ma_values"], color="seagreen",
                 label="7-day moving average")
    plt.axvline(result["days"][len(result["days"]) - 1] + 0.5, color="grey", linestyle=":")
    plt.title("Current month vs predicted next month")
    plt.xlabel("Day number (next month continues after this month)")
    plt.ylabel("Energy charged (kWh per day)")
    plt.legend()
    save_and_show(user_id, "prediction")
