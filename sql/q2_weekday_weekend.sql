-- Q2: Weekday vs weekend average volume (SCTP / traffic_features_v1)
-- day_of_week_utc uses ISO numbering: Monday=1 ... Sunday=7.
SELECT
    CASE WHEN day_of_week_utc IN (6, 7) THEN 'weekend' ELSE 'weekday' END AS day_class,
    COUNT(*)                                AS observations,
    ROUND(AVG(traffic_volume_target), 2)    AS avg_volume
FROM traffic_features
GROUP BY CASE WHEN day_of_week_utc IN (6, 7) THEN 'weekend' ELSE 'weekday' END
ORDER BY day_class;
