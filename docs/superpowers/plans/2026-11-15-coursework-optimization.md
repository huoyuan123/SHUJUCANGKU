# 课程项目优化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 修复指标与复现问题，实际跑通数仓，并交付符合课程模板的 Word 报告。

**Architecture:** 保留现有 Python ETL、SQL Server 四层数仓和原生 ECharts 看板。以独立行为测试、SQL 对账和文档渲染作为验收依据。

**Tech Stack:** Python 3.9+、SQL Server 2019+、ODBC Driver 17、JavaScript、ECharts、python-docx。

**Spec:** docs/superpowers/specs/2026-11-15-coursework-optimization-design.md

## Global Constraints

- 使用真实公开数据；不伪造结果、姓名、学号或分工。
- 最终材料只生成 Word，模板位于项目根目录；不制作 PPT。
- 保留新增的八份课程资料；使用当前目录 codex/coursework-optimization 分支。
- 北京时间小时粒度，合并计数保量；行为到达口径不声称先后转化。

## Review Focus

- 单日、跨日、全周期筛选：用户去重与嵌套人数一致，购买无浏览者不误计。
- 活跃天数的 7/8/9/10/19/20 边界及只购买用户。
- 清洗、非法记录和合并计数的数量对账，不以 <= 掩盖丢失。
- 非默认数据库连接、路径包含中文、下载文件损坏或缺失。
- 报告成员信息、模板章节、最新截图与数据库指标一致。

## Task 1 数据接入与可复现环境

**Files:** etl/config.py、etl/00_download_data.py、etl/run_all.py、etl/run_sql_file.py、requirements.txt、tests/test_data_pipeline.py。

- [x] 先用本地 Range HTTP fixture 验证长度发现、损坏 ZIP 拒绝、下载恢复，不依赖公网稳定性。
- [x] 统一连接参数；初始化和 SQL 文件不得绕开 DW_SERVER/DW_DATABASE。
- [x] 安装隔离 Python 环境依赖，下载并校验真实数据、来源和 SHA-256。
- [x] 运行接入测试并保存运行证据。

## Task 2 修复业务指标和看板

**Files:** sql/21_dwd_load.sql、sql/22_dwd_dim_load.sql、sql/41_ads_load.sql、etl/04_export_dashboard_data.py、dashboard/assets/app.js、dashboard/index.html、tests/test_dashboard.py。

**Interfaces:** user_days 追加 pv/fav/cart 次数，保留前四个位置；layer_counts 导出所有表；元数据携带明确指标口径。

- [x] 先运行浏览器回归测试，观察单日漏斗、8–9 天桶和数仓表数失败。
- [x] 修复区间用户聚合、活动分桶、用户分层命名、加权留存与全层表数量。
- [x] 清除报告和界面上与小时粒度、行为到达口径相悖的说法。
- [x] 数据重导出后运行浏览器回归测试；对单日、跨日及全周期进行 SQL 对账。

## Task 3 质量检查与全链路运行

**Files:** etl/01_prepare_data.py、etl/03_quality_check.py、tests/test_warehouse.py、logs/quality_report.json。

- [x] 质量检查覆盖清洗剔除对账、事实粒度唯一、六维引用完整、完整日期区间和 KPI 跨层一致。
- [x] 运行 python etl/run_all.py，记录耗时、各层行数、质检结果。
- [x] 重复核心加工并比较关键指标，验证可重复性。
- [x] 刷新全部 JSON、bundle.js 和截图。

## Task 4 按模板生成报告

**Files:** docs/generate_report.py、docs/make_diagrams.py、docs/答辩演示脚本.md、README.md、docs/淘宝用户行为离线数据仓库_期末大作业.docx。

- [x] 模板路径改为项目根目录；成员信息来自项目配置，四人共同开发、学号留空。
- [x] 报告覆盖模板各章节，使用最新真实指标，统一粒度、行为到达、用户分层和加权留存定义。
- [x] 写明真实运行证据、已完成内容、数据限制及参考文献，更新使用说明。
- [x] 生成 Word，渲染每页并检查表格、图片、分页与字体。

## Task 5 整体验证与交付

- [x] 跑完整测试集和质量检查，浏览器检查六页和日期筛选。
- [x] 逐项对照设计验收，检查工作区不含用户资料的改动。
- [x] 做一次独立代码审查，修复实质问题后重新验证。
- [x] 报告最终交付路径与验证结果；按用户后续明确授权推送优化分支。

- [x] 按用户后续授权提交并推送 codex/coursework-optimization，核对远端 SHA。
