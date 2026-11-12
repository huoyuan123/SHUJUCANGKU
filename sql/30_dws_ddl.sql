/* ============================================================
   30_dws_ddl.sql — DWS 层主题轻度汇总
   主题：用户日汇总 / 商品日汇总 / 类目日汇总 / 小时行为 /
         漏斗日汇总 / 留存 / 用户周期汇总 / 商品周期汇总 / 类目周期汇总
   ============================================================ */
USE taobao_dw;
GO

/* 用户日粒度汇总 */
IF OBJECT_ID(N'dws.user_day_agg', N'U') IS NOT NULL DROP TABLE dws.user_day_agg;
GO
CREATE TABLE dws.user_day_agg
(
    dt             DATE   NOT NULL,
    user_id        BIGINT NOT NULL,
    pv_cnt         INT    NOT NULL,
    fav_cnt        INT    NOT NULL,
    cart_cnt       INT    NOT NULL,
    buy_cnt        INT    NOT NULL,
    behavior_cnt   INT    NOT NULL,
    first_event_ts BIGINT NOT NULL,
    last_event_ts  BIGINT NOT NULL,
    CONSTRAINT pk_user_day_agg PRIMARY KEY (dt, user_id)
);
GO

/* 商品日粒度汇总 */
IF OBJECT_ID(N'dws.item_day_agg', N'U') IS NOT NULL DROP TABLE dws.item_day_agg;
GO
CREATE TABLE dws.item_day_agg
(
    dt          DATE   NOT NULL,
    item_id     BIGINT NOT NULL,
    category_id BIGINT NOT NULL,
    pv_cnt      INT    NOT NULL,
    fav_cnt     INT    NOT NULL,
    cart_cnt    INT    NOT NULL,
    buy_cnt     INT    NOT NULL,
    buyer_cnt   INT    NOT NULL,
    uv          INT    NOT NULL,
    CONSTRAINT pk_item_day_agg PRIMARY KEY (dt, item_id)
);
GO

/* 类目日粒度汇总 */
IF OBJECT_ID(N'dws.category_day_agg', N'U') IS NOT NULL DROP TABLE dws.category_day_agg;
GO
CREATE TABLE dws.category_day_agg
(
    dt          DATE   NOT NULL,
    category_id BIGINT NOT NULL,
    pv_cnt      INT    NOT NULL,
    fav_cnt     INT    NOT NULL,
    cart_cnt    INT    NOT NULL,
    buy_cnt     INT    NOT NULL,
    uv          INT    NOT NULL,
    buyer_uv    INT    NOT NULL,
    CONSTRAINT pk_category_day_agg PRIMARY KEY (dt, category_id)
);
GO

/* 小时 × 行为类型汇总 */
IF OBJECT_ID(N'dws.hour_behavior_agg', N'U') IS NOT NULL DROP TABLE dws.hour_behavior_agg;
GO
CREATE TABLE dws.hour_behavior_agg
(
    dt             DATE        NOT NULL,
    hour_key       TINYINT     NOT NULL,
    behavior_code  VARCHAR(10) NOT NULL,
    behavior_cnt   INT         NOT NULL,
    uv             INT         NOT NULL,
    CONSTRAINT pk_hour_behavior_agg PRIMARY KEY (dt, hour_key, behavior_code)
);
GO

/* 日漏斗（各环节去重用户数） */
IF OBJECT_ID(N'dws.funnel_day_agg', N'U') IS NOT NULL DROP TABLE dws.funnel_day_agg;
GO
CREATE TABLE dws.funnel_day_agg
(
    dt       DATE NOT NULL PRIMARY KEY,
    pv_uv    INT  NOT NULL,
    fav_uv   INT  NOT NULL,
    cart_uv  INT  NOT NULL,
    buy_uv   INT  NOT NULL
);
GO

/* 用户周期汇总（用于复购、RFM、用户分层） */
IF OBJECT_ID(N'dws.user_period_agg', N'U') IS NOT NULL DROP TABLE dws.user_period_agg;
GO
CREATE TABLE dws.user_period_agg
(
    user_id        BIGINT NOT NULL PRIMARY KEY,
    active_days    INT    NOT NULL,
    behavior_cnt   BIGINT NOT NULL,
    pv_cnt         BIGINT NOT NULL,
    fav_cnt        BIGINT NOT NULL,
    cart_cnt       BIGINT NOT NULL,
    buy_cnt        BIGINT NOT NULL,
    buy_item_cnt   BIGINT NOT NULL,
    buy_days       INT    NOT NULL,
    first_active_date DATE NULL,
    last_active_date  DATE NULL,
    first_buy_date    DATE NULL,
    last_buy_date     DATE NULL
);
GO

/* 商品周期汇总 */
IF OBJECT_ID(N'dws.item_period_agg', N'U') IS NOT NULL DROP TABLE dws.item_period_agg;
GO
CREATE TABLE dws.item_period_agg
(
    item_id     BIGINT NOT NULL PRIMARY KEY,
    category_id BIGINT NOT NULL,
    pv_cnt      BIGINT NOT NULL,
    fav_cnt     BIGINT NOT NULL,
    cart_cnt    BIGINT NOT NULL,
    buy_cnt     BIGINT NOT NULL,
    buyer_uv    BIGINT NOT NULL,
    cart_uv     BIGINT NOT NULL,
    uv          BIGINT NOT NULL
);
GO

/* 类目周期汇总 */
IF OBJECT_ID(N'dws.category_period_agg', N'U') IS NOT NULL DROP TABLE dws.category_period_agg;
GO
CREATE TABLE dws.category_period_agg
(
    category_id BIGINT NOT NULL PRIMARY KEY,
    pv_cnt      BIGINT NOT NULL,
    fav_cnt     BIGINT NOT NULL,
    cart_cnt    BIGINT NOT NULL,
    buy_cnt     BIGINT NOT NULL,
    uv          BIGINT NOT NULL,
    buyer_uv    BIGINT NOT NULL
);
GO

/* 小时周期汇总（跨行为类型去重用户） */
IF OBJECT_ID(N'dws.hour_agg', N'U') IS NOT NULL DROP TABLE dws.hour_agg;
GO
CREATE TABLE dws.hour_agg
(
    hour_key  TINYINT NOT NULL PRIMARY KEY,
    pv_cnt    BIGINT  NOT NULL,
    buy_cnt   BIGINT  NOT NULL,
    uv        BIGINT  NOT NULL,
    buyer_uv  BIGINT  NOT NULL
);
GO

/* 星期周期汇总 */
IF OBJECT_ID(N'dws.weekday_agg', N'U') IS NOT NULL DROP TABLE dws.weekday_agg;
GO
CREATE TABLE dws.weekday_agg
(
    weekday_num TINYINT NOT NULL PRIMARY KEY,
    pv_cnt      BIGINT  NOT NULL,
    buy_cnt     BIGINT  NOT NULL,
    uv          BIGINT  NOT NULL,
    buyer_uv    BIGINT  NOT NULL
);
GO

/* 行为构成周期汇总 */
IF OBJECT_ID(N'dws.behavior_period_agg', N'U') IS NOT NULL DROP TABLE dws.behavior_period_agg;
GO
CREATE TABLE dws.behavior_period_agg
(
    behavior_code VARCHAR(10) NOT NULL PRIMARY KEY,
    behavior_cnt  BIGINT      NOT NULL,
    user_cnt      BIGINT      NOT NULL
);
GO

/* 加购未购商品汇总（商品级：加购用户、购买用户、加购未购用户） */
IF OBJECT_ID(N'dws.cart_abandon_item_agg', N'U') IS NOT NULL DROP TABLE dws.cart_abandon_item_agg;
GO
CREATE TABLE dws.cart_abandon_item_agg
(
    item_id     BIGINT NOT NULL PRIMARY KEY,
    category_id BIGINT NOT NULL,
    cart_uv     BIGINT NOT NULL,
    buyer_uv    BIGINT NOT NULL,
    abandon_uv  BIGINT NOT NULL
);
GO
