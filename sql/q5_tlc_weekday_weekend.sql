-- Q5: Weekday vs weekend NYC TLC trips (SCTP / tlc_trips_clean)
-- dayofweek() returns 1=Sunday ... 7=Saturday in Spark SQL.
SELECT
    CASE
        WHEN dayofweek(pickup_date) IN (1, 7) THEN 'weekend'
        ELSE 'weekday'
    END                                     AS day_class,
    COUNT(*)                                AS trips,
    ROUND(AVG(trip_distance), 3)            AS avg_distance_miles
FROM tlc_trips
GROUP BY
    CASE
        WHEN dayofweek(pickup_date) IN (1, 7) THEN 'weekend'
        ELSE 'weekday'
    END
ORDER BY day_class;
