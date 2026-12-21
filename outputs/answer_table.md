# Business questions and queries

## Q1. Delivered orders after cleaning

delivered_orders: 316,981

```sql
SELECT COUNT(*) AS delivered_orders FROM orders;
```

## Q2. Ranked net GMV by city

rank: 1; city: Bengaluru; net_gmv_inr: 32,123,771.74

rank: 2; city: Mumbai; net_gmv_inr: 29,164,027.49

rank: 3; city: Gurugram; net_gmv_inr: 17,017,372.66

rank: 4; city: Hyderabad; net_gmv_inr: 16,815,852.52

```sql
SELECT RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank, city,
       ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM orders WHERE since_launch = 1
GROUP BY city ORDER BY rank;
```

## Q3. Night share of orders (%)

night_share_pct: 16.890391

```sql
SELECT ROUND(100.0 * SUM(hour_band = 'Night') / COUNT(*), 6) AS night_share_pct
FROM orders WHERE since_launch = 1;
```

## Q4. AOV by hour band

hour_band: Day; aov_inr: 575.300771

hour_band: Night; aov_inr: 475.075972

```sql
SELECT hour_band, ROUND(AVG(gmv), 6) AS aov_inr
FROM orders WHERE since_launch = 1 GROUP BY hour_band;
```

## Q5. On-time percentage by hour band

hour_band: Day; on_time_pct: 66.584016

hour_band: Night; on_time_pct: 80.31217

```sql
SELECT hour_band, ROUND(100.0 * AVG(on_time), 6) AS on_time_pct
FROM orders WHERE since_launch = 1 GROUP BY hour_band;
```

## Q6. CM per order by hour band

hour_band: Day; cm_per_order_inr: 97.174278

hour_band: Night; cm_per_order_inr: -21.521775

```sql
WITH band AS (
    SELECT hour_band, COUNT(*) AS n, SUM(variable_cm) AS before_store_cost
    FROM orders WHERE since_launch = 1 GROUP BY hour_band
)
SELECT hour_band, ROUND((before_store_cost -
    CASE WHEN hour_band = 'Night' THEN (SELECT SUM(store_cost) FROM store_nights)
         ELSE 0 END) / n, 6) AS cm_per_order_inr
FROM band;
```

## Q7. City with lowest night CM per order

city: Hyderabad; cm_per_order_inr: -52.143089

```sql
WITH night AS (
    SELECT city, COUNT(*) AS n, SUM(variable_cm) AS before_store_cost
    FROM orders WHERE since_launch = 1 AND hour_band = 'Night' GROUP BY city
), costs AS (
    SELECT city, SUM(store_cost) AS store_cost FROM store_nights GROUP BY city
)
SELECT night.city, ROUND((before_store_cost - store_cost) / n, 6) AS cm_per_order_inr
FROM night JOIN costs USING (city) ORDER BY cm_per_order_inr LIMIT 1;
```

## Q8. Night repeat rate

night_customers: 8,968; repeat_customers: 7,687; repeat_pct: 85.715879

```sql
WITH users AS (
    SELECT customer_id, COUNT(*) AS n FROM orders
    WHERE since_launch = 1 AND hour_band = 'Night' GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers, SUM(n >= 2) AS repeat_customers,
       ROUND(100.0 * AVG(n >= 2), 6) AS repeat_pct FROM users;
```

## Q9. Refund rate by hour band

hour_band: Day; refund_pct: 1.810398

hour_band: Night; refund_pct: 2.718752

```sql
SELECT hour_band, ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 6) AS refund_pct
FROM orders WHERE since_launch = 1 GROUP BY hour_band;
```

## Q10. Duplicate rows removed

duplicate_rows_removed: 3,702

```sql
SELECT CAST(value AS INTEGER) AS duplicate_rows_removed
FROM audit WHERE metric = 'duplicate_rows_removed';
```

## Q11. Raw rows with UTC stamps

raw_utc_rows: 102,224

```sql
SELECT CAST(value AS INTEGER) AS raw_utc_rows
FROM audit WHERE metric = 'raw_utc_rows';
```

## Q12. Night orders per assigned user and lift

experiment_group: control; assigned_users: 20,902; night_orders: 13,589; orders_per_user: 0.650129; lift_vs_control_pct: 0

experiment_group: free_delivery; assigned_users: 21,098; night_orders: 15,754; orders_per_user: 0.746706; lift_vs_control_pct: 14.854998

```sql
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
```
