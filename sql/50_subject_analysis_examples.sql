/* ============================================================
   50_subject_analysis_examples.sql
   面向主题的分析示例查询（只读，不修改任何表）
   主题域：用户 / 商品 / 流量 / 转化（定义见 03_概念设计.md 3.6 与
           06_面向主题分析与建模方法.md 第 1 节）
   说明：
     - 主题内查询优先读取 DWS/ADS 预聚合表；
     - 跨主题查询通过一致性维度键（user_id / category_id / hour_key / dt）
       关联 DWD 星型模型与 DWS 汇总表，口径统一。
   ============================================================ */
USE taobao_dw;
GO

/* ---------- 1. 用户主题：RFM 用户分层 ---------- */
SELECT segment_order, segment_name, user_cnt, user_ratio, avg_behavior, avg_buy
FROM ads.user_segment
ORDER BY segment_order;
GO

/* ---------- 1b. 用户主题：复购概览与购买次数分布 ---------- */
SELECT buyer_uv, repurchase_uv, repurchase_rate, avg_buy_cnt_per_buyer,
       repeat_buyers_ge3, repeat_buyers_ge3_rate
FROM ads.repurchase_summary;

SELECT bucket_order, buy_cnt_bucket, user_cnt
FROM ads.repurchase_dist
ORDER BY bucket_order;
GO

/* ---------- 2. 商品主题：类目 KPI Top 10 ---------- */
SELECT TOP 10 rank_no, category_id, pv_cnt, uv, buy_cnt, buyer_uv,
       conversion_rate, pv_share
FROM ads.category_kpi
ORDER BY rank_no;
GO

/* ---------- 2b. 商品主题：加购未购商品（定向召回线索） ---------- */
SELECT TOP 10 rank_no, item_id, category_id, cart_uv, buyer_uv,
       abandon_uv, cart_to_buy_rate
FROM ads.cart_no_buy_items
ORDER BY rank_no;
GO

/* ---------- 3. 流量主题：24 小时趋势与星期趋势 ---------- */
SELECT hour_key, pv_cnt, buy_cnt, uv, buyer_uv, pv_share, conversion_rate
FROM ads.hour_trend
ORDER BY hour_key;

SELECT weekday_num, weekday_name, pv_cnt, buy_cnt, uv, buyer_uv, conversion_rate
FROM ads.weekday_trend
ORDER BY weekday_num;
GO

/* ---------- 4. 转化主题：整体到达口径漏斗 ---------- */
SELECT step_no, step_name, user_cnt, conv_from_prev, conv_from_first
FROM ads.funnel_overall
ORDER BY step_no;
GO

/* ---------- 5. 跨主题（商品 × 转化）：高流量低转化类目 ---------- */
SELECT TOP 10 category_id, pv_cnt, buyer_uv, conversion_rate
FROM ads.category_kpi
WHERE pv_cnt >= (SELECT AVG(pv_cnt) FROM ads.category_kpi)
ORDER BY conversion_rate ASC;
GO

/* ---------- 6. 跨主题（流量 × 转化）：各时段转化率对比 ---------- */
SELECT hour_key, pv_cnt, buyer_uv, conversion_rate
FROM ads.hour_trend
WHERE buyer_uv IS NOT NULL
ORDER BY conversion_rate DESC;
GO

/* ---------- 7. 跨主题（用户 × 商品）：各用户分层最偏好类目 Top 3 ----------
   基于 DWD 星型模型：事实表按 user_id / category_id 两个一致性维度键
   关联 dim_user 与 dim_category，画像属性不参与度量求和。          */
WITH user_category AS (
    SELECT u.user_segment,
           c.category_id,
           SUM(f.behavior_cnt) AS behavior_cnt
    FROM dwd.fact_user_behavior AS f
    JOIN dwd.dim_user      AS u ON f.user_id = u.user_id
    JOIN dwd.dim_category  AS c ON f.category_id = c.category_id
    GROUP BY u.user_segment, c.category_id
), ranked AS (
    SELECT user_segment, category_id, behavior_cnt,
           ROW_NUMBER() OVER (PARTITION BY user_segment ORDER BY behavior_cnt DESC) AS rn
    FROM user_category
)
SELECT user_segment, rn, category_id, behavior_cnt
FROM ranked
WHERE rn <= 3
ORDER BY user_segment, rn;
GO
