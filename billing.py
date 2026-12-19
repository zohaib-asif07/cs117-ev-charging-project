# billing.py - monthly bills, receipts and the admin report

from datetime import date, timedelta

import storage
import utils


# works out bills from the tariff
class BillingEngine:

    def _init_(self, tariff):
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
