/* ============================================================
   40_ads_ddl.sql — ADS 层应用宽表（直接服务看板）
   ============================================================ */
USE taobao_dw;
GO

/* 大盘日报 */
IF OBJECT_ID(N'ads.overview_daily', N'U') IS NOT NULL DROP TABLE ads.overview_daily;
GO
CREATE TABLE ads.overview_daily
(
    dt            DATE         NOT NULL PRIMARY KEY,
    dt_label      NVARCHAR(20) NOT NULL,
    weekday_name  NVARCHAR(10) NOT NULL,
    pv_cnt        BIGINT       NOT NULL,
    behavior_cnt  BIGINT       NOT NULL,
    uv            INT          NOT NULL,
    buyer_uv      INT          NOT NULL,
    buy_cnt       BIGINT       NOT NULL,
    pv_per_uv     DECIMAL(10,2) NOT NULL,
    buyer_rate    DECIMAL(10,4) NOT NULL
);
GO

/* 整体漏斗 */
IF OBJECT_ID(N'ads.funnel_overall', N'U') IS NOT NULL DROP TABLE ads.funnel_overall;
GO
CREATE TABLE ads.funnel_overall
(
    step_no         TINYINT      NOT NULL PRIMARY KEY,
    step_name       NVARCHAR(10) NOT NULL,
    user_cnt        BIGINT       NOT NULL,
    conv_from_prev  DECIMAL(10,4) NULL,
    conv_from_first DECIMAL(10,4) NOT NULL
);
GO

/* 日漏斗 */
IF OBJECT_ID(N'ads.funnel_daily', N'U') IS NOT NULL DROP TABLE ads.funnel_daily;
GO
CREATE TABLE ads.funnel_daily
(
    dt            DATE PRIMARY KEY,
    pv_uv         INT  NOT NULL,
    fav_uv        INT  NOT NULL,
    cart_uv       INT  NOT NULL,
    buy_uv        INT  NOT NULL,
    pv_to_fav     DECIMAL(10,4) NOT NULL,
    fav_to_cart   DECIMAL(10,4) NOT NULL,
    cart_to_buy   DECIMAL(10,4) NOT NULL,
    pv_to_buy     DECIMAL(10,4) NOT NULL
);
GO

/* 次日留存 */
IF OBJECT_ID(N'ads.retention_daily', N'U') IS NOT NULL DROP TABLE ads.retention_daily;
GO
CREATE TABLE ads.retention_daily
(
    dt                DATE NOT NULL PRIMARY KEY,
    active_uv         INT  NOT NULL,
    next_day_active_uv INT NOT NULL,
    retention_rate    DECIMAL(10,4) NULL
);
GO

/* 复购概览（单行） */
IF OBJECT_ID(N'ads.repurchase_summary', N'U') IS NOT NULL DROP TABLE ads.repurchase_summary;
GO
CREATE TABLE ads.repurchase_summary
(
    buyer_uv            INT           NOT NULL,
    repurchase_uv       INT           NOT NULL,
    repurchase_rate     DECIMAL(10,4) NOT NULL,
    avg_buy_cnt_per_buyer DECIMAL(10,2) NOT NULL,
    repeat_buyers_ge3   INT           NOT NULL,
    repeat_buyers_ge3_rate DECIMAL(10,4) NOT NULL
);
GO

/* 购买次数分布 */
IF OBJECT_ID(N'ads.repurchase_dist', N'U') IS NOT NULL DROP TABLE ads.repurchase_dist;
GO
CREATE TABLE ads.repurchase_dist
(
    buy_cnt_bucket NVARCHAR(20) NOT NULL PRIMARY KEY,
    bucket_order   TINYINT      NOT NULL,
    user_cnt       INT          NOT NULL
);
GO

/* 热门商品 TopN */
IF OBJECT_ID(N'ads.top_items', N'U') IS NOT NULL DROP TABLE ads.top_items;
GO
CREATE TABLE ads.top_items
(
    rank_no      INT    NOT NULL PRIMARY KEY,
    item_id      BIGINT NOT NULL,
    category_id  BIGINT NOT NULL,
    pv_cnt       BIGINT NOT NULL,
    cart_cnt     BIGINT NOT NULL,
    buy_cnt      BIGINT NOT NULL,
    buyer_uv     BIGINT NOT NULL,
    conversion_rate DECIMAL(10,4) NOT NULL
);
GO

/* 热门类目 */
IF OBJECT_ID(N'ads.category_kpi', N'U') IS NOT NULL DROP TABLE ads.category_kpi;
GO
CREATE TABLE ads.category_kpi
(
    rank_no        INT    NOT NULL PRIMARY KEY,
    category_id    BIGINT NOT NULL,
    pv_cnt         BIGINT NOT NULL,
    uv             BIGINT NOT NULL,
    buy_cnt        BIGINT NOT NULL,
    buyer_uv       BIGINT NOT NULL,
    conversion_rate DECIMAL(10,4) NOT NULL,
    pv_share       DECIMAL(10,4) NOT NULL
);
GO

/* 24 小时行为趋势 */
IF OBJECT_ID(N'ads.hour_trend', N'U') IS NOT NULL DROP TABLE ads.hour_trend;
GO
CREATE TABLE ads.hour_trend
(
    hour_key     TINYINT NOT NULL PRIMARY KEY,
    pv_cnt       BIGINT  NOT NULL,
    buy_cnt      BIGINT  NOT NULL,
    uv           BIGINT  NOT NULL,
    buyer_uv     BIGINT  NOT NULL,
    pv_share     DECIMAL(10,4) NOT NULL,
    conversion_rate DECIMAL(10,4) NOT NULL
);
GO

/* 星期行为趋势 */
IF OBJECT_ID(N'ads.weekday_trend', N'U') IS NOT NULL DROP TABLE ads.weekday_trend;
GO
CREATE TABLE ads.weekday_trend
(
    weekday_num  TINYINT      NOT NULL PRIMARY KEY,
    weekday_name NVARCHAR(10) NOT NULL,
    pv_cnt       BIGINT       NOT NULL,
    buy_cnt      BIGINT       NOT NULL,
    uv           BIGINT       NOT NULL,
    buyer_uv     BIGINT       NOT NULL,
    conversion_rate DECIMAL(10,4) NOT NULL
);
GO

/* 用户分层（活跃与购买行为） */
IF OBJECT_ID(N'ads.user_segment', N'U') IS NOT NULL DROP TABLE ads.user_segment;
GO
CREATE TABLE ads.user_segment
(
    segment_code NVARCHAR(20) NOT NULL PRIMARY KEY,
    segment_name NVARCHAR(30) NOT NULL,
    user_cnt     INT          NOT NULL,
    user_ratio   DECIMAL(10,4) NOT NULL,
    buyer_cnt    INT          NOT NULL,
    avg_behavior DECIMAL(12,2) NOT NULL,
    avg_buy      DECIMAL(12,2) NOT NULL,
    segment_order TINYINT     NOT NULL
);
GO

/* 加购未购商品排行 */
IF OBJECT_ID(N'ads.cart_no_buy_items', N'U') IS NOT NULL DROP TABLE ads.cart_no_buy_items;
GO
CREATE TABLE ads.cart_no_buy_items
(
    rank_no     INT    NOT NULL PRIMARY KEY,
    item_id     BIGINT NOT NULL,
    category_id BIGINT NOT NULL,
    cart_uv     BIGINT NOT NULL,
    buyer_uv    BIGINT NOT NULL,
    abandon_uv  BIGINT NOT NULL,
    cart_to_buy_rate DECIMAL(10,4) NOT NULL
);
GO

/* 行为构成 */
IF OBJECT_ID(N'ads.behavior_mix', N'U') IS NOT NULL DROP TABLE ads.behavior_mix;
GO
CREATE TABLE ads.behavior_mix
(
    behavior_code VARCHAR(10)  NOT NULL PRIMARY KEY,
    behavior_name NVARCHAR(10) NOT NULL,
    behavior_cnt  BIGINT       NOT NULL,
    ratio         DECIMAL(10,4) NOT NULL,
    user_cnt      BIGINT       NOT NULL
);
GO

/* 用户活跃天数分布 */
IF OBJECT_ID(N'ads.user_activity_dist', N'U') IS NOT NULL DROP TABLE ads.user_activity_dist;
GO
CREATE TABLE ads.user_activity_dist
(
    active_days_bucket NVARCHAR(20) NOT NULL PRIMARY KEY,
    bucket_order       TINYINT      NOT NULL,
    user_cnt           INT          NOT NULL,
    user_ratio         DECIMAL(10,4) NOT NULL
);
GO

/* 类目-商品下钻表（热门类目下的 Top 商品） */
IF OBJECT_ID(N'ads.category_top_items', N'U') IS NOT NULL DROP TABLE ads.category_top_items;
GO
CREATE TABLE ads.category_top_items
(
    category_id  BIGINT NOT NULL,
    item_rank    TINYINT NOT NULL,
    item_id      BIGINT NOT NULL,
    pv_cnt       BIGINT NOT NULL,
    buy_cnt      BIGINT NOT NULL,
    buyer_uv     BIGINT NOT NULL,
    conversion_rate DECIMAL(10,4) NOT NULL,
    CONSTRAINT pk_category_top_items PRIMARY KEY (category_id, item_rank)
);
GO

/* 买家层级分布 */
IF OBJECT_ID(N'ads.buyer_level_dist', N'U') IS NOT NULL DROP TABLE ads.buyer_level_dist;
GO
CREATE TABLE ads.buyer_level_dist
(
    buyer_level  NVARCHAR(20) NOT NULL PRIMARY KEY,
    level_order  TINYINT      NOT NULL,
    user_cnt     INT          NOT NULL,
    user_ratio   DECIMAL(10,4) NOT NULL,
    avg_buy      DECIMAL(12,2) NOT NULL
);
GO

/* KPI 字典：口径统一说明，供报告与看板使用 */
IF OBJECT_ID(N'ads.kpi_dict', N'U') IS NOT NULL DROP TABLE ads.kpi_dict;
GO
CREATE TABLE ads.kpi_dict
(
    kpi_code    VARCHAR(40)   NOT NULL PRIMARY KEY,
    kpi_name    NVARCHAR(50)  NOT NULL,
    kpi_value   NVARCHAR(50)  NOT NULL,
    unit        NVARCHAR(20)  NULL,
    definition  NVARCHAR(400) NOT NULL
);
GO
