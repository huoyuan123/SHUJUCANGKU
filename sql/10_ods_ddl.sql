/* ============================================================
   10_ods_ddl.sql — ODS 层贴源表
   设计原则：与源文件六个字段一一对应，不做行为映射、时间转换或数值改写。
   源文件 tianchi_mobile_recommend_train_user.csv 无表头，字段顺序：
     user_id,item_id,behavior_type,user_geohash,item_category,time
   ============================================================ */
USE taobao_dw;
GO

IF OBJECT_ID(N'ods.v_user_behavior', N'V') IS NOT NULL
    DROP VIEW ods.v_user_behavior;
GO
IF OBJECT_ID(N'ods.user_behavior_raw', N'U') IS NOT NULL
    DROP TABLE ods.user_behavior_raw;
GO

CREATE TABLE ods.user_behavior_raw
(
    user_id         BIGINT       NOT NULL,   -- 脱敏用户ID（原值）
    item_id         BIGINT       NOT NULL,   -- 脱敏商品ID（原值）
    behavior_type   TINYINT      NOT NULL,   -- 原始行为编码 1/2/3/4
    user_geohash    NVARCHAR(20) NULL,       -- 原始地理哈希（可为空）
    item_category   BIGINT       NULL,       -- 原始商品类目ID
    event_time_text NVARCHAR(20) NULL        -- 原始时间文本，如 2014-11-18 00
);
GO

/* 贴源视图：在 ODS 内派生统一时间戳，供 DWD 使用；
   原始字段原值仍保存在 ods.user_behavior_raw 中，可随时回溯。 */
CREATE OR ALTER VIEW ods.v_user_behavior
AS
SELECT
    user_id,
    item_id,
    behavior_type,
    user_geohash,
    item_category,
    event_time_text,
    DATEDIFF_BIG(SECOND, CONVERT(DATETIME2(0), '19700101'),
                 DATEADD(HOUR, -8, TRY_CONVERT(DATETIME2(0),
                     CASE WHEN LEN(event_time_text) IN (13, 16)
                          THEN event_time_text + ':00'
                          ELSE event_time_text END))) AS event_ts
FROM ods.user_behavior_raw;
GO

IF OBJECT_ID(N'ods.etl_load_log', N'U') IS NULL
BEGIN
    CREATE TABLE ods.etl_load_log
    (
        log_id        INT IDENTITY(1,1) PRIMARY KEY,
        layer         VARCHAR(10)   NOT NULL,
        table_name    VARCHAR(100)  NOT NULL,
        source_file   NVARCHAR(400) NULL,
        row_count     BIGINT        NULL,
        status        VARCHAR(20)   NOT NULL,
        message       NVARCHAR(1000) NULL,
        start_time    DATETIME2(3)  NOT NULL DEFAULT SYSDATETIME(),
        end_time      DATETIME2(3)  NULL
    );
END
GO
