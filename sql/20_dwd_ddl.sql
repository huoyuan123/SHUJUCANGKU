/* ============================================================
   20_dwd_ddl.sql — DWD 层明细与维度
   粒度：一行 = 用户 × 商品 × 类目 × 行为 × 北京时间小时的记录计数
   模型：星型模型（1 事实表 + 6 维度表）
   ============================================================ */
USE taobao_dw;
GO

/* ---------- 一致性维度：日期 ---------- */
IF OBJECT_ID(N'dwd.dim_date', N'U') IS NOT NULL DROP TABLE dwd.dim_date;
GO
CREATE TABLE dwd.dim_date
(
    date_key       INT          NOT NULL PRIMARY KEY,   -- yyyymmdd
    full_date      DATE         NOT NULL,
    year_num       SMALLINT     NOT NULL,
    month_num      TINYINT      NOT NULL,
    day_num        TINYINT      NOT NULL,
    weekday_num    TINYINT      NOT NULL,               -- 1=周一 ... 7=周日
    weekday_name   NVARCHAR(10) NOT NULL,
    is_weekend     BIT          NOT NULL,
    week_of_year   TINYINT      NOT NULL,
    month_name     NVARCHAR(10) NOT NULL
);
GO

/* ---------- 一致性维度：小时（时间-of-day 维） ---------- */
IF OBJECT_ID(N'dwd.dim_hour', N'U') IS NOT NULL DROP TABLE dwd.dim_hour;
GO
CREATE TABLE dwd.dim_hour
(
    hour_key   TINYINT      NOT NULL PRIMARY KEY,       -- 0..23
    time_slot  NVARCHAR(20) NOT NULL,                   -- 凌晨/早间/上午/下午/晚间/深夜
    is_peak    BIT          NOT NULL                    -- 20:00-23:00 视为晚间高峰
);
GO

/* ---------- 行为类型维（退化维度的小维表） ---------- */
IF OBJECT_ID(N'dwd.dim_behavior', N'U') IS NOT NULL DROP TABLE dwd.dim_behavior;
GO
CREATE TABLE dwd.dim_behavior
(
    behavior_code   VARCHAR(10)  NOT NULL PRIMARY KEY,
    behavior_name   NVARCHAR(10) NOT NULL,              -- 浏览/收藏/加购/购买
    behavior_order  TINYINT      NOT NULL,              -- 漏斗顺序 1..4
    is_conversion   BIT          NOT NULL               -- 是否转化行为
);
GO

/* ---------- 用户维（由行为汇总回灌画像属性） ---------- */
IF OBJECT_ID(N'dwd.dim_user', N'U') IS NOT NULL DROP TABLE dwd.dim_user;
GO
CREATE TABLE dwd.dim_user
(
    user_id             BIGINT      NOT NULL PRIMARY KEY,
    first_active_date   DATE        NULL,
    last_active_date    DATE        NULL,
    active_days         INT         NOT NULL DEFAULT 0,
    pv_cnt              BIGINT      NOT NULL DEFAULT 0,
    fav_cnt             BIGINT      NOT NULL DEFAULT 0,
    cart_cnt            BIGINT      NOT NULL DEFAULT 0,
    buy_cnt             BIGINT      NOT NULL DEFAULT 0,
    behavior_cnt        BIGINT      NOT NULL DEFAULT 0,
    is_buyer            BIT         NOT NULL DEFAULT 0,
    buyer_level         NVARCHAR(20) NULL,              -- 未购买/低频买家/中频买家/高频买家
    r_score             TINYINT     NULL,               -- 最近一次活跃评分 1-4
    f_score             TINYINT     NULL,               -- 活跃天数评分 1-4
    buy_score           TINYINT     NULL,               -- 购买次数评分 1-4，不是金额
    user_segment        NVARCHAR(30) NULL,              -- 活跃与购买行为分层
    update_time         DATETIME2(0) NOT NULL DEFAULT SYSDATETIME()
);
GO

/* ---------- 商品维 ---------- */
IF OBJECT_ID(N'dwd.dim_item', N'U') IS NOT NULL DROP TABLE dwd.dim_item;
GO
CREATE TABLE dwd.dim_item
(
    item_id          BIGINT      NOT NULL PRIMARY KEY,
    category_id      BIGINT      NOT NULL,
    first_seen_date  DATE        NULL,
    last_seen_date   DATE        NULL,
    pv_cnt           BIGINT      NOT NULL DEFAULT 0,
    cart_cnt         BIGINT      NOT NULL DEFAULT 0,
    buy_cnt          BIGINT      NOT NULL DEFAULT 0,
    buyer_uv         BIGINT      NOT NULL DEFAULT 0,
    is_hot           BIT         NOT NULL DEFAULT 0,
    update_time      DATETIME2(0) NOT NULL DEFAULT SYSDATETIME()
);
GO

/* ---------- 类目维 ---------- */
IF OBJECT_ID(N'dwd.dim_category', N'U') IS NOT NULL DROP TABLE dwd.dim_category;
GO
CREATE TABLE dwd.dim_category
(
    category_id   BIGINT      NOT NULL PRIMARY KEY,
    item_cnt      INT         NOT NULL DEFAULT 0,
    pv_cnt        BIGINT      NOT NULL DEFAULT 0,
    cart_cnt      BIGINT      NOT NULL DEFAULT 0,
    buy_cnt       BIGINT      NOT NULL DEFAULT 0,
    buyer_uv      BIGINT      NOT NULL DEFAULT 0,
    is_hot        BIT         NOT NULL DEFAULT 0,
    update_time   DATETIME2(0) NOT NULL DEFAULT SYSDATETIME()
);
GO

/* ---------- 事务型事实表 ---------- */
IF OBJECT_ID(N'dwd.fact_user_behavior', N'U') IS NOT NULL DROP TABLE dwd.fact_user_behavior;
GO
CREATE TABLE dwd.fact_user_behavior
(
    user_id       BIGINT      NOT NULL,
    item_id       BIGINT      NOT NULL,
    category_id   BIGINT      NOT NULL,
    behavior_code VARCHAR(10) NOT NULL,
    event_ts      BIGINT      NOT NULL,       -- 原始 Unix 时间戳（UTC）
    event_time    DATETIME2(0) NOT NULL,      -- 北京时间（UTC+8）
    dt            DATE        NOT NULL,       -- 行为日期（北京时间），用于分区/过滤
    date_key      INT         NOT NULL,
    hour_key      TINYINT     NOT NULL,
    behavior_cnt  INT         NOT NULL DEFAULT 1  -- 同小时原始记录次数；不据此断言重复上报
);
GO
