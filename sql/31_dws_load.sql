/* ============================================================
   31_dws_load.sql — DWS 主题轻度汇总
   输入：dwd.fact_user_behavior
   输出：用户/商品/类目/小时/漏斗/周期等主题汇总表
   ============================================================ */
USE taobao_dw;
GO
SET NOCOUNT ON;
GO

/* ---------- 1. 用户日汇总 ---------- */
TRUNCATE TABLE dws.user_day_agg;
INSERT INTO dws.user_day_agg WITH (TABLOCK)
(
    dt, user_id, pv_cnt, fav_cnt, cart_cnt, buy_cnt,
    behavior_cnt, first_event_ts, last_event_ts
)
SELECT
    dt,
    user_id,
    SUM(CASE WHEN behavior_code = 'pv'   THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'fav'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'cart' THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy'  THEN behavior_cnt ELSE 0 END),
    SUM(behavior_cnt),
    MIN(event_ts),
    MAX(event_ts)
FROM dwd.fact_user_behavior
GROUP BY dt, user_id
OPTION (MAXDOP 4);
GO

/* ---------- 2. 商品日汇总 ---------- */
TRUNCATE TABLE dws.item_day_agg;
INSERT INTO dws.item_day_agg WITH (TABLOCK)
(
    dt, item_id, category_id, pv_cnt, fav_cnt, cart_cnt, buy_cnt, buyer_cnt, uv
)
SELECT
    dt,
    item_id,
    MAX(category_id),
    SUM(CASE WHEN behavior_code = 'pv'   THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'fav'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'cart' THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy'  THEN behavior_cnt ELSE 0 END),
    COUNT(DISTINCT CASE WHEN behavior_code = 'buy' THEN user_id END),
    COUNT(DISTINCT user_id)
FROM dwd.fact_user_behavior
GROUP BY dt, item_id
OPTION (MAXDOP 4);
GO

/* ---------- 3. 类目日汇总 ---------- */
TRUNCATE TABLE dws.category_day_agg;
INSERT INTO dws.category_day_agg WITH (TABLOCK)
(
    dt, category_id, pv_cnt, fav_cnt, cart_cnt, buy_cnt, uv, buyer_uv
)
SELECT
    dt,
    category_id,
    SUM(CASE WHEN behavior_code = 'pv'   THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'fav'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'cart' THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy'  THEN behavior_cnt ELSE 0 END),
    COUNT(DISTINCT user_id),
    COUNT(DISTINCT CASE WHEN behavior_code = 'buy' THEN user_id END)
FROM dwd.fact_user_behavior
GROUP BY dt, category_id
OPTION (MAXDOP 4);
GO

/* ---------- 4. 小时 × 行为类型汇总 ---------- */
TRUNCATE TABLE dws.hour_behavior_agg;
INSERT INTO dws.hour_behavior_agg WITH (TABLOCK)
(dt, hour_key, behavior_code, behavior_cnt, uv)
SELECT
    dt,
    hour_key,
    behavior_code,
    SUM(behavior_cnt),
    COUNT(DISTINCT user_id)
FROM dwd.fact_user_behavior
GROUP BY dt, hour_key, behavior_code
OPTION (MAXDOP 4);
GO

/* ---------- 5. 日漏斗（到达口径：逐层嵌套，转化率 <= 1） ----------
   浏览：当日有 pv
   收藏：当日有 pv，且发生 fav / cart / buy 任一更深行为
   加购：当日有 pv，且发生 cart / buy
   购买：当日有 pv，且发生 buy
   ------------------------------------------------------------ */
TRUNCATE TABLE dws.funnel_day_agg;
INSERT INTO dws.funnel_day_agg WITH (TABLOCK)
(dt, pv_uv, fav_uv, cart_uv, buy_uv)
SELECT
    dt,
    SUM(CASE WHEN pv_cnt > 0 THEN 1 ELSE 0 END),
    SUM(CASE WHEN pv_cnt > 0 AND (fav_cnt > 0 OR cart_cnt > 0 OR buy_cnt > 0) THEN 1 ELSE 0 END),
    SUM(CASE WHEN pv_cnt > 0 AND (cart_cnt > 0 OR buy_cnt > 0) THEN 1 ELSE 0 END),
    SUM(CASE WHEN pv_cnt > 0 AND buy_cnt > 0 THEN 1 ELSE 0 END)
FROM dws.user_day_agg
GROUP BY dt;
GO

/* ---------- 6. 用户周期汇总 ---------- */
TRUNCATE TABLE dws.user_period_agg;
INSERT INTO dws.user_period_agg WITH (TABLOCK)
(
    user_id, active_days, behavior_cnt, pv_cnt, fav_cnt, cart_cnt, buy_cnt,
    buy_item_cnt, buy_days, first_active_date, last_active_date, first_buy_date, last_buy_date
)
SELECT
    a.user_id,
    a.active_days,
    a.behavior_cnt,
    a.pv_cnt,
    a.fav_cnt,
    a.cart_cnt,
    a.buy_cnt,
    ISNULL(b.buy_item_cnt, 0),
    a.buy_days,
    a.first_active_date,
    a.last_active_date,
    a.first_buy_date,
    a.last_buy_date
FROM
(
    SELECT
        user_id,
        COUNT(*)                                              AS active_days,
        SUM(behavior_cnt)                                     AS behavior_cnt,
        SUM(pv_cnt)                                           AS pv_cnt,
        SUM(fav_cnt)                                          AS fav_cnt,
        SUM(cart_cnt)                                         AS cart_cnt,
        SUM(buy_cnt)                                          AS buy_cnt,
        COUNT(DISTINCT CASE WHEN buy_cnt > 0 THEN dt END)     AS buy_days,
        MIN(dt)                                               AS first_active_date,
        MAX(dt)                                               AS last_active_date,
        MIN(CASE WHEN buy_cnt > 0 THEN dt END)                AS first_buy_date,
        MAX(CASE WHEN buy_cnt > 0 THEN dt END)                AS last_buy_date
    FROM dws.user_day_agg
    GROUP BY user_id
) a
LEFT JOIN
(
    SELECT user_id, COUNT(DISTINCT item_id) AS buy_item_cnt
    FROM dwd.fact_user_behavior
    WHERE behavior_code = 'buy'
    GROUP BY user_id
) b ON b.user_id = a.user_id
OPTION (MAXDOP 4);
GO

/* ---------- 7. 商品周期汇总 ---------- */
TRUNCATE TABLE dws.item_period_agg;
INSERT INTO dws.item_period_agg WITH (TABLOCK)
(
    item_id, category_id, pv_cnt, fav_cnt, cart_cnt, buy_cnt, buyer_uv, cart_uv, uv
)
SELECT
    item_id,
    MAX(category_id),
    SUM(CASE WHEN behavior_code = 'pv'   THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'fav'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'cart' THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy'  THEN behavior_cnt ELSE 0 END),
    COUNT(DISTINCT CASE WHEN behavior_code = 'buy'  THEN user_id END),
    COUNT(DISTINCT CASE WHEN behavior_code = 'cart' THEN user_id END),
    COUNT(DISTINCT user_id)
FROM dwd.fact_user_behavior
GROUP BY item_id
OPTION (MAXDOP 4);
GO

/* ---------- 8. 类目周期汇总 ---------- */
TRUNCATE TABLE dws.category_period_agg;
INSERT INTO dws.category_period_agg WITH (TABLOCK)
(
    category_id, pv_cnt, fav_cnt, cart_cnt, buy_cnt, uv, buyer_uv
)
SELECT
    category_id,
    SUM(CASE WHEN behavior_code = 'pv'   THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'fav'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'cart' THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy'  THEN behavior_cnt ELSE 0 END),
    COUNT(DISTINCT user_id),
    COUNT(DISTINCT CASE WHEN behavior_code = 'buy' THEN user_id END)
FROM dwd.fact_user_behavior
GROUP BY category_id
OPTION (MAXDOP 4);
GO

/* ---------- 9. 小时周期汇总 ---------- */
TRUNCATE TABLE dws.hour_agg;
INSERT INTO dws.hour_agg WITH (TABLOCK)
(hour_key, pv_cnt, buy_cnt, uv, buyer_uv)
SELECT
    hour_key,
    SUM(CASE WHEN behavior_code = 'pv'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy' THEN behavior_cnt ELSE 0 END),
    COUNT(DISTINCT user_id),
    COUNT(DISTINCT CASE WHEN behavior_code = 'buy' THEN user_id END)
FROM dwd.fact_user_behavior
GROUP BY hour_key
OPTION (MAXDOP 4);
GO

/* ---------- 10. 星期周期汇总 ---------- */
TRUNCATE TABLE dws.weekday_agg;
INSERT INTO dws.weekday_agg WITH (TABLOCK)
(weekday_num, pv_cnt, buy_cnt, uv, buyer_uv)
SELECT
    (DATEDIFF(DAY, '19000101', dt) % 7) + 1 AS weekday_num,
    SUM(CASE WHEN behavior_code = 'pv'  THEN behavior_cnt ELSE 0 END),
    SUM(CASE WHEN behavior_code = 'buy' THEN behavior_cnt ELSE 0 END),
    COUNT(DISTINCT user_id),
    COUNT(DISTINCT CASE WHEN behavior_code = 'buy' THEN user_id END)
FROM dwd.fact_user_behavior
GROUP BY (DATEDIFF(DAY, '19000101', dt) % 7) + 1
OPTION (MAXDOP 4);
GO

/* ---------- 11. 行为构成汇总 ---------- */
TRUNCATE TABLE dws.behavior_period_agg;
INSERT INTO dws.behavior_period_agg WITH (TABLOCK)
(behavior_code, behavior_cnt, user_cnt)
SELECT
    behavior_code,
    SUM(behavior_cnt),
    COUNT(DISTINCT user_id)
FROM dwd.fact_user_behavior
GROUP BY behavior_code;
GO

/* ---------- 12. 加购未购商品汇总 ---------- */
TRUNCATE TABLE dws.cart_abandon_item_agg;
;WITH cart_pairs AS
(
    SELECT user_id, item_id, MAX(category_id) AS category_id
    FROM dwd.fact_user_behavior
    WHERE behavior_code = 'cart'
    GROUP BY user_id, item_id
),
buy_pairs AS
(
    SELECT DISTINCT user_id, item_id
    FROM dwd.fact_user_behavior
    WHERE behavior_code = 'buy'
)
INSERT INTO dws.cart_abandon_item_agg WITH (TABLOCK)
(item_id, category_id, cart_uv, buyer_uv, abandon_uv)
SELECT
    c.item_id,
    MAX(c.category_id)                                          AS category_id,
    COUNT(*)                                                    AS cart_uv,
    SUM(CASE WHEN b.user_id IS NOT NULL THEN 1 ELSE 0 END)      AS buyer_uv,
    SUM(CASE WHEN b.user_id IS NULL     THEN 1 ELSE 0 END)      AS abandon_uv
FROM cart_pairs c
LEFT JOIN buy_pairs b
       ON b.user_id = c.user_id
      AND b.item_id = c.item_id
GROUP BY c.item_id
OPTION (MAXDOP 4);
GO

/* ---------- 13. 辅助索引 ---------- */
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'dws.user_day_agg') AND name = N'ix_user_day_user')
    CREATE NONCLUSTERED INDEX ix_user_day_user
        ON dws.user_day_agg (user_id, dt)
        INCLUDE (pv_cnt, fav_cnt, cart_cnt, buy_cnt);
GO
