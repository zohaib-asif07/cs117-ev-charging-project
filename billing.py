# billing.py - monthly bills, receipts and the admin report

from datetime import date, timedelta

import storage
import utils


# works out bills from the tariff
class BillingEngine:

    def __init__(self, tariff):
        self.tariff = tariff
        self.settings = storage.load_config()

    # splits the month's kWh into slabs, returns (energy_charge, slab_lines)
    def slab_charges(self, total_kwh, peak_kwh):
        if total_kwh > 0:
            peak_share = peak_kwh / total_kwh
        else:
            peak_share = 0

        slab_lines = []
        energy_charge = 0
        remaining = total_kwh
        previous_max = 0
        number_of_slabs = len(self.tariff.slabs)

        for i in range(number_of_slabs):
            if remaining <= 0:
                break
            slab = self.tariff.slabs[i]
            if i == number_of_slabs - 1:
                units = remaining  # last slab takes the rest
            else:
                units = min(remaining, slab["max"] - previous_max)

            peak_units = units * peak_share
            offpeak_units = units - peak_units
            charge = peak_units * slab["peak_rate"] + offpeak_units * slab["offpeak_rate"]

            line = {
                "slab": i + 1,
                "units": units,
                "peak_units": peak_units,
                "offpeak_units": offpeak_units,
                "charge": charge,
            }
            slab_lines.append(line)
            energy_charge += charge
            remaining -= units
            previous_max = slab["max"]

        return energy_charge, slab_lines

    # due date = days after month end (from config)
    def due_date(self, month):
        year = int(month[0:4])
        month_number = int(month[5:7])
        last_day = date(year, month_number, utils.days_in_month(month))
        due = last_day + timedelta(days=self.settings["due_days_after_month"])
        return due.isoformat()

    # bill from kWh totals, also used for the predicted bill
    def bill_from_kwh(self, user_id, month, total_kwh, peak_kwh, total_km):
        energy_charge, slab_lines = self.slab_charges(total_kwh, peak_kwh)
        fixed_charge = self.tariff.fixed_charge
        # tax on energy + fixed charge
        tax = (energy_charge + fixed_charge) * self.tariff.tax_percent / 100
        total_payable = energy_charge + fixed_charge + tax
        if total_km > 0:
            cost_per_km = total_payable / total_km
        else:
            cost_per_km = 0

        bill = {
            "user_id": user_id,
            "month": month,
            "total_km": round(total_km, 1),
            "offpeak_kwh": round(total_kwh - peak_kwh, 2),
            "peak_kwh": round(peak_kwh, 2),
            "total_kwh": round(total_kwh, 2),
            "energy_charge": round(energy_charge, 2),
            "fixed_charge": round(fixed_charge, 2),
            "tax": round(tax, 2),
            "total_payable": round(total_payable, 2),
            "cost_per_km": round(cost_per_km, 2),
            "due_date": self.due_date(month),
            "slab_lines": slab_lines,  # for the receipt only
        }
        return bill

    # monthly bill from the charging log
    def generate_bill(self, user, log_rows, month):
        total_km = 0
        total_kwh = 0
        peak_kwh = 0
        for row in log_rows:
            total_km += row["distance_km"]
            total_kwh += row["kwh_charged"]
            peak_kwh += row["peak_kwh"]
        return self.bill_from_kwh(user.user_id, month, total_kwh, peak_kwh, total_km)


# % change vs last month, None if no previous bill
def compare_with_previous(bill, previous_bill):
    if previous_bill is None:
        return None
    if previous_bill["total_payable"] == 0:
        return None
    change = bill["total_payable"] - previous_bill["total_payable"]
    return change / previous_bill["total_payable"] * 100


# label left, value right
def receipt_line(label, value):
    return label.ljust(32) + value.rjust(24)


# bill as text lines (screen and .txt receipt)
def make_receipt_lines(bill, user_name, previous_bill=None):
    width = 56
    lines = []
    lines.append("=" * width)
    lines.append("EV CHARGING BILL".center(width))
    lines.append("=" * width)
    lines.append(receipt_line("Customer", user_name + " (" + bill["user_id"] + ")"))
    lines.append(receipt_line("Month", bill["month"]))
    lines.append(receipt_line("Due date", bill["due_date"]))
    lines.append("-" * width)
    lines.append(receipt_line("Distance driven", str(bill["total_km"]) + " km"))
    lines.append(receipt_line("Off-peak units", str(bill["offpeak_kwh"]) + " kWh"))
    lines.append(receipt_line("Peak units", str(bill["peak_kwh"]) + " kWh"))
    lines.append(receipt_line("Total units", str(bill["total_kwh"]) + " kWh"))
    lines.append("-" * width)
    if "slab_lines" in bill:
        for slab in bill["slab_lines"]:
            label = "Slab " + str(slab["slab"]) + " (" + str(round(slab["units"], 2)) + " kWh)"
            lines.append(receipt_line(label, utils.money(slab["charge"])))
    lines.append(receipt_line("Energy charge", utils.money(bill["energy_charge"])))
    lines.append(receipt_line("Fixed charge", utils.money(bill["fixed_charge"])))
    lines.append(receipt_line("Tax", utils.money(bill["tax"])))
    lines.append("=" * width)
    lines.append(receipt_line("TOTAL PAYABLE", utils.money(bill["total_payable"])))
    lines.append(receipt_line("Cost per km", utils.money(bill["cost_per_km"])))

    change = compare_with_previous(bill, previous_bill)
    if change is not None:
        if change >= 0:
            word = "higher"
        else:
            word = "lower"
        lines.append("-" * width)
        lines.append("Compared with " + previous_bill["month"] + " (" + utils.money(previous_bill["total_payable"])
                     + "): " + str(round(abs(change), 1)) + " % " + word)
    lines.append("=" * width)
    return lines


def print_receipt(bill, user_name, previous_bill=None):
    for line in make_receipt_lines(bill, user_name, previous_bill):
        print(line)


# adds up all customers' bills for the admin
def consolidated_report(bills):
    total_kwh = 0
    total_km = 0
    total_revenue = 0
    consumers = []
    for bill in bills:
        total_kwh += bill["total_kwh"]
        total_km += bill["total_km"]
        total_revenue += bill["total_payable"]
        consumers.append([bill["total_kwh"], bill["user_id"], bill["total_payable"]])
    consumers.sort(reverse=True)  # biggest kWh first

    report = {
        "customers": len(bills),
        "total_kwh": total_kwh,
        "total_km": total_km,
        "total_revenue": total_revenue,
        "top_consumers": consumers,
    }
    return report


def print_consolidated_report(report, users, month):
    utils.print_title("CONSOLIDATED REPORT - " + month)
    print("Customers with charging data:", report["customers"])
    print("Total energy charged:", round(report["total_kwh"], 1), "kWh")
    print("Total distance driven:", round(report["total_km"], 1), "km")
    print("Total revenue:", utils.money(report["total_revenue"]))
    print()
    print("Top consumers:")
    print("Rank".ljust(6) + "User".ljust(22) + "Energy (kWh)".rjust(14) + "Bill".rjust(16))
    rank = 1
    for consumer in report["top_consumers"]:
        user_id = consumer[1]
        name = user_id
        if user_id in users:
            name = users[user_id].name + " (" + user_id + ")"
        print(str(rank).ljust(6) + name.ljust(22) + str(round(consumer[0], 1)).rjust(14)
              + utils.money(consumer[2]).rjust(16))
        rank += 1
