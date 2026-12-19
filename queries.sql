-- Q1. Top 10 stations by average daily riders
SELECT station, line, ROUND(AVG(total_riders)) AS avg_daily_riders, COUNT(*) AS days_reported
FROM station_daily GROUP BY station, line ORDER BY avg_daily_riders DESC LIMIT 10;

-- Q2. Five busiest hours of the day (average riders per day, all stations)
SELECT hour, ROUND(SUM(riders) * 1.0 / (SELECT COUNT(DISTINCT date) FROM hourly)) AS avg_riders_per_day
FROM hourly GROUP BY hour ORDER BY avg_riders_per_day DESC LIMIT 5;

-- Q3. Ridership by metro line
SELECT line, COUNT(DISTINCT station) AS stations, SUM(total_riders) AS total_riders,
       ROUND(AVG(total_riders)) AS avg_per_station_day,
       ROUND(100.0 * SUM(total_riders) / (SELECT SUM(total_riders) FROM station_daily), 1) AS share_pct
FROM station_daily GROUP BY line ORDER BY total_riders DESC;

-- Q4. Weekday vs weekend vs holiday: average riders per day (Purple and Green lines)
SELECT day_type, COUNT(*) AS days, ROUND(AVG(day_total)) AS avg_riders_per_day
FROM (SELECT date, day_type, SUM(total_riders) AS day_total FROM station_daily WHERE line <> 'Yellow' GROUP BY date, day_type)
GROUP BY day_type ORDER BY avg_riders_per_day DESC;

-- Q5. Share of weekday riders travelling in the morning and evening peaks, by line
SELECT line, ROUND(100.0 * SUM(morning_riders) / SUM(total_riders), 1) AS morning_peak_pct,
       ROUND(100.0 * SUM(evening_riders) / SUM(total_riders), 1) AS evening_peak_pct
FROM station_daily WHERE day_type = 'Weekday' GROUP BY line;

-- Q6. Most morning-heavy stations (commuters start their trip here)
SELECT station, line, ROUND(SUM(morning_riders) * 1.0 / SUM(evening_riders), 2) AS morning_to_evening_ratio,
       ROUND(AVG(total_riders)) AS avg_daily_riders
FROM station_daily WHERE day_type = 'Weekday' GROUP BY station, line HAVING AVG(total_riders) >= 5000
ORDER BY morning_to_evening_ratio DESC LIMIT 5;

-- Q7. Most evening-heavy stations (commuters end their trip elsewhere)
SELECT station, line, ROUND(SUM(morning_riders) * 1.0 / SUM(evening_riders), 2) AS morning_to_evening_ratio,
       ROUND(AVG(total_riders)) AS avg_daily_riders
FROM station_daily WHERE day_type = 'Weekday' GROUP BY station, line HAVING AVG(total_riders) >= 5000
ORDER BY morning_to_evening_ratio ASC LIMIT 5;

-- Q8. Ten busiest single station-hours in the data
SELECT date, station, hour, riders FROM hourly ORDER BY riders DESC LIMIT 10;
