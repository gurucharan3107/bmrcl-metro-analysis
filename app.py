"""Flask backend: connects to SQLite, runs the SQL queries, serves JSON + the web UI."""
import re
import sqlite3
from pathlib import Path
from flask import Flask, jsonify, render_template, request

BASE = Path(__file__).parent
DB = BASE / "data" / "bmrcl.db"
app = Flask(__name__)


def query(sql, params=()):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(sql, params).fetchall()]
    con.close()
    return rows


def load_queries():
    """Parse queries.sql into [{id, title, sql}] so the UI shows exactly what runs."""
    text = (BASE / "queries.sql").read_text()
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        m = re.match(r"--\s*(Q\d+)\.\s*(.*)", lines[0])
        if m:
            out.append({"id": m.group(1), "title": m.group(2), "sql": "\n".join(lines[1:])})
    return out


def slot(h):
    return f"{h:02d}:00 to {(h + 1) % 24:02d}:00"


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/kpis")
def kpis():
    return jsonify(query("""
        SELECT SUM(total_riders) AS riders, COUNT(DISTINCT station) AS stations,
               COUNT(DISTINCT date) AS days, COUNT(*) AS station_days,
               ROUND(SUM(total_riders) * 1.0 / COUNT(DISTINCT date)) AS avg_daily_riders
        FROM station_daily""")[0])


@app.route("/api/queries")
def queries():
    return jsonify([{**q, "rows": query(q["sql"])} for q in load_queries()])


@app.route("/api/insights")
def insights():
    hour = query("""SELECT hour, SUM(riders) r FROM hourly GROUP BY hour ORDER BY r DESC LIMIT 1""")[0]
    top = query("""SELECT station, line, ROUND(AVG(total_riders)) a FROM station_daily
                   GROUP BY station, line ORDER BY a DESC LIMIT 1""")[0]
    dt = {r["day_type"]: r["a"] for r in query("""
        SELECT day_type, AVG(day_total) a FROM (SELECT date, day_type, SUM(total_riders) day_total
        FROM station_daily WHERE line <> 'Yellow' GROUP BY date, day_type) GROUP BY day_type""")}
    peak = query("""SELECT ROUND(100.0 * SUM(morning_riders + evening_riders) / SUM(total_riders), 1) p
                    FROM station_daily WHERE day_type = 'Weekday'""")[0]["p"]
    yl = query("""SELECT ROUND(100.0 * SUM(CASE WHEN line='Yellow' THEN total_riders END) / SUM(total_riders), 1) p
                  FROM station_daily WHERE date >= '2025-08-11'""")[0]["p"]
    drop = round((1 - dt["Weekend"] / dt["Weekday"]) * 100)
    return jsonify([
        f"The busiest hour of the day is {slot(hour['hour'])}, with {hour['r']:,} riders over the 18 days.",
        f"{top['station']} ({top['line']} Line) is the busiest station at {int(top['a']):,} riders a day on average.",
        f"Weekend ridership is {drop}% lower than weekdays on the Purple and Green lines ({int(dt['Weekend']):,} vs {int(dt['Weekday']):,} riders a day).",
        f"{peak}% of weekday riders travel in the six peak hours (morning 08:00 to 11:00 and evening 17:00 to 20:00).",
        f"The new Yellow Line carried {yl}% of all riders in its first eight days of service (11 to 18 Aug).",
    ])


@app.route("/api/records")
def records():
    line = request.args.get("line")
    page = max(int(request.args.get("page", 1)), 1)
    size = 15
    where, params = ("WHERE line = ?", [line]) if line else ("", [])
    total = query(f"SELECT COUNT(*) c FROM station_daily {where}", params)[0]["c"]
    rows = query(f"""SELECT date, day_name, station, line, total_riders, morning_riders, evening_riders,
                     peak_share_pct, is_outlier FROM station_daily {where}
                     ORDER BY date, station_code LIMIT ? OFFSET ?""", params + [size, (page - 1) * size])
    return jsonify({"total": total, "page": page, "page_size": size, "rows": rows})


@app.route("/api/lines")
def lines():
    return jsonify([r["line"] for r in query("SELECT DISTINCT line FROM station_daily ORDER BY line")])


@app.route("/api/hourly")
def hourly():
    return jsonify(query("SELECT hour, SUM(riders) AS riders FROM hourly GROUP BY hour ORDER BY hour"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
