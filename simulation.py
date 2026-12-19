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


# simulates a month of driving and charging for one user
class EVSimulator:

    def __init__(self, user, tariff, season="normal"):
        self.user = user
        self.tariff = tariff
        self.season = season
        self.settings = storage.load_config()

    # extra energy in summer (AC) or winter (heating)
    def season_factor(self):
        if self.season == "summer":
            return 1 + self.settings["summer_extra_percent"] / 100
        if self.season == "winter":
            return 1 + self.settings["winter_extra_percent"] / 100
        return 1

    # random km for today
    def random_distance(self, vehicle):
        if vehicle.fixed_route:
            return vehicle.route_km

        low = 10
        high = 60
        try:
            low = self.settings["distance_ranges_km"][vehicle.category][0]
            high = self.settings["distance_ranges_km"][vehicle.category][1]
        except (KeyError, IndexError, TypeError):
            pass
        distance = random.uniform(low, high)

        # some days are long trips
        if random.randint(1, 100) <= self.settings["long_trip_chance"]:
            distance = distance * self.settings["long_trip_factor"]
        return round(distance, 1)

    # random start hour, mostly off-peak
    def random_start_hour(self):
        peak_hours = self.tariff.peak_hours()
        offpeak_hours = self.tariff.offpeak_hours()
        if len(peak_hours) == 0 or len(offpeak_hours) == 0:
            return random.randint(0, 23)
        if random.randint(1, 100) <= self.settings["peak_charging_chance"]:
            return random.choice(peak_hours)
        return random.choice(offpeak_hours)

    # one day for one vehicle, returns (log_row, alerts, new_soc)
    def simulate_day(self, vehicle, soc, day_no, day_date, distance, start_hour):
        efficiency = vehicle.efficiency_wh_per_km * self.season_factor()

        # 1. trip, cut short if longer than the range left
        range_left = (soc / 100) * vehicle.battery_kwh * 1000 / efficiency
        wanted_km = distance
        if distance > range_left:
            distance = range_left

        # 2. energy used and battery after driving
        kwh_used = distance * efficiency / 1000
        soc_after = soc - (kwh_used / vehicle.battery_kwh) * 100
        if soc_after < 0:
            soc_after = 0

        # 3. charge back to target SoC
        target = self.user.target_soc
        kwh_charged = 0
        new_soc = soc_after
        if soc_after < target:
            kwh_added = (target - soc_after) / 100 * vehicle.battery_kwh
            # charger loses some energy, so grid gives more
            kwh_charged = kwh_added / self.settings["charging_efficiency"]
            new_soc = target

        # 4. peak / off-peak split
        peak_kwh, offpeak_kwh = split_peak_offpeak(kwh_charged, start_hour,
                                                   vehicle.charger_kw, self.tariff)

        # 5. alerts
        alerts = detect_alerts(day_date, self.user.user_id, vehicle.name, wanted_km,
                               range_left, soc_after, kwh_charged, self.settings)

        session = ChargingSession(day_date, day_no, vehicle.name, distance, kwh_used,
                                  start_hour, peak_kwh, offpeak_kwh, soc_after)
        return session.to_row(), alerts, new_soc


# whole month with random trips
    def run(self, days, start_date):
        log_rows = []
        all_alerts = []
        first_day = date.fromisoformat(start_date)

        # every vehicle starts at the target level
        soc_of = {}
        for name in self.user.vehicles:
            soc_of[name] = self.user.target_soc

        for day_no in range(1, days + 1):
            day_date = (first_day + timedelta(days=day_no - 1)).isoformat()
            for name in self.user.vehicles:
                vehicle = self.user.vehicles[name]
                distance = self.random_distance(vehicle)
                start_hour = self.random_start_hour()
                row, alerts, new_soc = self.simulate_day(vehicle, soc_of[name], day_no,
                                                         day_date, distance, start_hour)
                log_rows.append(row)
                for alert in alerts:
                    all_alerts.append(alert)
                soc_of[name] = new_soc
        return log_rows, all_alerts

    # month with trips typed in by the user
    def run_manual(self, trips, start_date):
        log_rows = []
        all_alerts = []
        first_day = date.fromisoformat(start_date)

        soc_of = {}
        for name in self.user.vehicles:
            soc_of[name] = self.user.target_soc

        for trip in trips:
            vehicle = self.user.get_vehicle(trip["vehicle_name"])
            day_date = (first_day + timedelta(days=trip["day_no"] - 1)).isoformat()
            row, alerts, new_soc = self.simulate_day(vehicle, soc_of[vehicle.name], trip["day_no"],
                                                     day_date, trip["distance_km"], trip["start_hour"])
            log_rows.append(row)
            for alert in alerts:
                all_alerts.append(alert)
            soc_of[vehicle.name] = new_soc
        return log_rows, all_alerts

    