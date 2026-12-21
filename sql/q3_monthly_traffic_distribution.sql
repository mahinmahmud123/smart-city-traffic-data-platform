-- Q3: Monthly traffic distribution (SCTP / traffic_hourly_v1)
-- Months are recorded UTC months derived from the fixed CST interpretation.
SELECT
    DATE_TRUNC('month', window_start_utc)   AS month_start,
    COUNT(*)                                AS observations,
    ROUND(AVG(traffic_volume_total), 2)     AS avg_volume,
    SUM(traffic_volume_total)               AS total_volume
FROM traffic_hourly
GROUP BY DATE_TRUNC('month', window_start_utc)
ORDER BY month_start;
