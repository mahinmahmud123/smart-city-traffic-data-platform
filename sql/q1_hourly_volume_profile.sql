-- Q1: Average traffic volume by UTC hour (SCTP / traffic_hourly_v1)
-- The product grain is one row per road and UTC hour.
SELECT
    hour_of_day_utc,
    COUNT(*)                                AS hour_buckets,
    ROUND(AVG(traffic_volume_total), 2)     AS avg_volume,
    MAX(traffic_volume_total)               AS max_volume
FROM traffic_hourly
GROUP BY hour_of_day_utc
ORDER BY hour_of_day_utc;
