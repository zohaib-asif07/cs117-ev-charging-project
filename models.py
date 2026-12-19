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
