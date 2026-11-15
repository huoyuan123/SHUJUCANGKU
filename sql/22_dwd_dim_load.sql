/* ============================================================
   22_dwd_dim_load.sql — 维度表加载（依赖 DWS 周期汇总）
   说明：源数据仅提供脱敏 ID，用户/商品/类目维度属性由行为数据
         回灌生成（profile dimension），活跃与购买行为分层在 ETL 内完成。
   ============================================================ */
USE taobao_dw;
GO
SET NOCOUNT ON;
GO

/* ---------- 用户维 + 最近活跃/活跃天数/购买次数评分 ---------- */
TRUNCATE TABLE dwd.dim_user;
GO
;WITH base AS
(
    SELECT
        user_id,
        first_active_date,
        last_active_date,
        active_days,
        pv_cnt,
        fav_cnt,
        cart_cnt,
        buy_cnt,
        behavior_cnt,
        DATEDIFF(DAY, last_active_date, (SELECT MAX(dt) FROM dws.user_day_agg)) AS recency_days
    FROM dws.user_period_agg
),
scored AS
(
    SELECT *,
        NTILE(4) OVER (ORDER BY recency_days DESC, user_id) AS r_raw,
        NTILE(4) OVER (ORDER BY active_days ASC, user_id)   AS f_raw,
        NTILE(4) OVER (ORDER BY buy_cnt ASC, user_id)       AS buy_raw
    FROM base
)
INSERT INTO dwd.dim_user WITH (TABLOCK)
(
    user_id, first_active_date, last_active_date, active_days,
    pv_cnt, fav_cnt, cart_cnt, buy_cnt, behavior_cnt, is_buyer,
    buyer_level, r_score, f_score, buy_score, user_segment
)
SELECT
    user_id,
    first_active_date,
    last_active_date,
    active_days,
    pv_cnt,
    fav_cnt,
    cart_cnt,
    buy_cnt,
    behavior_cnt,
    CASE WHEN buy_cnt > 0 THEN 1 ELSE 0 END,
    CASE
        WHEN buy_cnt = 0  THEN N'未购买'
        WHEN buy_cnt <= 2 THEN N'低频买家'
        WHEN buy_cnt <= 5 THEN N'中频买家'
        ELSE N'高频买家'
    END,
    r_raw,
    f_raw,
    CASE WHEN buy_cnt = 0 THEN 1 ELSE buy_raw END,
    CASE
        WHEN buy_cnt = 0 THEN N'浏览未购'
        WHEN r_raw >= 3 AND f_raw >= 3 AND buy_raw >= 3 THEN N'高活跃高频买家'
        WHEN buy_raw >= 3 AND r_raw < 3               THEN N'高频低近期活跃买家'
        WHEN f_raw >= 3 AND buy_raw < 3               THEN N'活跃低频买家'
        ELSE N'一般买家'
    END
FROM scored
OPTION (MAXDOP 4);
GO

/* ---------- 商品维 ---------- */
TRUNCATE TABLE dwd.dim_item;
GO
INSERT INTO dwd.dim_item WITH (TABLOCK)
(
    item_id, category_id, first_seen_date, last_seen_date,
    pv_cnt, cart_cnt, buy_cnt, buyer_uv, is_hot
)
SELECT
    p.item_id,
    p.category_id,
    s.first_seen_date,
    s.last_seen_date,
    p.pv_cnt,
    p.cart_cnt,
    p.buy_cnt,
    p.buyer_uv,
    0
FROM dws.item_period_agg p
LEFT JOIN
(
    SELECT item_id, MIN(dt) AS first_seen_date, MAX(dt) AS last_seen_date
    FROM dws.item_day_agg
    GROUP BY item_id
) s ON s.item_id = p.item_id
OPTION (MAXDOP 4);
GO

/* 热门商品：按浏览量前 1% 标记 */
;WITH r AS
(
    SELECT item_id,
           ROW_NUMBER() OVER (ORDER BY pv_cnt DESC, buy_cnt DESC) AS rn,
           COUNT(*) OVER () AS total
    FROM dws.item_period_agg
)
UPDATE i
SET is_hot = 1
FROM dwd.dim_item i
JOIN r ON r.item_id = i.item_id
WHERE r.rn <= CEILING(r.total * 0.01);
GO

/* ---------- 类目维 ---------- */
TRUNCATE TABLE dwd.dim_category;
GO
INSERT INTO dwd.dim_category WITH (TABLOCK)
(
    category_id, item_cnt, pv_cnt, cart_cnt, buy_cnt, buyer_uv, is_hot
)
SELECT
    p.category_id,
    ISNULL(i.item_cnt, 0),
    p.pv_cnt,
    p.cart_cnt,
    p.buy_cnt,
    p.buyer_uv,
    0
FROM dws.category_period_agg p
LEFT JOIN
(
    SELECT category_id, COUNT(*) AS item_cnt
    FROM dwd.dim_item
    GROUP BY category_id
) i ON i.category_id = p.category_id;
GO

/* 热门类目：按浏览量前 20% 标记 */
;WITH r AS
(
    SELECT category_id,
           ROW_NUMBER() OVER (ORDER BY pv_cnt DESC, buy_cnt DESC) AS rn,
           COUNT(*) OVER () AS total
    FROM dws.category_period_agg
)
UPDATE c
SET is_hot = 1
FROM dwd.dim_category c
JOIN r ON r.category_id = c.category_id
WHERE r.rn <= CEILING(r.total * 0.20);
GO
