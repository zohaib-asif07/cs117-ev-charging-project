# Smart EV Charging, Billing and Demand Prediction System

This is a Smart EV Charging, Billing and Demand Prediction System, a menu-driven Python application that tracks the driving and charging of electric vehicles for several users, calculates monthly bills using a peak/off-peak slab tariff, raises alerts, predicts next month's charging energy and bill using linear regression and generates charts for analysis. It is a small-scale version of how electricity companies and charging network operators manage EV charging.

CS-117 Application of ICT, Semester Project (Fall 2026)
Department of Electrical Engineering, College of E&ME, NUST

---

## Contents
- [Overview](#overview)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Run](#run)
- [Sample Logins](#sample-logins)
- [Usage Guide](#usage-guide)
- [Simulation Model](#simulation-model)
- [Billing Model](#billing-model)
- [Forecasting Model](#forecasting-model)
- [Project Structure](#project-structure)
- [Data Persistence (CSV Files)](#data-persistence-csv-files)
- [Exports and Outputs](#exports-and-outputs)
- [Configuration](#configuration)
- [Error Handling](#error-handling)
- [Authors](#authors)

---

## Overview
Each customer registers their vehicles (car, motorbike, rickshaw, van, bus or other) with battery capacity (kWh), efficiency (Wh/km) and charger power (kW). The program simulates 30 days of trips and charging (or lets the user enter trips manually), tracks the battery state of charge (SoC), and splits every charging session into peak and off-peak hours. A monthly bill is made from the charging log, and the same log is used for the charts and for the next-month prediction. All data is saved in CSV files so it stays between program runs.

---

## Features
- Role-based login (Admin and Customer), password hidden with `*` while typing, 3 tries before the program closes
- Vehicle management per customer (add, remove, list), including vehicles with a fixed daily route
- Monthly simulation:
  - Auto mode (random trip lengths per category, occasional long trips, random charging start hour)
  - Manual mode (user enters day, vehicle, distance and start hour)
  - Season option (normal, summer +10 %, winter +20 % energy use)
- Hour-by-hour peak/off-peak split of every charging session
- Slab-based monthly bill with fixed charge, tax, cost per km and due date, saved as CSV and as a text receipt
- Alerts: low battery (LOW_SOC), too much charging in one day (DAILY_LIMIT) and trips longer than the remaining range (RANGE)
- 8 charts saved as PNG in `plots/`
- Next-month energy and bill prediction using our own linear regression (R² and RMSE), with a budget warning
- Bonus features:
  - 7-day moving average model compared with the regression by RMSE
  - Saving recommendations (peak shifting, driving less, petrol vs EV cost and CO₂)
  - Settings menu that edits `config.json`
  - Backup and restore of all data
  - Export of a user's log and bill
  - Consolidated report for all users (admin)

---

## Requirements
- Python 3.14 or newer
- Python packages (listed in `requirements.txt`):
  - `matplotlib`
  - `numpy`
  - `seaborn`

---

## Installation
```bash
pip install -r requirements.txt
```

---

## Run

Clone the repository, move into the project folder, install the libraries and run the main file:

```bash
git clone https://github.com/zohaib-asif07/cs117-ev-charging-project.git
cd cs117-ev-charging-project
pip install -r requirements.txt
python main.py
```

---

## Sample Logins

| Role | User ID | Password |
|------|---------|----------|
| Admin | U001 | admin123 |
| Customer | U002 | zohaib123 |
| Customer | U003 | aimen123 |
| Customer | U004 | sehrish123 |

Sample data for November 2026 is already included for U002, U003 and U004, so bills, charts and predictions can be viewed straight away.

---

## Usage Guide

### Main Menu
```text
SMART EV CHARGING, BILLING AND DEMAND PREDICTION SYSTEM
1. Login
2. Exit
```

### Admin Menu
```text
ADMIN MENU - Admin (YYYY-MM)
 1. View users
 2. Add user
 3. Edit user
 4. Remove user
 5. View / change tariff
 6. View a user's charging log
 7. View a user's bill
 8. View alerts
 9. Consolidated report
10. Backup data
11. Restore a backup
12. View / change settings
13. Change month
 0. Logout
```

Admin can:
- Add, edit and remove users (the logged-in admin cannot remove themselves)
- Change the tariff slabs, rates, fixed charge, tax and peak hours
- View any user's charging log, bill and all alerts
- See a consolidated report (total kWh, km and bill of every user) for a month
- Back up and restore all data, change settings and change the working month

### Customer Menu
```text
CUSTOMER MENU - <Name> (YYYY-MM)
 1. View my vehicles
 2. Add a vehicle
 3. Remove a vehicle
 4. Set budget and target charge
 5. Simulate the month (automatic)
 6. Enter trips manually
 7. View bill and consumption report
 8. Charts
 9. Next-month prediction
10. Saving recommendations
11. Export my log and bill (CSV)
12. Change month
 0. Logout
```

Typical customer workflow:
1. Add vehicles and set the monthly budget and target SoC.
2. Simulate the month (option 5) or enter trips manually (option 6).
3. View the bill and consumption report.
4. Open the charts.
5. Run the next-month prediction and read the saving tips.

---

## Simulation Model
For every vehicle and every day:
- `range_left_km = (SoC / 100) × battery_kWh × 1000 / efficiency`
- `kWh_used = distance_km × efficiency / 1000`
- `SoC_after = SoC_before − (kWh_used / battery_kWh) × 100`
- `kWh_from_grid = (target_SoC − SoC_after) / 100 × battery_kWh / 0.9` (0.9 = charging efficiency)
- `charging_time_h = kWh_from_grid / charger_kW`

If a trip is longer than the range left, it is cut short and a RANGE alert is saved. Charging is split hour by hour: each hour gives at most `charger_kW` kWh, counted as peak if the hour is inside the peak time (default 18:00 to 22:00).

---

## Billing Model
Default tariff (Rs per kWh):

| Slab | Off-peak | Peak |
|------|----------|------|
| 1 to 100 kWh | 40 | 55 |
| 101 to 300 kWh | 50 | 70 |
| above 300 kWh | 60 | 85 |

- The month's units fill the slabs in order.
- `peak_share = peak_kWh / total_kWh`, and the units in each slab are split into peak and off-peak using this share.
- `energy_charge = Σ (peak_units × peak_rate + offpeak_units × offpeak_rate)` over all slabs
- `tax = 17 % × (energy_charge + fixed_charge)` (fixed charge Rs 500)
- `total_payable = energy_charge + fixed_charge + tax`
- `cost_per_km = total_payable / total_km`
- Due date = 14 days after the end of the month

---

## Forecasting Model
The prediction uses linear regression written by us (no scikit-learn):
- Input: total kWh charged on each day of the selected month (x = day number, y = kWh)
- `slope = Σ (x − x̄)(y − ȳ) / Σ (x − x̄)²`
- `intercept = ȳ − slope × x̄`
- Output: predicted kWh for every day of next month (negative values set to 0) and the predicted total

Evaluation:
- `R² = 1 − SSE / SST`
- `RMSE = √(SSE / n)`

The predicted bill uses the same billing model with this month's peak share and km per kWh. If it is more than the user's budget, a warning with the shortfall is shown. A 7-day moving average is also calculated and the model with the lower RMSE is reported.

---

## Project Structure
```text
cs117-ev-charging-project/
├── main.py            login, admin menu and customer menu
├── utils.py           input checks and helper functions
├── models.py          Vehicle, User, ChargingSession and custom errors
├── storage.py         CSV/JSON files, backups, export and system log
├── simulation.py      EVSimulator, peak/off-peak split and alerts
├── tariff.py          Tariff class (slabs and peak hours)
├── billing.py         BillingEngine, receipts and consolidated report
├── visualization.py   the 8 charts
├── prediction.py      regression, R²/RMSE, moving average and tips
├── config.json        settings
├── requirements.txt
├── data/              CSV files
└── plots/             saved charts
```

---

## Data Persistence (CSV Files)
All files are inside `data/`. Missing files are created automatically.

### `users.csv`
```text
user_id, name, role, password, monthly_budget, target_soc
```

### `vehicles.csv`
```text
user_id, vehicle_name, category, battery_kwh, efficiency_wh_per_km, charger_kw, fixed_route, route_km
```

### `tariff.csv`
```text
slab_min_units, slab_max_units, offpeak_rate, peak_rate, fixed_charge, tax_percent, peak_start, peak_end
```

### `charging_logs/<user_id>_<YYYY-MM>.csv`
```text
date, day_no, vehicle_name, distance_km, kwh_used, start_hour, kwh_charged, peak_kwh, offpeak_kwh, soc_end
```

### `bills/<user_id>_<YYYYMM>.csv`
```text
user_id, month, total_km, offpeak_kwh, peak_kwh, total_kwh, energy_charge, fixed_charge, tax, total_payable, cost_per_km, due_date
```

### `alerts.csv`
```text
date, user_id, vehicle_name, alert_type, value, threshold, message
```

### `predictions/<user_id>_<YYYY-MM>.csv`
```text
day_no, predicted_kwh
```

---

## Exports and Outputs

### Bill Receipt
```text
data/bills/<user_id>_<YYYYMM>.txt
```

### CSV Exports (customer option 11)
```text
exports/charging_log_<user_id>_<YYYY-MM>.csv
exports/bill_<user_id>_<YYYY-MM>.csv
```

### Plot Outputs (PNG)
```text
plots/<user_id>_daily_day<N>.png
plots/<user_id>_monthly_trend.png
plots/<user_id>_peak_offpeak.png
plots/<user_id>_top_vehicles.png
plots/<user_id>_soc_heatmap.png
plots/<user_id>_weekly_cost.png
plots/<user_id>_category_share.png
plots/<user_id>_prediction.png
```

### Other
```text
backups/backup_<date>_<time>/    full copy of data/ and config.json
system_log.txt                   logins, changes and errors
```

---

## Configuration
Settings are kept in `config.json` and can be changed from the admin settings menu:
- `charging_efficiency` (default 0.9)
- `low_soc_limit` (default 20 %)
- `daily_charge_limit_kwh` (default 30 kWh)
- `summer_extra_percent` / `winter_extra_percent` (default 10 / 20)
- `peak_charging_chance` (default 40 %) and `long_trip_chance` (default 15 %)
- `due_days_after_month` (default 14)
- petrol comparison values (15 km per litre, Rs 265 per litre)
- `distance_ranges_km` for each vehicle category
- `current_month` in `YYYY-MM` format

If `config.json` is missing or broken, a new one with default settings is created (the broken file is kept as `config.json.broken`).

---

## Error Handling
- Wrong input at any prompt is rejected and asked again (numbers, ranges, months, yes/no)
- Custom errors for invalid vehicles, duplicate names and missing vehicles or users
- Missing files are recreated, bad CSV rows are skipped with a warning
- Every error is written to `system_log.txt`

---

## Authors
- M. Zohaib Asif Khan (593528)
- Aimen Jamil (604198)
- Sehrish Afzal (585741)

Course Instructor: Dr. Misbah Farooq
Lab Engineer: Engr. Eman Fatima
