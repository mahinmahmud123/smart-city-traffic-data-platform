-- Q4: Daily NYC TLC trips (SCTP / tlc_trips_clean)
-- This is taxi-trip demand, not a road-sensor vehicle count.
SELECT
    pickup_date,
    COUNT(*)                                AS trips,
    ROUND(AVG(trip_distance), 3)            AS avg_distance_miles,
    ROUND(SUM(total_amount), 2)             AS total_amount_usd
FROM tlc_trips
GROUP BY pickup_date
ORDER BY pickup_date;
