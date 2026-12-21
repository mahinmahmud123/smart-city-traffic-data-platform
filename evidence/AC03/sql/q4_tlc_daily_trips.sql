SELECT pickup_date,
                       COUNT(*) AS trips,
                       ROUND(AVG(trip_distance), 3) AS avg_distance_miles,
                       ROUND(SUM(total_amount), 2) AS total_amount_usd
                FROM tlc_trips
                GROUP BY pickup_date
                ORDER BY pickup_date
