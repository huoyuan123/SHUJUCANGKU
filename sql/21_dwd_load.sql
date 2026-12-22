/* ============================================================
   21_dwd_load.sql — DWD 维度初始化 + 事实表清洗加工
   清洗规则：
     1) 在明细层将原始行为编码 1/2/3/4 映射为 pv/fav/cart/buy
     2) 用户、商品、类目 ID 非法（<=0 或为空）剔除
     3) 通过 ods.v_user_behavior 将原始时间文本解析为时间戳，
        并限定在 2014-11-18 ~ 2014-12-18（北京时间）
     4) 无法解析的异常时间在 DWD 入口剔除（原始值仍保留在 ODS）
     5) 按用户/商品/类目/行为/北京时间小时合并计数，
        behavior_cnt 保留原始记录条数。源数据无法区分同小时多次行为与重复上报。
   ============================================================ */
USE taobao_dw;
GO
SET NOCOUNT ON;
GO

/* ---------- 日期维度 2014-11-01 ~ 2014-12-31 ---------- */
TRUNCATE TABLE dwd.dim_date;
;WITH d AS
(
    SELECT CAST('2014-11-01' AS DATE) AS dt
    UNION ALL
    SELECT DATEADD(DAY, 1, dt) FROM d WHERE dt < '2014-12-31'
)
INSERT INTO dwd.dim_date
(
    date_key, full_date, year_num, month_num, day_num,
    weekday_num, weekday_name, is_weekend, week_of_year, month_name
)
SELECT
    YEAR(dt) * 10000 + MONTH(dt) * 100 + DAY(dt),
    dt,
    YEAR(dt),
    MONTH(dt),
    DAY(dt),
    (DATEDIFF(DAY, '19000101', dt) % 7) + 1,          -- 1900-01-01 为周一
    CHOOSE((DATEDIFF(DAY, '19000101', dt) % 7) + 1, N'周一',N'周二',N'周三',N'周四',N'周五',N'周六',N'周日'),
    CASE WHEN (DATEDIFF(DAY, '19000101', dt) % 7) + 1 >= 6 THEN 1 ELSE 0 END,
    DATEPART(ISO_WEEK, dt),
    CONCAT(MONTH(dt), N'月')
FROM d
OPTION (MAXRECURSION 0);
GO

/* ---------- 小时维度 ---------- */
TRUNCATE TABLE dwd.dim_hour;
INSERT INTO dwd.dim_hour (hour_key, time_slot, is_peak)
SELECT h,
       CASE
           WHEN h BETWEEN 0 AND 5  THEN N'凌晨'
           WHEN h BETWEEN 6 AND 8  THEN N'早间'
           WHEN h BETWEEN 9 AND 11 THEN N'上午'
           WHEN h BETWEEN 12 AND 13 THEN N'午间'
           WHEN h BETWEEN 14 AND 17 THEN N'下午'
           WHEN h BETWEEN 18 AND 19 THEN N'傍晚'
           WHEN h BETWEEN 20 AND 22 THEN N'晚间高峰'
           ELSE N'深夜'
       END,
       CASE WHEN h BETWEEN 20 AND 23 THEN 1 ELSE 0 END
FROM (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),
             (12),(13),(14),(15),(16),(17),(18),(19),(20),(21),(22),(23)) v(h);
GO

/* ---------- 行为维度 ---------- */
TRUNCATE TABLE dwd.dim_behavior;
INSERT INTO dwd.dim_behavior (behavior_code, behavior_name, behavior_order, is_conversion)
VALUES
    ('pv',   N'浏览', 1, 0),
    ('fav',  N'收藏', 2, 0),
    ('cart', N'加购', 3, 0),
    ('buy',  N'购买', 4, 1);
GO

/* ---------- 事实表清洗与加载 ---------- */
TRUNCATE TABLE dwd.fact_user_behavior;
GO

INSERT INTO dwd.fact_user_behavior WITH (TABLOCK)
(
    user_id, item_id, category_id, behavior_code, event_ts,
    event_time, dt, date_key, hour_key, behavior_cnt
)
SELECT
    t.user_id,
    t.item_id,
    t.category_id,
    t.behavior_code,
    t.event_ts,
    t.event_time,
    CAST(t.event_time AS DATE)                                    AS dt,
    YEAR(t.event_time) * 10000 + MONTH(t.event_time) * 100 + DAY(t.event_time) AS date_key,
    CAST(DATEPART(HOUR, t.event_time) AS TINYINT)                 AS hour_key,
    t.behavior_cnt
FROM
(
    SELECT
        user_id,
        item_id,
        item_category AS category_id,
        CASE behavior_type
            WHEN 1 THEN 'pv'
            WHEN 2 THEN 'fav'
            WHEN 3 THEN 'cart'
            WHEN 4 THEN 'buy'
        END AS behavior_code,
        event_ts,
        DATEADD(HOUR, 8, DATEADD(SECOND, event_ts, CONVERT(DATETIME2(0), '19700101'))) AS event_time,
        COUNT(*) AS behavior_cnt
    FROM ods.v_user_behavior
    WHERE behavior_type BETWEEN 1 AND 4
      AND user_id > 0
      AND item_id > 0
      AND item_category IS NOT NULL
      AND item_category > 0
      AND event_ts IS NOT NULL
      AND event_ts >= 1416240000      -- 2014-11-18 00:00:00 (UTC+8)
      AND event_ts <  1418918400      -- 2014-12-19 00:00:00 (UTC+8)
    GROUP BY user_id, item_id, item_category, behavior_type, event_ts
) t
OPTION (MAXDOP 4);
GO

/* ---------- 物理设计：列存 + 辅助索引 ---------- */
IF EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'dwd.fact_user_behavior') AND name = N'cci_fact_user_behavior')
    DROP INDEX cci_fact_user_behavior ON dwd.fact_user_behavior;
GO
CREATE CLUSTERED COLUMNSTORE INDEX cci_fact_user_behavior
    ON dwd.fact_user_behavior
    WITH (MAXDOP = 4);
GO
