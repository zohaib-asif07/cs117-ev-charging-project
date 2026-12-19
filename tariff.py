# holds the rates and tells if an hour is peak or off-peak
class Tariff:

    def __init__(self, slabs, fixed_charge, tax_percent, peak_start, peak_end):
        # slabs: list of dicts, smallest first
        self.slabs = slabs
        self.fixed_charge = fixed_charge
        self.tax_percent = tax_percent
        self.peak_start = peak_start
        self.peak_end = peak_end

    # True if this hour is peak
    def is_peak(self, hour):
        if self.peak_start <= self.peak_end:
            return self.peak_start <= hour < self.peak_end
        # peak goes past midnight
        return hour >= self.peak_start or hour < self.peak_end

    def peak_hours(self):
        hours = []
        for hour in range(24):
            if self.is_peak(hour):
                hours.append(hour)
        return hours

    def offpeak_hours(self):
        hours = []
        for hour in range(24):
            if not self.is_peak(hour):
                hours.append(hour)
        return hours

    # rows for tariff.csv, one per slab
    def to_rows(self):
        rows = []
        for slab in self.slabs:
            row = {
                "slab_min_units": slab["min"],
                "slab_max_units": slab["max"],
                "offpeak_rate": slab["offpeak_rate"],
                "peak_rate": slab["peak_rate"],
                "fixed_charge": self.fixed_charge,
                "tax_percent": self.tax_percent,
                "peak_start": self.peak_start,
                "peak_end": self.peak_end,
            }
            rows.append(row)
        return rows

    # tariff as text lines for printing
    def describe(self):
        lines = []
        lines.append("Peak hours: " + str(self.peak_start) + ":00 to " + str(self.peak_end) + ":00")
        number = 1
        for slab in self.slabs:
            if number == len(self.slabs):  # last slab
                units = str(int(slab["min"])) + " units and above"
            else:
                units = str(int(slab["min"])) + " - " + str(int(slab["max"])) + " units"
            lines.append("Slab " + str(number) + ": " + units.ljust(22)
                         + "off-peak Rs " + str(slab["offpeak_rate"]).ljust(8)
                         + "peak Rs " + str(slab["peak_rate"]))
            number += 1
        lines.append("Fixed monthly charge: Rs " + str(self.fixed_charge))
        lines.append("Tax: " + str(self.tax_percent) + " %")
        return lines


# builds a Tariff from tariff.csv rows
def tariff_from_rows(rows):
    slabs = []
    for row in rows:
        slab = {
            "min": row["slab_min_units"],
            "max": row["slab_max_units"],
            "offpeak_rate": row["offpeak_rate"],
            "peak_rate": row["peak_rate"],
        }
        slabs.append(slab)
    # same in every row, so take from the first
    first = rows[0]
    return Tariff(slabs, first["fixed_charge"], first["tax_percent"],
                  first["peak_start"], first["peak_end"])
