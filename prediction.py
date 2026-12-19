# prediction.py - next month's energy and bill (linear regression) and saving tips

import math

import storage
import utils
from billing import BillingEngine


MOVING_AVERAGE_DAYS = 7  # bonus model


# simple linear regression, y = slope * x + intercept
class LinearRegressionModel:

    def __init__(self):
        self.slope = 0
        self.intercept = 0

    # finds slope and intercept of the best line
    def fit(self, x_values, y_values):
        n = len(x_values)
        x_mean = sum(x_values) / n
        y_mean = sum(y_values) / n

        top = 0
        bottom = 0
        for i in range(n):
            top += (x_values[i] - x_mean) * (y_values[i] - y_mean)
            bottom += (x_values[i] - x_mean) ** 2

        if bottom == 0:
            self.slope = 0  # all x the same, flat line
        else:
            self.slope = top / bottom
        self.intercept = y_mean - self.slope * x_mean

    def predict(self, x):
        return self.slope * x + self.intercept

    def predict_many(self, x_values):
        results = []
        for x in x_values:
            results.append(self.predict(x))
        return results


# returns (r_squared, rmse)
def evaluate(actual, predicted):
    n = len(actual)
    mean = sum(actual) / n
    error_sum = 0
    spread_sum = 0
    for i in range(n):
        error_sum += (actual[i] - predicted[i]) ** 2
        spread_sum += (actual[i] - mean) ** 2

    if spread_sum == 0:
        if error_sum == 0:
            r_squared = 1.0
        else:
            r_squared = 0.0
    else:
        r_squared = 1 - error_sum / spread_sum
    rmse = math.sqrt(error_sum / n)
    return r_squared, rmse


# bonus: each day = average of the 7 days before it
def moving_average(values):
    results = []
    for i in range(MOVING_AVERAGE_DAYS, len(values)):
        total = 0
        for j in range(i - MOVING_AVERAGE_DAYS, i):
            total += values[j]
        results.append(total / MOVING_AVERAGE_DAYS)
    return results


# fits on this month's daily kWh and predicts next month
def predict_next_month(user, log_rows, tariff, month):
    daily = utils.sum_by_day(log_rows, "kwh_charged")
    days = sorted(daily.keys())
    if len(days) < 2:
        return None
    actual = []
    for day in days:
        actual.append(daily[day])

    # 1. fit the line and check it
    model = LinearRegressionModel()
    model.fit(days, actual)
    fitted = model.predict_many(days)
    r_squared, rmse = evaluate(actual, fitted)

    # 2. predict every day of next month
    new_month = utils.next_month(month)
    last_day = days[len(days) - 1]
    future_days = []
    predicted = []
    for i in range(1, utils.days_in_month(new_month) + 1):
        x = last_day + i
        value = model.predict(x)
        if value < 0:
            value = 0  # can't be negative
        future_days.append(x)
        predicted.append(value)
    predicted_total = sum(predicted)

    # 3. predicted bill, same peak share and km per kWh
    month_kwh = sum(actual)
    month_peak = 0
    month_km = 0
    for row in log_rows:
        month_peak += row["peak_kwh"]
        month_km += row["distance_km"]
    if month_kwh > 0:
        peak_share = month_peak / month_kwh
        km_per_kwh = month_km / month_kwh
    else:
        peak_share = 0
        km_per_kwh = 0
    engine = BillingEngine(tariff)
    predicted_bill = engine.bill_from_kwh(user.user_id, new_month, predicted_total,
                                          predicted_total * peak_share,
                                          predicted_total * km_per_kwh)

    # 4. budget warning
    shortfall = 0
    if user.monthly_budget > 0 and predicted_bill["total_payable"] > user.monthly_budget:
        shortfall = predicted_bill["total_payable"] - user.monthly_budget

    # 5. bonus: compare with 7-day moving average (RMSE)
    ma_days = []
    ma_values = []
    ma_rmse = None
    lr_rmse_same_days = None
    ma_daily_forecast = None
    better_model = "linear regression"
    if len(days) > MOVING_AVERAGE_DAYS:
        ma_values = moving_average(actual)
        ma_days = days[MOVING_AVERAGE_DAYS:]
        actual_same_days = actual[MOVING_AVERAGE_DAYS:]
        fitted_same_days = fitted[MOVING_AVERAGE_DAYS:]
        r2_unused, ma_rmse = evaluate(actual_same_days, ma_values)
        r2_unused, lr_rmse_same_days = evaluate(actual_same_days, fitted_same_days)
        if ma_rmse < lr_rmse_same_days:
            better_model = "7-day moving average"
        # forecast = average of the last 7 days
        last_week = actual[len(actual) - MOVING_AVERAGE_DAYS:]
        ma_daily_forecast = sum(last_week) / MOVING_AVERAGE_DAYS

    result = {
        "month": month,
        "next_month": new_month,
        "days": days,
        "actual": actual,
        "fitted": fitted,
        "slope": model.slope,
        "intercept": model.intercept,
        "r_squared": r_squared,
        "rmse": rmse,
        "future_days": future_days,
        "predicted": predicted,
        "predicted_total_kwh": predicted_total,
        "predicted_bill": predicted_bill,
        "budget": user.monthly_budget,
        "shortfall": shortfall,
        "ma_days": ma_days,
        "ma_values": ma_values,
        "ma_rmse": ma_rmse,
        "lr_rmse_same_days": lr_rmse_same_days,
        "ma_daily_forecast": ma_daily_forecast,
        "better_model": better_model,
    }
    return result


# rows for the predictions csv, plus a TOTAL row
def prediction_rows(result):
    rows = []
    day_no = 1
    for value in result["predicted"]:
        rows.append({"day_no": day_no, "predicted_kwh": round(value, 2)})
        day_no += 1
    rows.append({"day_no": "TOTAL", "predicted_kwh": round(result["predicted_total_kwh"], 2)})
    return rows


def print_prediction(result):
    utils.print_title("PREDICTION FOR " + result["next_month"] + " (based on " + result["month"] + ")")
    print("Regression line: kWh per day = " + str(round(result["slope"], 4)) + " x day + "
          + str(round(result["intercept"], 2)))
    print("R squared:", round(result["r_squared"], 3))
    print("  (1 means the line fits the data perfectly, 0 means it explains none of the ups and downs)")
    print("RMSE:", round(result["rmse"], 2), "kWh per day")
    print("  (on a typical day the line is off by about this much)")
    print()
    print("Predicted energy for", result["next_month"] + ":", round(result["predicted_total_kwh"], 1), "kWh")
    print("Predicted bill:", utils.money(result["predicted_bill"]["total_payable"]))
    if result["budget"] > 0:
        print("Your monthly budget:", utils.money(result["budget"]))
        if result["shortfall"] > 0:
            print("WARNING: the predicted bill is over your budget by", utils.money(result["shortfall"]))
        else:
            print("Good news: the predicted bill is within your budget.")

    if result["ma_rmse"] is not None:
        print()
        print("Bonus - model comparison (days", result["ma_days"][0], "to", str(result["ma_days"][len(result["ma_days"]) - 1]) + "):")
        print("  Linear regression RMSE:   ", round(result["lr_rmse_same_days"], 2), "kWh per day")
        print("  7-day moving average RMSE:", round(result["ma_rmse"], 2), "kWh per day")
        print("  Better model (lower RMSE):", result["better_model"])
        print("  Moving average forecast:", round(result["ma_daily_forecast"], 2), "kWh per day")


        # how much less the bill would be with different kWh
def bill_saving(engine, bill, new_total_kwh, new_peak_kwh):
    new_bill = engine.bill_from_kwh(bill["user_id"], bill["month"], new_total_kwh,
                                    new_peak_kwh, bill["total_km"])
    return bill["total_payable"] - new_bill["total_payable"]


# rule-based saving tips
def recommendations(user, log_rows, tariff, month):
    tips = []
    settings = storage.load_config()
    engine = BillingEngine(tariff)
    bill = engine.generate_bill(user, log_rows, month)
    total_kwh = bill["total_kwh"]
    if total_kwh == 0:
        tips.append("There was no charging this month, so there is nothing to save.")
        return tips

    # 1. top two vehicles using 10 % / 20 % less
    totals = utils.sum_by_vehicle(log_rows, "kwh_charged")
    pairs = []
    for name in totals:
        pairs.append([totals[name], name])
    pairs.sort(reverse=True)
    count = 0
    for pair in pairs:
        if count == 2:
            break
        vehicle_kwh = pair[0]
        name = pair[1]
        savings = []
        for percent in [10, 20]:
            less_kwh = vehicle_kwh * percent / 100
            new_total = total_kwh - less_kwh
            new_peak = bill["peak_kwh"] * new_total / total_kwh
            savings.append(bill_saving(engine, bill, new_total, new_peak))
        tips.append(name + " charged " + str(round(vehicle_kwh, 1)) + " kWh this month. "
                    + "Driving 10 % less, or eco-driving to use 10 % less energy, saves about "
                    + utils.money(savings[0]) + " a month (20 % saves about " + utils.money(savings[1]) + ").")
        count += 1

    # 2. move peak charging to off-peak
    peak_sessions = 0
    for row in log_rows:
        if row["kwh_charged"] > 0 and tariff.is_peak(row["start_hour"]):
            peak_sessions += 1
    if bill["peak_kwh"] > 0:
        saving = bill_saving(engine, bill, total_kwh, 0)
        tips.append(str(peak_sessions) + " charging sessions started in peak hours ("
                    + str(tariff.peak_start) + ":00-" + str(tariff.peak_end) + ":00). "
                    + "Scheduling all charging overnight would move " + str(round(bill["peak_kwh"], 1))
                    + " kWh to off-peak and save about " + utils.money(saving) + " a month.")
    else:
        tips.append("All your charging is already in off-peak hours. Well done!")

    # 3. compare with petrol
    litres = bill["total_km"] / settings["petrol_km_per_litre"]
    petrol_cost = litres * settings["petrol_price_per_litre"]
    petrol_co2 = litres * settings["petrol_co2_per_litre"]
    ev_co2 = total_kwh * settings["grid_co2_per_kwh"]
    money_saved = petrol_cost - bill["total_payable"]
    co2_saved = petrol_co2 - ev_co2
    tips.append("A petrol vehicle (" + str(settings["petrol_km_per_litre"]) + " km per litre) would need "
                + str(round(litres, 1)) + " litres for " + str(round(bill["total_km"], 1)) + " km, costing about "
                + utils.money(petrol_cost) + " and producing " + str(round(petrol_co2, 1)) + " kg of CO2.")
    if money_saved >= 0:
        tips.append("Compared with petrol, your EVs saved about " + utils.money(money_saved)
                    + " and " + str(round(co2_saved, 1)) + " kg of CO2 this month.")
    else:
        tips.append("Your EV charging cost " + utils.money(-money_saved) + " more than petrol this month, but saved "
                    + str(round(co2_saved, 1)) + " kg of CO2.")
    return tips
