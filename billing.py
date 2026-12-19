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
