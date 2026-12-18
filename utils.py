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
