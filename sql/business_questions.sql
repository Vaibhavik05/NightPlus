-- NightPulse: the 12 business questions, in DuckDB SQL, straight from the raw CSVs.
-- Run from the repository root:  python scripts/run_sql.py
-- Night = 00:00-03:59 IST. Since launch = ts >= 2026-09-28 00:00 IST.

-- name: setup
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv', header=true, types={'created_at':'VARCHAR'});
CREATE OR REPLACE TABLE stores AS SELECT * FROM read_csv('data/raw/stores.csv', header=true);
CREATE OR REPLACE TABLE experiment AS SELECT * FROM read_csv('data/raw/experiment_assignment.csv', header=true);
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv('data/raw/cost_rider_by_hour.csv', header=true);

-- One row per order_id, IST timestamps, canonical city, no test orders.
CREATE OR REPLACE TABLE clean_rows AS
SELECT order_id, customer_id, store_id, status, gmv, discount, delivery_fee, promised_minutes, delivered_minutes,
       CASE WHEN created_at LIKE '%Z'
            THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL '5 hours 30 minutes'
            ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END AS ts_ist,
       CASE WHEN lower(trim(city)) IN ('bengaluru','bangalore','blr') THEN 'Bengaluru'
            WHEN lower(trim(city)) IN ('mumbai','bombay') THEN 'Mumbai'
            WHEN lower(trim(city)) IN ('gurugram','gurgaon') THEN 'Gurugram'
            WHEN lower(trim(city)) IN ('hyderabad','hyd') THEN 'Hyderabad' END AS city
FROM raw_orders
WHERE NOT is_test
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system) = 1;

CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id, -sum(gmv) AS refund_amount
FROM clean_rows WHERE status = 'REFUNDED' GROUP BY 1;

CREATE OR REPLACE TABLE delivered AS
SELECT c.*, coalesce(r.refund_amount, 0) AS refund_amount,
       hour(c.ts_ist) < 4 AS is_night,
       c.ts_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch
FROM clean_rows c LEFT JOIN refunds r USING (order_id)
WHERE c.status = 'DELIVERED';

-- Fixed night cost: every night-enabled store x every night since launch.
CREATE OR REPLACE TABLE night_cost AS
SELECT (SELECT count(*) FROM stores WHERE night_enabled)
       * (SELECT count(DISTINCT CAST(ts_ist AS DATE)) FROM delivered WHERE since_launch)
       * 2300.0 AS total_cost;

CREATE OR REPLACE TABLE economics AS
SELECT d.*,
       0.22 * (gmv - discount) + delivery_fee AS net_revenue,
       rc.rider_cost_per_order AS rider_cost,
       7.0 AS packaging_cost,
       CASE WHEN is_night THEN (SELECT total_cost FROM night_cost)
                               / count(*) FILTER (WHERE is_night) OVER () ELSE 0 END AS store_cost
FROM delivered d JOIN rider_cost rc ON rc.hour = hour(d.ts_ist)
WHERE since_launch;

-- name: q1
SELECT count(*) AS delivered_orders FROM delivered;

-- name: q2
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS rank, city,
       round(sum(gmv - refund_amount), 2) AS net_gmv
FROM delivered WHERE since_launch GROUP BY city ORDER BY rank;

-- name: q3
SELECT round(100.0 * avg(is_night::INT), 2) AS night_share_pct FROM delivered WHERE since_launch;

-- name: q4
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov
FROM delivered WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- name: q5
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * avg((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct
FROM delivered WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- name: q6
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(avg(net_revenue - rider_cost - packaging_cost - store_cost), 2) AS contribution_per_order
FROM economics GROUP BY is_night ORDER BY is_night DESC;

-- name: q7
WITH nights AS (SELECT count(DISTINCT CAST(ts_ist AS DATE)) AS n FROM delivered WHERE since_launch),
city_cost AS (SELECT city, count(*) * (SELECT n FROM nights) * 2300.0 AS fixed_cost
              FROM stores WHERE night_enabled GROUP BY city)
SELECT e.city,
       round((sum(net_revenue - rider_cost - packaging_cost) - any_value(c.fixed_cost)) / count(*), 2)
           AS night_contribution_per_order
FROM economics e JOIN city_cost c USING (city)
WHERE is_night GROUP BY e.city ORDER BY night_contribution_per_order;

-- name: q8
WITH per_customer AS (
  SELECT customer_id, count(*) AS night_orders FROM delivered
  WHERE since_launch AND is_night GROUP BY customer_id)
SELECT count(*) AS night_customers, count(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
       round(100.0 * count(*) FILTER (WHERE night_orders >= 2) / count(*), 2) AS night_repeat_rate_pct
FROM per_customer;

-- name: q9
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct
FROM delivered WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- name: q10
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;

-- name: q11
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- name: q12
WITH users AS (SELECT experiment_group, count(*) AS assigned_users FROM experiment GROUP BY 1),
orders AS (SELECT e.experiment_group, count(*) AS night_orders
           FROM delivered d JOIN experiment e USING (customer_id)
           WHERE d.since_launch AND d.is_night GROUP BY 1),
rates AS (SELECT experiment_group, assigned_users, night_orders,
                 night_orders * 1.0 / assigned_users AS per_user
          FROM users JOIN orders USING (experiment_group))
SELECT experiment_group, assigned_users, night_orders, round(per_user, 4) AS night_orders_per_user,
       round(100 * (per_user / max(per_user) FILTER (WHERE experiment_group = 'control') OVER () - 1), 2) AS lift_pct
FROM rates ORDER BY experiment_group DESC;
