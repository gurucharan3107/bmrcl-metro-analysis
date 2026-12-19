# Public Transportation Data Analysis: Namma Metro (BMRCL)

Station-wise hourly ridership of Bengaluru Metro, 1 to 18 August 2025.
Stack: Python (pandas, Matplotlib, Seaborn), SQLite, Flask backend, HTML/CSS/JS frontend.

Data source: https://data.opencity.in/dataset/bmrcl-station-wise-ridership-data
(license CC BY-NC-SA 4.0: credit the source, non-commercial use).

## Run locally
```
pip install -r requirements-dev.txt   # includes pandas and plotting libraries
python preprocess.py     # cleans data/raw_bmrcl.csv, builds data/bmrcl.db, saves charts to static/charts
python app.py            # open http://127.0.0.1:5000
```

## Structure
- `data/raw_bmrcl.csv`    original file (83 stations x 18 days x 24 hourly columns)
- `preprocess.py`         cleaning, encoding, SQLite load, 6 charts
- `queries.sql`           8 SQL queries (run by the backend and shown in the UI)
- `app.py`                Flask API: /api/kpis, /api/insights, /api/queries, /api/records, /api/lines, /api/hourly
- `templates/index.html`  dashboard UI

## Cleaning steps
1. Tidied the headers (hour columns h00 to h23, removed the id column)
2. Checked duplicates, missing and negative values (none found) and reconciled each row's reported total with the sum of its hours (all matched)
3. Split "11-Baiyappanahalli" into station code and name, fixed the typo "Banashankarl", derived the line (Purple, Green, Yellow) from the code's first digit
4. Noted coverage: 68 stations report every day; the 15 Yellow Line stations report fully only from 11 Aug
5. Flagged outlier station-days with the IQR rule (kept, because they are real crowds)
6. Features: day name, weekend and holiday flags (15 Aug), peak hours chosen from weekday data, peak share
7. Encoding: label encoding and one-hot for line, label encoding for day type
8. Reshaped to a long hourly table (32,520 rows) next to the station-day table (1,355 rows)

## Deploy on Render (free)
1. Push this folder to a GitHub repository (the cleaned database `data/bmrcl.db` and `static/charts/` are included).
2. On https://render.com choose New > Web Service, connect the repository.
3. Render reads `render.yaml`: build `pip install -r requirements.txt`, start `gunicorn app:app`.
4. Open the `https://<name>.onrender.com` URL when the deploy finishes (free services sleep after 15 minutes idle, so the first load can take about a minute).
