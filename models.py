# models.py - vehicle, user and charging session classes


# custom errors


# unrealistic vehicle values
class InvalidVehicleError(Exception):
    pass


# vehicle name already used by this user
class DuplicateVehicleError(Exception):
    pass


# vehicle name not found
class VehicleNotFoundError(Exception):
    pass


# user ID not found
class UserNotFoundError(Exception):
    pass


# bad trip/charging data
class InvalidTripError(Exception):
    pass


# one EV and its specs
class Vehicle:
    # set, each category only once
    CATEGORIES = {"Car", "Motorbike", "Rickshaw", "Van", "Bus", "Other"}

    def __init__(self, name, category, battery_kwh, efficiency_wh_per_km,
                 charger_kw, fixed_route=False, route_km=0):
        # check values first, limits from the brief
        if name.strip() == "":
            raise InvalidVehicleError("Vehicle name cannot be empty")
        if category not in Vehicle.CATEGORIES:
            raise InvalidVehicleError("Category must be Car, Motorbike, Rickshaw, Van, Bus or Other")
        if battery_kwh < 1 or battery_kwh > 500:
            raise InvalidVehicleError("Battery capacity must be between 1 and 500 kWh")
        if efficiency_wh_per_km < 20 or efficiency_wh_per_km > 2000:
            raise InvalidVehicleError("Efficiency must be between 20 and 2000 Wh/km")
        if charger_kw < 1 or charger_kw > 350:
            raise InvalidVehicleError("Charger power must be between 1 and 350 kW")

        self.name = name.strip()
        self.category = category
        self.battery_kwh = battery_kwh
        self.efficiency_wh_per_km = efficiency_wh_per_km
        self.charger_kw = charger_kw
        self.fixed_route = fixed_route
        if fixed_route:
            self.route_km = route_km
        else:
            self.route_km = 0  # 0 when not fixed route

        # fixed route has to fit in one full battery
        if self.fixed_route:
            if self.route_km <= 0:
                raise InvalidVehicleError("A fixed-route vehicle needs a route distance above 0 km")
            if self.route_km > self.range_km():
                raise InvalidVehicleError("Fixed route is longer than the full-battery range of "
                                          + str(round(self.range_km(), 1)) + " km")

    # full battery range in km
    def range_km(self):
        return (self.battery_kwh * 1000) / self.efficiency_wh_per_km

    # specs as a tuple so they can't be changed by mistake
    def spec(self):
        return (self.name, self.battery_kwh, self.efficiency_wh_per_km, self.charger_kw)

    # row for vehicles.csv
    def to_row(self, user_id):
        row = {
            "user_id": user_id,
            "vehicle_name": self.name,
            "category": self.category,
            "battery_kwh": self.battery_kwh,
            "efficiency_wh_per_km": self.efficiency_wh_per_km,
            "charger_kw": self.charger_kw,
            "fixed_route": self.fixed_route,
            "route_km": self.route_km,
        }
        return row

    # what print(vehicle) shows
    def __str__(self):
        text = (self.name + " (" + self.category + ") - " + str(self.battery_kwh) + " kWh, "
                + str(self.efficiency_wh_per_km) + " Wh/km, " + str(self.charger_kw)
                + " kW charger, range " + str(round(self.range_km(), 1)) + " km")
        if self.fixed_route:
            text = text + ", fixed route " + str(self.route_km) + " km"
        return text


# one user (admin or customer) and their vehicles
class User:
    ROLES = {"admin", "customer"}

    def __init__(self, user_id, name, role, password, monthly_budget=0, target_soc=80):
        if user_id.strip() == "" or name.strip() == "":
            raise ValueError("User ID and name cannot be empty")
        if role not in User.ROLES:
            raise ValueError("Role must be 'admin' or 'customer'")
        if password == "":
            raise ValueError("Password cannot be empty")
        if monthly_budget < 0:
            raise ValueError("Monthly budget cannot be negative")
        if target_soc < 20 or target_soc > 100:
            raise ValueError("Target charge level must be between 20 and 100 %")

        self.user_id = user_id.strip()
        self.name = name.strip()
        self.role = role
        self.password = password
        self.monthly_budget = monthly_budget
        self.target_soc = target_soc

        # dict keyed by vehicle name, fast lookup and no duplicate names
        self.vehicles = {}

    def add_vehicle(self, vehicle):
        if vehicle.name in self.vehicles:
            raise DuplicateVehicleError("You already have a vehicle called '" + vehicle.name + "'")
        self.vehicles[vehicle.name] = vehicle

    def get_vehicle(self, name):
        if name not in self.vehicles:
            raise VehicleNotFoundError("No vehicle called '" + name + "'")
        return self.vehicles[name]

    def remove_vehicle(self, name):
        if name not in self.vehicles:
            raise VehicleNotFoundError("No vehicle called '" + name + "'")
        del self.vehicles[name]

    # names as a set
    def vehicle_names(self):
        return set(self.vehicles.keys())

    def is_admin(self):
        return self.role == "admin"

    # row for users.csv
    def to_row(self):
        row = {
            "user_id": self.user_id,
            "name": self.name,
            "role": self.role,
            "password": self.password,
            "monthly_budget": self.monthly_budget,
            "target_soc": self.target_soc,
        }
        return row

    # what print(user) shows
    def __str__(self):
        return (self.user_id + " - " + self.name + " (" + self.role + "), "
                + str(len(self.vehicles)) + " vehicle(s)")


# one day of driving + charging for one vehicle (one row of the charging log)
class ChargingSession:

    def __init__(self, date, day_no, vehicle_name, distance_km, kwh_used,
                 start_hour, peak_kwh, offpeak_kwh, soc_end):
        if distance_km < 0:
            raise InvalidTripError("Distance cannot be negative")
        if start_hour < 0 or start_hour > 23:
            raise InvalidTripError("Charging start hour must be between 0 and 23")
        if peak_kwh < 0 or offpeak_kwh < 0:
            raise InvalidTripError("Charged energy cannot be negative")

        self.date = date  # YYYY-MM-DD
        self.day_no = day_no
        self.vehicle_name = vehicle_name
        self.distance_km = distance_km
        self.kwh_used = kwh_used
        self.start_hour = start_hour
        self.peak_kwh = peak_kwh
        self.offpeak_kwh = offpeak_kwh
        self.soc_end = soc_end  # battery % after driving

    # total energy from the grid
    def kwh_charged(self):
        return self.peak_kwh + self.offpeak_kwh

    # row for the charging log csv
    def to_row(self):
        peak = round(self.peak_kwh, 2)
        offpeak = round(self.offpeak_kwh, 2)
        row = {
            "date": self.date,
            "day_no": self.day_no,
            "vehicle_name": self.vehicle_name,
            "distance_km": round(self.distance_km, 1),
            "kwh_used": round(self.kwh_used, 2),
            "start_hour": self.start_hour,
            "kwh_charged": round(peak + offpeak, 2),  # add the rounded parts so the total matches
            "peak_kwh": peak,
            "offpeak_kwh": offpeak,
            "soc_end": round(self.soc_end, 1),
        }
        return row
    
