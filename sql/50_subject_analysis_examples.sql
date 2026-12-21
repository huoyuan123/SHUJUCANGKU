-- 选择目标数仓数据库后执行。只读，三个结果集依次供看板的用户、类目、时段分析使用。
-- 一、用户 × 商品。用户画像为全周期快照，以原始行为次数排名，保留并列时的确定顺序。
WITH counts AS (
    SELECT u.user_segment, f.category_id,
           SUM(CONVERT(bigint, f.behavior_cnt)) AS behavior_cnt,
           COUNT(DISTINCT f.user_id) AS active_uv,
           SUM(CASE WHEN f.behavior_code = 'buy' THEN CONVERT(bigint, f.behavior_cnt) ELSE 0 END) AS buy_cnt
    FROM dwd.fact_user_behavior AS f
    JOIN dwd.dim_user AS u ON u.user_id = f.user_id
    GROUP BY u.user_segment, f.category_id
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY user_segment ORDER BY behavior_cnt DESC, category_id) AS rn,
           SUM(behavior_cnt) OVER (PARTITION BY user_segment) AS segment_total
    FROM counts
)
SELECT s.segment_order, r.user_segment, r.rn, r.category_id, r.behavior_cnt,
       r.active_uv, r.buy_cnt, r.segment_total
FROM ranked AS r
JOIN ads.user_segment AS s ON s.segment_name = r.user_segment
WHERE r.rn <= 3
ORDER BY s.segment_order, r.rn;

-- 二、商品 × 转化。先选全库 PV 前 100 类目，在其中筛出 PV 不低于均值且购买率低于均值的类目。
-- 两个基准均为类目等权均值；按购买率从低到高取前十，避免整数平均截断。
WITH popular AS (
    SELECT TOP (100) category_id, pv_cnt, uv, buyer_uv,
           CAST(buyer_uv AS decimal(19,8)) / NULLIF(uv, 0) AS buyer_rate
    FROM dws.category_period_agg
    WHERE uv > 0
    ORDER BY pv_cnt DESC, category_id
), benchmarks AS (
    SELECT *, AVG(CAST(pv_cnt AS decimal(19,4))) OVER () AS avg_pv,
           AVG(buyer_rate) OVER () AS avg_rate
    FROM popular
)
SELECT TOP (10) category_id, pv_cnt, uv, buyer_uv, buyer_rate, avg_pv, avg_rate
FROM benchmarks
WHERE pv_cnt >= avg_pv AND buyer_rate < avg_rate
ORDER BY buyer_rate, pv_cnt DESC, category_id;

-- 三、流量 × 转化。按小时分别去重，比较流量高峰和购买率高峰。
SELECT hour_key, pv_cnt, uv, buyer_uv,
       CAST(buyer_uv AS decimal(19,8)) / NULLIF(uv, 0) AS buyer_rate
FROM dws.hour_agg
ORDER BY hour_key;
