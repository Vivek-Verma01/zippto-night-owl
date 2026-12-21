-- Q1
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2
SELECT RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank, city,
       ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM orders WHERE since_launch = 1
GROUP BY city ORDER BY rank;

-- Q3
SELECT ROUND(100.0 * SUM(hour_band = 'Night') / COUNT(*), 6) AS night_share_pct
FROM orders WHERE since_launch = 1;

-- Q4
SELECT hour_band, ROUND(AVG(gmv), 6) AS aov_inr
FROM orders WHERE since_launch = 1 GROUP BY hour_band;

-- Q5
SELECT hour_band, ROUND(100.0 * AVG(on_time), 6) AS on_time_pct
FROM orders WHERE since_launch = 1 GROUP BY hour_band;

-- Q6
WITH band AS (
    SELECT hour_band, COUNT(*) AS n, SUM(variable_cm) AS before_store_cost
    FROM orders WHERE since_launch = 1 GROUP BY hour_band
)
SELECT hour_band, ROUND((before_store_cost -
    CASE WHEN hour_band = 'Night' THEN (SELECT SUM(store_cost) FROM store_nights)
         ELSE 0 END) / n, 6) AS cm_per_order_inr
FROM band;

-- Q7
WITH night AS (
    SELECT city, COUNT(*) AS n, SUM(variable_cm) AS before_store_cost
    FROM orders WHERE since_launch = 1 AND hour_band = 'Night' GROUP BY city
), costs AS (
    SELECT city, SUM(store_cost) AS store_cost FROM store_nights GROUP BY city
)
SELECT night.city, ROUND((before_store_cost - store_cost) / n, 6) AS cm_per_order_inr
FROM night JOIN costs USING (city) ORDER BY cm_per_order_inr LIMIT 1;

-- Q8
WITH users AS (
    SELECT customer_id, COUNT(*) AS n FROM orders
    WHERE since_launch = 1 AND hour_band = 'Night' GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers, SUM(n >= 2) AS repeat_customers,
       ROUND(100.0 * AVG(n >= 2), 6) AS repeat_pct FROM users;

-- Q9
SELECT hour_band, ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 6) AS refund_pct
FROM orders WHERE since_launch = 1 GROUP BY hour_band;

-- Q10
SELECT CAST(value AS INTEGER) AS duplicate_rows_removed
FROM audit WHERE metric = 'duplicate_rows_removed';

-- Q11
SELECT CAST(value AS INTEGER) AS raw_utc_rows
FROM audit WHERE metric = 'raw_utc_rows';

-- Q12
WITH user_orders AS (
    SELECT customer_id, COUNT(*) AS n FROM orders
    WHERE since_launch = 1 AND hour_band = 'Night' GROUP BY customer_id
), groups AS (
    SELECT experiment_group, COUNT(*) AS assigned_users, SUM(COALESCE(n, 0)) AS night_orders,
           AVG(COALESCE(n, 0)) AS orders_per_user
    FROM assigned_users LEFT JOIN user_orders USING (customer_id)
    GROUP BY experiment_group
)
SELECT *, ROUND(100.0 * (orders_per_user /
    (SELECT orders_per_user FROM groups WHERE experiment_group = 'control') - 1), 6) AS lift_vs_control_pct
FROM groups ORDER BY experiment_group;
