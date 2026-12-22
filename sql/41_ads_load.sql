/* ============================================================
   41_ads_load.sql — ADS 层应用宽表加工
   输入：DWS 层主题汇总 + DWD 维度
   输出：看板直接消费的 KPI 宽表
   ============================================================ */
USE taobao_dw;
GO
SET NOCOUNT ON;
GO

/* ---------- 1. 大盘日报 ---------- */
TRUNCATE TABLE ads.overview_daily;
INSERT INTO ads.overview_daily WITH (TABLOCK)
(dt, dt_label, weekday_name, pv_cnt, behavior_cnt, uv, buyer_uv, buy_cnt, pv_per_uv, buyer_rate)
SELECT
    u.dt,
    CONVERT(NVARCHAR(20), u.dt, 23),
    d.weekday_name,
    u.pv_cnt,
    u.behavior_cnt,
    u.uv,
    u.buyer_uv,
    u.buy_cnt,
    CAST(u.pv_cnt AS DECIMAL(18,2)) / NULLIF(u.uv, 0),
    CAST(u.buyer_uv AS DECIMAL(18,4)) / NULLIF(u.uv, 0)
FROM
(
    SELECT
        dt,
        SUM(pv_cnt)                                      AS pv_cnt,
        SUM(behavior_cnt)                                AS behavior_cnt,
        COUNT(*)                                         AS uv,
        SUM(CASE WHEN buy_cnt > 0 THEN 1 ELSE 0 END)     AS buyer_uv,
        SUM(buy_cnt)                                     AS buy_cnt
    FROM dws.user_day_agg
    GROUP BY dt
) u
JOIN dwd.dim_date d ON d.full_date = u.dt;
GO

/* ---------- 2. 整体漏斗（到达口径：逐层嵌套，转化率 <= 1） ---------- */
TRUNCATE TABLE ads.funnel_overall;
;WITH s AS
(
    SELECT
        SUM(CASE WHEN pv_cnt > 0 THEN 1 ELSE 0 END) AS pv_uv,
        SUM(CASE WHEN pv_cnt > 0 AND (fav_cnt > 0 OR cart_cnt > 0 OR buy_cnt > 0) THEN 1 ELSE 0 END) AS fav_uv,
        SUM(CASE WHEN pv_cnt > 0 AND (cart_cnt > 0 OR buy_cnt > 0) THEN 1 ELSE 0 END) AS cart_uv,
        SUM(CASE WHEN pv_cnt > 0 AND buy_cnt > 0 THEN 1 ELSE 0 END) AS buy_uv
    FROM dws.user_period_agg
)
INSERT INTO ads.funnel_overall (step_no, step_name, user_cnt, conv_from_prev, conv_from_first)
SELECT 1, N'浏览', pv_uv,   NULL,
       CAST(pv_uv AS DECIMAL(18,4)) / NULLIF(pv_uv, 0)
FROM s
UNION ALL
SELECT 2, N'收藏及更深', fav_uv,
       CAST(fav_uv AS DECIMAL(18,4)) / NULLIF(pv_uv, 0),
       CAST(fav_uv AS DECIMAL(18,4)) / NULLIF(pv_uv, 0)
FROM s
UNION ALL
SELECT 3, N'加购及更深', cart_uv,
       CAST(cart_uv AS DECIMAL(18,4)) / NULLIF(fav_uv, 0),
       CAST(cart_uv AS DECIMAL(18,4)) / NULLIF(pv_uv, 0)
FROM s
UNION ALL
SELECT 4, N'购买', buy_uv,
       CAST(buy_uv AS DECIMAL(18,4)) / NULLIF(cart_uv, 0),
       CAST(buy_uv AS DECIMAL(18,4)) / NULLIF(pv_uv, 0)
FROM s;
GO

/* ---------- 3. 日漏斗 ---------- */
TRUNCATE TABLE ads.funnel_daily;
INSERT INTO ads.funnel_daily WITH (TABLOCK)
(dt, pv_uv, fav_uv, cart_uv, buy_uv, pv_to_fav, fav_to_cart, cart_to_buy, pv_to_buy)
SELECT
    dt, pv_uv, fav_uv, cart_uv, buy_uv,
    CAST(fav_uv  AS DECIMAL(18,4)) / NULLIF(pv_uv, 0),
    CAST(cart_uv AS DECIMAL(18,4)) / NULLIF(fav_uv, 0),
    CAST(buy_uv  AS DECIMAL(18,4)) / NULLIF(cart_uv, 0),
    CAST(buy_uv  AS DECIMAL(18,4)) / NULLIF(pv_uv, 0)
FROM dws.funnel_day_agg;
GO

/* ---------- 4. 次日留存 ---------- */
TRUNCATE TABLE ads.retention_daily;
;WITH last_day AS (SELECT MAX(dt) AS max_dt FROM dws.user_day_agg)
INSERT INTO ads.retention_daily WITH (TABLOCK)
(dt, active_uv, next_day_active_uv, retention_rate)
SELECT
    a.dt,
    COUNT(*)                       AS active_uv,
    COUNT(b.user_id)               AS next_day_active_uv,
    CAST(COUNT(b.user_id) AS DECIMAL(18,4)) / NULLIF(COUNT(*), 0)
FROM dws.user_day_agg a
CROSS JOIN last_day l
LEFT JOIN dws.user_day_agg b
       ON b.user_id = a.user_id
      AND b.dt = DATEADD(DAY, 1, a.dt)
WHERE a.dt < l.max_dt
GROUP BY a.dt;
GO

/* ---------- 5. 复购概览 ---------- */
TRUNCATE TABLE ads.repurchase_summary;
;WITH b AS
(
    SELECT
        COUNT(*)                                                   AS buyer_uv,
        SUM(CASE WHEN buy_cnt >= 2 THEN 1 ELSE 0 END)              AS repurchase_uv,
        SUM(buy_cnt)                                               AS total_buy_cnt,
        SUM(CASE WHEN buy_cnt >= 3 THEN 1 ELSE 0 END)              AS repeat_buyers_ge3
    FROM dws.user_period_agg
    WHERE buy_cnt > 0
)
INSERT INTO ads.repurchase_summary
(buyer_uv, repurchase_uv, repurchase_rate, avg_buy_cnt_per_buyer, repeat_buyers_ge3, repeat_buyers_ge3_rate)
SELECT
    buyer_uv,
    repurchase_uv,
    CAST(repurchase_uv AS DECIMAL(18,4)) / NULLIF(buyer_uv, 0),
    CAST(total_buy_cnt AS DECIMAL(18,2)) / NULLIF(buyer_uv, 0),
    repeat_buyers_ge3,
    CAST(repeat_buyers_ge3 AS DECIMAL(18,4)) / NULLIF(buyer_uv, 0)
FROM b;
GO

/* ---------- 6. 购买次数分布 ---------- */
TRUNCATE TABLE ads.repurchase_dist;
INSERT INTO ads.repurchase_dist WITH (TABLOCK)
(buy_cnt_bucket, bucket_order, user_cnt)
SELECT
    bucket,
    bucket_order,
    COUNT(*)
FROM
(
    SELECT
        CASE
            WHEN buy_cnt = 1 THEN N'1 次'
            WHEN buy_cnt = 2 THEN N'2 次'
            WHEN buy_cnt = 3 THEN N'3 次'
            WHEN buy_cnt BETWEEN 4 AND 5 THEN N'4-5 次'
            WHEN buy_cnt BETWEEN 6 AND 9 THEN N'6-9 次'
            ELSE N'10 次及以上'
        END AS bucket,
        CASE
            WHEN buy_cnt = 1 THEN 1
            WHEN buy_cnt = 2 THEN 2
            WHEN buy_cnt = 3 THEN 3
            WHEN buy_cnt BETWEEN 4 AND 5 THEN 4
            WHEN buy_cnt BETWEEN 6 AND 9 THEN 5
            ELSE 6
        END AS bucket_order
    FROM dws.user_period_agg
    WHERE buy_cnt > 0
) x
GROUP BY bucket, bucket_order;
GO

/* ---------- 7. 热门商品 TopN ---------- */
TRUNCATE TABLE ads.top_items;
INSERT INTO ads.top_items WITH (TABLOCK)
(rank_no, item_id, category_id, pv_cnt, cart_cnt, buy_cnt, buyer_uv, conversion_rate)
SELECT
    ROW_NUMBER() OVER (ORDER BY buy_cnt DESC, pv_cnt DESC) AS rank_no,
    item_id, category_id, pv_cnt, cart_cnt, buy_cnt, buyer_uv,
    CAST(buy_cnt AS DECIMAL(18,4)) / NULLIF(pv_cnt, 0)
FROM
(
    SELECT TOP (100)
        item_id, category_id, pv_cnt, cart_cnt, buy_cnt, buyer_uv
    FROM dws.item_period_agg
    ORDER BY buy_cnt DESC, pv_cnt DESC
) t;
GO

/* ---------- 8. 热门类目 ---------- */
TRUNCATE TABLE ads.category_kpi;
INSERT INTO ads.category_kpi WITH (TABLOCK)
(rank_no, category_id, pv_cnt, uv, buy_cnt, buyer_uv, conversion_rate, pv_share)
SELECT
    ROW_NUMBER() OVER (ORDER BY pv_cnt DESC) AS rank_no,
    category_id, pv_cnt, uv, buy_cnt, buyer_uv,
    CAST(buyer_uv AS DECIMAL(18,4)) / NULLIF(uv, 0),
    CAST(pv_cnt AS DECIMAL(18,4)) / NULLIF((SELECT SUM(pv_cnt) FROM dws.category_period_agg), 0)
FROM
(
    SELECT TOP (100) category_id, pv_cnt, uv, buy_cnt, buyer_uv
    FROM dws.category_period_agg
    ORDER BY pv_cnt DESC
) t;
GO

/* ---------- 9. 24 小时趋势 ---------- */
TRUNCATE TABLE ads.hour_trend;
INSERT INTO ads.hour_trend WITH (TABLOCK)
(hour_key, pv_cnt, buy_cnt, uv, buyer_uv, pv_share, conversion_rate)
SELECT
    hour_key, pv_cnt, buy_cnt, uv, buyer_uv,
    CAST(pv_cnt AS DECIMAL(18,4)) / NULLIF((SELECT SUM(pv_cnt) FROM dws.hour_agg), 0),
    CAST(buyer_uv AS DECIMAL(18,4)) / NULLIF(uv, 0)
FROM dws.hour_agg;
GO

/* ---------- 10. 星期趋势 ---------- */
TRUNCATE TABLE ads.weekday_trend;
INSERT INTO ads.weekday_trend WITH (TABLOCK)
(weekday_num, weekday_name, pv_cnt, buy_cnt, uv, buyer_uv, conversion_rate)
SELECT
    w.weekday_num,
    CHOOSE(w.weekday_num, N'周一',N'周二',N'周三',N'周四',N'周五',N'周六',N'周日'),
    w.pv_cnt, w.buy_cnt, w.uv, w.buyer_uv,
    CAST(w.buyer_uv AS DECIMAL(18,4)) / NULLIF(w.uv, 0)
FROM dws.weekday_agg w;
GO

/* ---------- 11. 用户分层 ---------- */
TRUNCATE TABLE ads.user_segment;
INSERT INTO ads.user_segment WITH (TABLOCK)
(segment_code, segment_name, user_cnt, user_ratio, buyer_cnt, avg_behavior, avg_buy, segment_order)
SELECT
    CASE user_segment
        WHEN N'高活跃高频买家'   THEN 'A'
        WHEN N'活跃低频买家'     THEN 'B'
        WHEN N'一般买家'     THEN 'C'
        WHEN N'高频低近期活跃买家' THEN 'D'
        ELSE 'E'
    END,
    user_segment,
    COUNT(*),
    CAST(COUNT(*) AS DECIMAL(18,4)) / NULLIF((SELECT COUNT(*) FROM dwd.dim_user), 0),
    SUM(CAST(is_buyer AS INT)),
    CAST(AVG(CAST(behavior_cnt AS DECIMAL(18,2))) AS DECIMAL(18,2)),
    CAST(AVG(CAST(buy_cnt AS DECIMAL(18,2))) AS DECIMAL(18,2)),
    CASE user_segment
        WHEN N'高活跃高频买家'   THEN 1
        WHEN N'活跃低频买家'     THEN 2
        WHEN N'一般买家'     THEN 3
        WHEN N'高频低近期活跃买家' THEN 4
        ELSE 5
    END
FROM dwd.dim_user
GROUP BY user_segment;
GO

/* ---------- 12. 加购未购商品排行 ---------- */
TRUNCATE TABLE ads.cart_no_buy_items;
INSERT INTO ads.cart_no_buy_items WITH (TABLOCK)
(rank_no, item_id, category_id, cart_uv, buyer_uv, abandon_uv, cart_to_buy_rate)
SELECT
    ROW_NUMBER() OVER (ORDER BY abandon_uv DESC, cart_uv DESC) AS rank_no,
    item_id, category_id, cart_uv, buyer_uv, abandon_uv,
    CAST(buyer_uv AS DECIMAL(18,4)) / NULLIF(cart_uv, 0)
FROM
(
    SELECT TOP (100) item_id, category_id, cart_uv, buyer_uv, abandon_uv
    FROM dws.cart_abandon_item_agg
    WHERE cart_uv >= 5
    ORDER BY abandon_uv DESC, cart_uv DESC
) t;
GO

/* ---------- 13. 行为构成 ---------- */
TRUNCATE TABLE ads.behavior_mix;
INSERT INTO ads.behavior_mix WITH (TABLOCK)
(behavior_code, behavior_name, behavior_cnt, ratio, user_cnt)
SELECT
    b.behavior_code,
    b.behavior_name,
    p.behavior_cnt,
    CAST(p.behavior_cnt AS DECIMAL(18,4)) / NULLIF((SELECT SUM(behavior_cnt) FROM dws.behavior_period_agg), 0),
    p.user_cnt
FROM dws.behavior_period_agg p
JOIN dwd.dim_behavior b ON b.behavior_code = p.behavior_code;
GO

/* ---------- 14. 用户活跃天数分布 ---------- */
TRUNCATE TABLE ads.user_activity_dist;
INSERT INTO ads.user_activity_dist WITH (TABLOCK)
(active_days_bucket, bucket_order, user_cnt, user_ratio)
SELECT
    bucket, bucket_order, COUNT(*),
    CAST(COUNT(*) AS DECIMAL(18,4)) / NULLIF((SELECT COUNT(*) FROM dws.user_period_agg), 0)
FROM
(
    SELECT
        CASE
            WHEN active_days = 1 THEN N'1 天'
            WHEN active_days = 2 THEN N'2 天'
            WHEN active_days = 3 THEN N'3 天'
            WHEN active_days BETWEEN 4 AND 5 THEN N'4-5 天'
            WHEN active_days BETWEEN 6 AND 7 THEN N'6-7 天'
            WHEN active_days BETWEEN 8 AND 9 THEN N'8-9 天'
            WHEN active_days BETWEEN 10 AND 19 THEN N'10-19 天'
            ELSE N'20 天及以上'
        END AS bucket,
        CASE
            WHEN active_days = 1 THEN 1
            WHEN active_days = 2 THEN 2
            WHEN active_days = 3 THEN 3
            WHEN active_days BETWEEN 4 AND 5 THEN 4
            WHEN active_days BETWEEN 6 AND 7 THEN 5
            WHEN active_days BETWEEN 8 AND 9 THEN 6
            WHEN active_days BETWEEN 10 AND 19 THEN 7
            ELSE 8
        END AS bucket_order
    FROM dws.user_period_agg
) x
GROUP BY bucket, bucket_order;
GO

/* ---------- 15. 类目-商品下钻 ---------- */
TRUNCATE TABLE ads.category_top_items;
;WITH top_cat AS
(
    SELECT TOP (10) category_id
    FROM dws.category_period_agg
    ORDER BY pv_cnt DESC
),
r AS
(
    SELECT
        i.category_id,
        i.item_id,
        i.pv_cnt,
        i.buy_cnt,
        i.buyer_uv,
        ROW_NUMBER() OVER (PARTITION BY i.category_id ORDER BY i.buy_cnt DESC, i.pv_cnt DESC) AS item_rank
    FROM dws.item_period_agg i
    JOIN top_cat c ON c.category_id = i.category_id
)
INSERT INTO ads.category_top_items WITH (TABLOCK)
(category_id, item_rank, item_id, pv_cnt, buy_cnt, buyer_uv, conversion_rate)
SELECT
    category_id, item_rank, item_id, pv_cnt, buy_cnt, buyer_uv,
    CAST(buy_cnt AS DECIMAL(18,4)) / NULLIF(pv_cnt, 0)
FROM r
WHERE item_rank <= 5;
GO

/* ---------- 16. 买家层级分布 ---------- */
TRUNCATE TABLE ads.buyer_level_dist;
INSERT INTO ads.buyer_level_dist WITH (TABLOCK)
(buyer_level, level_order, user_cnt, user_ratio, avg_buy)
SELECT
    buyer_level,
    CASE buyer_level WHEN N'未购买' THEN 1 WHEN N'低频买家' THEN 2
                    WHEN N'中频买家' THEN 3 ELSE 4 END,
    COUNT(*),
    CAST(COUNT(*) AS DECIMAL(18,4)) / NULLIF((SELECT COUNT(*) FROM dwd.dim_user), 0),
    CAST(AVG(CAST(buy_cnt AS DECIMAL(18,2))) AS DECIMAL(18,2))
FROM dwd.dim_user
GROUP BY buyer_level;
GO

/* ---------- 17. KPI 字典（口径统一） ---------- */
TRUNCATE TABLE ads.kpi_dict;
INSERT INTO ads.kpi_dict (kpi_code, kpi_name, kpi_value, unit, definition)
SELECT 'total_behavior', N'行为总次数',
       CONVERT(NVARCHAR(50), SUM(behavior_cnt)), N'次', N'pv/fav/cart/buy 原始日志次数合计；同小时多次行为保留计数'
FROM dws.behavior_period_agg
UNION ALL
SELECT 'pv_total', N'浏览总次数',
       CONVERT(NVARCHAR(50), SUM(pv_cnt)), N'次', N'行为类型为 pv 的记录数合计'
FROM dws.user_period_agg
UNION ALL
SELECT 'uv_total', N'活跃用户数',
       CONVERT(NVARCHAR(50), COUNT(*)), N'人', N'统计周期内有任意行为的去重用户数'
FROM dws.user_period_agg
UNION ALL
SELECT 'buyer_uv', N'购买用户数',
       CONVERT(NVARCHAR(50), COUNT(*)), N'人', N'统计周期内有 buy 行为的去重用户数'
FROM dws.user_period_agg WHERE buy_cnt > 0
UNION ALL
SELECT 'buy_total', N'购买次数',
       CONVERT(NVARCHAR(50), SUM(buy_cnt)), N'次', N'行为类型为 buy 的记录数合计'
FROM dws.user_period_agg
UNION ALL
SELECT 'pv_per_uv', N'人均浏览次数',
       CONVERT(NVARCHAR(50), CAST(CAST(SUM(pv_cnt) AS DECIMAL(18,2)) / NULLIF(COUNT(*),0) AS DECIMAL(18,2))), N'次/人', N'浏览总次数 / 活跃用户数'
FROM dws.user_period_agg
UNION ALL
SELECT 'buyer_rate', N'用户购买率',
       CONVERT(NVARCHAR(50), CAST(CAST(SUM(CASE WHEN buy_cnt>0 THEN 1 ELSE 0 END) AS DECIMAL(18,4)) / NULLIF(COUNT(*),0) AS DECIMAL(18,4))), N'比例', N'购买用户数 / 活跃用户数'
FROM dws.user_period_agg
UNION ALL
SELECT 'daily_avg_uv', N'日均活跃用户数',
       CONVERT(NVARCHAR(50), CAST(AVG(CAST(uv AS DECIMAL(18,2))) AS DECIMAL(18,2))), N'人/天', N'各日去重活跃用户数的平均值'
FROM (SELECT dt, COUNT(*) AS uv FROM dws.user_day_agg GROUP BY dt) d
UNION ALL
SELECT 'pv_to_buy', N'浏览-购买转化率',
       CONVERT(NVARCHAR(50), CAST(CAST(MAX(CASE WHEN step_no = 4 THEN user_cnt END) AS DECIMAL(18,4)) / NULLIF(MAX(CASE WHEN step_no = 1 THEN user_cnt END),0) AS DECIMAL(18,4))), N'比例', N'购买用户数 / 浏览用户数（到达口径，周期内去重）'
FROM ads.funnel_overall
UNION ALL
SELECT 'cart_to_buy', N'加购-购买转化率',
       CONVERT(NVARCHAR(50), CAST(CAST(MAX(CASE WHEN step_no = 4 THEN user_cnt END) AS DECIMAL(18,4)) / NULLIF(MAX(CASE WHEN step_no = 3 THEN user_cnt END),0) AS DECIMAL(18,4))), N'比例', N'购买用户数 / 加购及更深用户数（到达口径，周期内去重）'
FROM ads.funnel_overall
UNION ALL
SELECT 'avg_retention', N'加权次日留存率',
       CONVERT(NVARCHAR(50), CAST(SUM(next_day_active_uv)*1.0/NULLIF(SUM(active_uv),0) AS DECIMAL(18,4))), N'比例', N'各观察日次日回访人数合计 / 当日活跃人数合计；末日无次日数据不纳入'
FROM ads.retention_daily
UNION ALL
SELECT 'repurchase_rate', N'复购率',
       CONVERT(NVARCHAR(50), CAST(repurchase_rate AS DECIMAL(18,4))), N'比例', N'购买次数≥2 的用户数 / 购买用户数'
FROM ads.repurchase_summary;
GO
