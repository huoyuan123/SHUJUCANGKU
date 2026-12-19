/* ============================================================
   00_init_database.sql
   创建数仓数据库与 ODS/DWD/DWS/ADS 四个分层 Schema
   运行方式：
     sqlcmd -S localhost -E -i sql\00_init_database.sql
   ============================================================ */
IF DB_ID(N'taobao_dw') IS NULL
BEGIN
    CREATE DATABASE taobao_dw;
END
GO

USE taobao_dw;
GO

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'ods')
    EXEC(N'CREATE SCHEMA ods');
GO
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'dwd')
    EXEC(N'CREATE SCHEMA dwd');
GO
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'dws')
    EXEC(N'CREATE SCHEMA dws');
GO
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'ads')
    EXEC(N'CREATE SCHEMA ads');
GO
