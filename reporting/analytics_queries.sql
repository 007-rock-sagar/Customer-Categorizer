-- =============================================================================
-- Customer Categorizer - Marketing Analytics SQL Suite (SQLite)
-- =============================================================================
-- Source table : customer_segments (built by scripts/build_reporting_db.py)
-- Purpose      : Reusable analytical queries powering BI reporting, KPI exports,
--                and executive dashboards (Tableau / SQLite).
-- =============================================================================


-- @name: segment_share
-- 1. Segment Size & Percentage Share of Total Customers
-- Uses a CTE to compute the overall customer count and joins per-segment totals.
WITH total_base AS (
    SELECT COUNT(*) AS total_customers
    FROM customer_segments
)
SELECT
    cs.cluster_id,
    cs.persona_name,
    COUNT(*) AS customer_count,
    ROUND(100.0 * COUNT(*) / tb.total_customers, 2) AS pct_share_of_customers,
    ROUND(SUM(cs.total_spending), 2) AS total_segment_revenue,
    ROUND(
        100.0 * SUM(cs.total_spending)
        / NULLIF((SELECT SUM(total_spending) FROM customer_segments), 0),
        2
    ) AS pct_share_of_revenue
FROM customer_segments cs
CROSS JOIN total_base tb
GROUP BY cs.cluster_id, cs.persona_name, tb.total_customers
ORDER BY cs.cluster_id;


-- @name: segment_averages
-- 2. Average Demographic, Behavioral & Transactional KPIs per Segment
SELECT
    cluster_id,
    persona_name,
    -- Demographics
    ROUND(AVG(age), 1) AS avg_age,
    ROUND(AVG(education), 2) AS avg_education_level,
    ROUND(100.0 * AVG(marital_status), 1) AS pct_partnered,
    ROUND(100.0 * AVG(parental_status), 1) AS pct_parents,
    ROUND(AVG(children), 2) AS avg_children,
    ROUND(AVG(income), 2) AS avg_income,
    -- Tenure & Recency
    ROUND(AVG(days_as_customer), 0) AS avg_days_as_customer,
    ROUND(AVG(recency), 1) AS avg_recency_days,
    -- Category Spending
    ROUND(AVG(total_spending), 2) AS avg_total_spending,
    ROUND(AVG(wines), 2) AS avg_wines,
    ROUND(AVG(meat), 2) AS avg_meat,
    ROUND(AVG(fish), 2) AS avg_fish,
    ROUND(AVG(fruits), 2) AS avg_fruits,
    ROUND(AVG(sweets), 2) AS avg_sweets,
    ROUND(AVG(gold), 2) AS avg_gold,
    -- Channel & Promotion Behavior
    ROUND(AVG(web), 2) AS avg_web_purchases,
    ROUND(AVG(catalog), 2) AS avg_catalog_purchases,
    ROUND(AVG(store), 2) AS avg_store_purchases,
    ROUND(AVG(discount_purchases), 2) AS avg_discount_purchases,
    ROUND(AVG(total_promo), 2) AS avg_promo_accepted,
    ROUND(AVG(num_web_visits_month), 2) AS avg_web_visits_month
FROM customer_segments
GROUP BY cluster_id, persona_name
ORDER BY avg_total_spending DESC;


-- @name: top_decile_customers
-- 3. High-Value Customer Ranking & Top Decile Identification Within Each Segment
-- Uses RANK() and NTILE(10) window functions partitioned by cluster_id.
WITH ranked_customers AS (
    SELECT
        customer_id,
        cluster_id,
        persona_name,
        age,
        education_label,
        marital_status_label,
        children,
        ROUND(income, 2) AS income,
        ROUND(total_spending, 2) AS total_spending,
        recency,
        (web + catalog + store) AS total_channel_purchases,
        total_promo,
        RANK() OVER (
            PARTITION BY cluster_id
            ORDER BY total_spending DESC, income DESC
        ) AS segment_spend_rank,
        NTILE(10) OVER (
            PARTITION BY cluster_id
            ORDER BY total_spending DESC, income DESC
        ) AS segment_spend_decile
    FROM customer_segments
)
SELECT
    customer_id,
    cluster_id,
    persona_name,
    age,
    education_label,
    marital_status_label,
    children,
    income,
    total_spending,
    recency,
    total_channel_purchases,
    total_promo,
    segment_spend_rank,
    segment_spend_decile
FROM ranked_customers
WHERE segment_spend_decile = 1
ORDER BY cluster_id, segment_spend_rank
LIMIT 60;


-- @name: segment_kpis
-- 4. Executive Summary Table (BI Reporting & SLA Dashboard Export)
-- Combines size, revenue contribution, top-decile threshold, channel mix,
-- and campaign engagement metrics in a single BI-ready table.
WITH base_totals AS (
    SELECT
        COUNT(*) AS total_customers,
        SUM(total_spending) AS total_revenue
    FROM customer_segments
),
decile_thresholds AS (
    SELECT
        cluster_id,
        MIN(total_spending) AS top_decile_min_spend,
        AVG(total_spending) AS top_decile_avg_spend
    FROM (
        SELECT
            cluster_id,
            total_spending,
            NTILE(10) OVER (
                PARTITION BY cluster_id
                ORDER BY total_spending DESC, income DESC
            ) AS spend_decile
        FROM customer_segments
    )
    WHERE spend_decile = 1
    GROUP BY cluster_id
)
SELECT
    cs.cluster_id,
    cs.persona_name,
    COUNT(*) AS customer_count,
    ROUND(100.0 * COUNT(*) / bt.total_customers, 2) AS pct_customer_share,
    ROUND(SUM(cs.total_spending), 2) AS total_revenue,
    ROUND(100.0 * SUM(cs.total_spending) / NULLIF(bt.total_revenue, 0), 2) AS pct_revenue_share,
    ROUND(AVG(cs.total_spending), 2) AS avg_total_spending,
    ROUND(dt.top_decile_min_spend, 2) AS top_decile_min_spend,
    ROUND(dt.top_decile_avg_spend, 2) AS top_decile_avg_spend,
    ROUND(AVG(cs.income), 2) AS avg_income,
    ROUND(AVG(cs.age), 1) AS avg_age,
    ROUND(AVG(cs.children), 2) AS avg_children,
    ROUND(100.0 * AVG(cs.parental_status), 1) AS pct_parents,
    ROUND(AVG(cs.recency), 1) AS avg_recency_days,
    ROUND(AVG(cs.days_as_customer), 0) AS avg_tenure_days,
    ROUND(AVG(cs.wines), 2) AS avg_wine_spend,
    ROUND(AVG(cs.meat), 2) AS avg_meat_spend,
    ROUND(AVG(cs.web + cs.catalog + cs.store), 2) AS avg_total_purchases,
    ROUND(AVG(cs.web), 2) AS avg_web_purchases,
    ROUND(AVG(cs.catalog), 2) AS avg_catalog_purchases,
    ROUND(AVG(cs.store), 2) AS avg_store_purchases,
    ROUND(AVG(cs.discount_purchases), 2) AS avg_discount_purchases,
    ROUND(AVG(cs.num_web_visits_month), 2) AS avg_web_visits_month,
    ROUND(100.0 * AVG(CASE WHEN cs.total_promo > 0 THEN 1.0 ELSE 0.0 END), 2) AS pct_promo_responders,
    ROUND(AVG(cs.pca1), 3) AS centroid_pca1,
    ROUND(AVG(cs.pca2), 3) AS centroid_pca2
FROM customer_segments cs
CROSS JOIN base_totals bt
JOIN decile_thresholds dt
    ON cs.cluster_id = dt.cluster_id
GROUP BY
    cs.cluster_id,
    cs.persona_name,
    bt.total_customers,
    bt.total_revenue,
    dt.top_decile_min_spend,
    dt.top_decile_avg_spend
ORDER BY cs.cluster_id;
