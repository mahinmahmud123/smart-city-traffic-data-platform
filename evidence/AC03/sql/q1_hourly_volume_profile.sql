SELECT HOUR(window_start_utc) AS hour_of_day_utc,
                       COUNT(*) AS hour_buckets,
                       ROUND(AVG(traffic_volume_total), 2) AS avg_volume,
                       MAX(traffic_volume_total) AS max_volume
                FROM traffic_hourly
                GROUP BY HOUR(window_start_utc)
                ORDER BY hour_of_day_utc
