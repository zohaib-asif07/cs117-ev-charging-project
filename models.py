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


