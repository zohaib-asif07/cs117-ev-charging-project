# simulation.py - simulates daily trips and charging for a user's vehicles

import random
from datetime import date, timedelta

import storage
from models import ChargingSession


SEASONS = ["normal", "summer", "winter"]


# one alert row for alerts.csv
def make_alert(day_date, user_id, vehicle_name, alert_type, value, threshold, message):
    alert = {
        "date": day_date,
        "user_id": user_id,
        "vehicle_name": vehicle_name,
        "alert_type": alert_type,
        "value": value,
        "threshold": threshold,
        "message": message,
    }
    return alert


# checks one day and returns a list of alerts
def detect_alerts(day_date, user_id, vehicle_name, wanted_km, range_left_km,
                  soc_after, kwh_charged, settings):
    alerts = []

    if wanted_km > range_left_km:
        message = ("Trip of " + str(round(wanted_km, 1)) + " km is longer than the remaining range of "
                   + str(round(range_left_km, 1)) + " km, so it was cut short")
        alerts.append(make_alert(day_date, user_id, vehicle_name, "RANGE",
                                 round(wanted_km, 1), round(range_left_km, 1), message))

    if soc_after < settings["low_soc_limit"]:
        message = ("Battery dropped to " + str(round(soc_after, 1)) + " % (limit "
                   + str(settings["low_soc_limit"]) + " %)")
        alerts.append(make_alert(day_date, user_id, vehicle_name, "LOW_SOC",
                                 round(soc_after, 1), settings["low_soc_limit"], message))

    if kwh_charged > settings["daily_charge_limit_kwh"]:
        message = ("Charged " + str(round(kwh_charged, 2)) + " kWh in one day (limit "
                   + str(settings["daily_charge_limit_kwh"]) + " kWh)")
        alerts.append(make_alert(day_date, user_id, vehicle_name, "DAILY_LIMIT",
                                 round(kwh_charged, 2), settings["daily_charge_limit_kwh"], message))
    return alerts


# splits charging hour by hour into peak and off-peak kWh
def split_peak_offpeak(kwh_charged, start_hour, charger_kw, tariff):
    peak_kwh = 0
    offpeak_kwh = 0
    remaining = kwh_charged
    hour = start_hour
    while remaining > 0:
        # at most charger_kw kWh in one hour
        energy = min(charger_kw, remaining)
        if tariff.is_peak(hour % 24):  # % 24 so 25 becomes 1
            peak_kwh += energy
        else:
            offpeak_kwh += energy
        remaining -= energy
        hour += 1
    return peak_kwh, offpeak_kwh
