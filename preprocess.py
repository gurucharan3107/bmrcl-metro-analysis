"""BMRCL (Namma Metro) station-wise hourly ridership, 1-18 Aug 2025.

Source: https://data.opencity.in/dataset/bmrcl-station-wise-ridership-data
Cleans the raw wide file, encodes it, loads SQLite and saves the charts.
Run from the project folder:  python preprocess.py
"""
import json
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

RAW = Path("data/raw_bmrcl.csv")
CHARTS = Path("static/charts")
CHARTS.mkdir(parents=True, exist_ok=True)
HOLIDAYS = {"2025-08-15": "Independence Day"}
TYPO_FIXES = {"Banashankarl": "Banashankari"}
LINES = {"1": "Purple", "2": "Green", "3": "Yellow"}   # first digit of the station code
LINE_COLORS = {"Purple": "#7B3FA0", "Green": "#2E9E5B", "Yellow": "#E0A800"}

report = {}
df = pd.read_csv(RAW)
report["raw_rows"], report["raw_columns"] = df.shape

# ---- 1. tidy headers -------------------------------------------------------
hour_cols = {}
for c in df.columns:
    m = re.match(r"\s*(\d{2}):00", c)
    if m:
        hour_cols[c] = f"h{int(m.group(1)):02d}"
df = df.rename(columns={**hour_cols, "BUSINESS DATE": "date", "STATION": "station_raw", "TOTAL": "total_reported"})
df = df.drop(columns="_id")
H = [f"h{h:02d}" for h in range(24)]
report["hour_columns"] = len(H)

# ---- 2. duplicates ---------------------------------------------------------
dups = int(df.duplicated(["date", "station_raw"]).sum())
df = df.drop_duplicates(["date", "station_raw"])
report["duplicate_rows_removed"] = dups

# ---- 3. missing / invalid values ------------------------------------------
df["date"] = pd.to_datetime(df["date"])
df[H] = df[H].apply(pd.to_numeric, errors="coerce")
invalid = int((df[H] < 0).sum().sum())
df[H] = df[H].mask(df[H] < 0)
missing = int(df[H].isna().sum().sum())
if missing + invalid:                        # fill with that station's median for that hour
    for h in H:
        df[h] = df[h].fillna(df.groupby("station_raw")[h].transform("median")).fillna(0)
report["missing_values"] = missing
report["negative_values"] = invalid

# ---- 4. consistency: reported total must equal the sum of the hours --------
calc = df[H].sum(axis=1)
report["total_mismatch_rows"] = int((calc != df["total_reported"]).sum())
df["total_riders"] = calc.astype(int)

# ---- 5. station names: split code and name, fix typos, derive the line ----
parts = df["station_raw"].str.strip().str.extract(r"^(\d+)-(.*)$")
df["station_code"] = parts[0].astype(int)
df["station"] = parts[1].str.strip().replace(TYPO_FIXES)
report["station_names_fixed"] = int(parts[1].str.strip().isin(TYPO_FIXES).sum())
df["line"] = parts[0].str[0].map(LINES)
df = df.drop(columns=["station_raw", "total_reported"])
report["stations"] = int(df["station"].nunique())

# ---- 6. coverage: not every station reports every day ---------------------
cov = df.groupby("date")["station"].nunique()
report["stations_per_day_first"], report["stations_per_day_last"] = int(cov.iloc[0]), int(cov.iloc[-1])
report["yellow_line_first_date"] = str(df[df.line == "Yellow"]["date"].min().date())

# ---- 7. calendar features --------------------------------------------------
df["day_name"] = df["date"].dt.day_name()
df["is_weekend"] = (df["date"].dt.dayofweek >= 5).astype(int)
df["is_holiday"] = df["date"].dt.strftime("%Y-%m-%d").isin(HOLIDAYS).astype(int)
df["day_type"] = np.where(df.is_holiday == 1, "Holiday", np.where(df.is_weekend == 1, "Weekend", "Weekday"))

# peak hours come from the data: the 3 busiest morning and 3 busiest evening hours on weekdays
wk = df[df.day_type == "Weekday"][H].sum()
wk.index = range(24)
MORNING = sorted(wk[wk.index < 12].nlargest(3).index.tolist())
EVENING = sorted(wk[wk.index >= 12].nlargest(3).index.tolist())
PEAK = MORNING + EVENING
report["morning_peak_hours"], report["evening_peak_hours"] = MORNING, EVENING
df["morning_riders"] = df[[f"h{h:02d}" for h in MORNING]].sum(axis=1)
df["evening_riders"] = df[[f"h{h:02d}" for h in EVENING]].sum(axis=1)
df["peak_share_pct"] = ((df.morning_riders + df.evening_riders) / df.total_riders * 100).round(1)

# ---- 8. outliers: IQR per station on daily riders (flagged, kept: they are real crowds)
def flag(g):
    q1, q3 = g.quantile([.25, .75]); i = q3 - q1
    return ~g.between(q1 - 1.5 * i, q3 + 1.5 * i)
df["is_outlier"] = df.groupby("station")["total_riders"].transform(flag).astype(int)
report["outlier_station_days_flagged"] = int(df["is_outlier"].sum())

# ---- 9. encoding ----------------------------------------------------------
df["line_code"] = df["line"].astype("category").cat.codes               # label encoding
df = pd.concat([df, pd.get_dummies(df["line"], prefix="line", dtype=int)], axis=1)   # one-hot
df["day_type_code"] = df["day_type"].astype("category").cat.codes

# ---- 10. daily table + long hourly table ----------------------------------
df["date"] = df["date"].dt.strftime("%Y-%m-%d")
daily = df.drop(columns=H).copy()
keys = ["date", "station_code", "station", "line", "day_name", "day_type", "is_weekend"]
hourly = df.melt(id_vars=keys, value_vars=H, var_name="hour", value_name="riders")
hourly["hour"] = hourly["hour"].str[1:].astype(int)
hourly["riders"] = hourly["riders"].astype(int)
hourly["period"] = np.where(hourly.hour.isin(MORNING), "Morning peak",
                            np.where(hourly.hour.isin(EVENING), "Evening peak", "Off-peak"))
report["clean_station_days"], report["clean_hourly_rows"] = len(daily), len(hourly)

con = sqlite3.connect("data/bmrcl.db")
daily.to_sql("station_daily", con, if_exists="replace", index=False)
hourly.to_sql("hourly", con, if_exists="replace", index=False)
for stmt in ["CREATE INDEX idx_d_station ON station_daily(station)", "CREATE INDEX idx_d_date ON station_daily(date)",
             "CREATE INDEX idx_h_hour ON hourly(hour)", "CREATE INDEX idx_h_station ON hourly(station)"]:
    con.execute(stmt)
con.commit(); con.close()
daily.to_csv("data/clean_station_daily.csv", index=False)
hourly.to_csv("data/clean_hourly.csv", index=False)

# ---- 11. charts ------------------------------------------------------------
sns.set_theme(style="whitegrid")
n_days = hourly["date"].nunique()

# 1 hourly profile
fig, ax = plt.subplots(figsize=(9, 4.5))
hp = hourly.groupby("hour")["riders"].sum() / n_days
cols = ["#E8833A" if h in PEAK else "#7B3FA0" for h in hp.index]
ax.bar(hp.index, hp.values / 1000, color=cols)
ax.set(title="Average Riders per Hour, All Stations (orange = weekday peak hours)", xlabel="Hour of day (slot start)",
       ylabel="Riders (thousands)", xticks=range(0, 24))
fig.tight_layout(); fig.savefig(CHARTS / "hourly_profile.png", dpi=130); plt.close(fig)

# 2 weekday vs weekend vs holiday (Purple + Green only: same stations on every day)
fig, ax = plt.subplots(figsize=(9, 4.5))
base = hourly[hourly.line != "Yellow"]
for dt, colr in [("Weekday", "#7B3FA0"), ("Weekend", "#2E9E5B"), ("Holiday", "#E8833A")]:
    s = base[base.day_type == dt]
    prof = s.groupby("hour")["riders"].sum() / s["date"].nunique()
    ax.plot(prof.index, prof.values / 1000, marker="o", ms=4, label=f"{dt} ({s['date'].nunique()} days)", color=colr)
ax.set(title="Hourly Riders by Day Type (Purple and Green lines)", xlabel="Hour of day", ylabel="Riders (thousands)",
       xticks=range(0, 24))
ax.legend()
fig.tight_layout(); fig.savefig(CHARTS / "daytype_profile.png", dpi=130); plt.close(fig)

# 3 top stations
fig, ax = plt.subplots(figsize=(9, 5))
ts = daily.groupby(["station", "line"])["total_riders"].mean().reset_index().nlargest(10, "total_riders").iloc[::-1]
ax.barh(ts["station"], ts["total_riders"] / 1000, color=[LINE_COLORS[l] for l in ts["line"]])
ax.set(title="Top 10 Stations by Average Daily Riders", xlabel="Riders per day (thousands)")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=c, label=l) for l, c in LINE_COLORS.items()], loc="lower right", title="Line")
fig.tight_layout(); fig.savefig(CHARTS / "top_stations.png", dpi=130); plt.close(fig)

# 4 daily trend by line
fig, ax = plt.subplots(figsize=(9, 4.5))
dl = daily.pivot_table(index="date", columns="line", values="total_riders", aggfunc="sum").fillna(0)
labels = [pd.Timestamp(d).strftime("%d %a") for d in dl.index]
bottom = np.zeros(len(dl))
for l in ["Purple", "Green", "Yellow"]:
    if l in dl:
        ax.bar(labels, dl[l] / 1000, bottom=bottom, color=LINE_COLORS[l], label=l)
        bottom += dl[l].values / 1000
ax.set(title="Daily Riders by Line, Aug 2025", ylabel="Riders (thousands)")
ax.tick_params(axis="x", rotation=60); ax.legend(title="Line", ncol=3)
fig.tight_layout(); fig.savefig(CHARTS / "daily_trend.png", dpi=130); plt.close(fig)

# 5 heatmap date x hour
fig, ax = plt.subplots(figsize=(9, 5.5))
hm = hourly.pivot_table(index="date", columns="hour", values="riders", aggfunc="sum") / 1000
hm.index = [pd.Timestamp(d).strftime("%d %a") for d in hm.index]
sns.heatmap(hm, cmap="YlOrRd", ax=ax, cbar_kws={"label": "Riders (thousands)"})
ax.set(title="System Riders: Date x Hour", xlabel="Hour of day", ylabel="")
fig.tight_layout(); fig.savefig(CHARTS / "heatmap_date_hour.png", dpi=130); plt.close(fig)

# 6 distribution by line
fig, ax = plt.subplots(figsize=(9, 4.5))
sns.boxplot(data=daily, x="line", y="total_riders", order=["Purple", "Green", "Yellow"],
            hue="line", palette=LINE_COLORS, legend=False, ax=ax)
ax.set(title="Daily Riders per Station by Line", xlabel="Line", ylabel="Riders per station per day")
fig.tight_layout(); fig.savefig(CHARTS / "line_distribution.png", dpi=130); plt.close(fig)

Path("data/cleaning_report.json").write_text(json.dumps(report, indent=2, default=int))
print(json.dumps(report, indent=2, default=int))
