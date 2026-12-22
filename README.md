# 淘宝用户行为数仓系统的设计与实现

本项目以淘宝移动端用户行为公开历史样本为数据源，使用 Python、SQL Server 和 ECharts，实现真实数据下载、小时粒度建模、ODS-DWD-DWS-ADS 分层加工、质量对账与静态分析看板。

最终课程报告按根目录的《期末大作业文档模版.docx》生成：
[期末大作业报告](docs/淘宝用户行为离线数据仓库_期末大作业.docx)。

## 课程设计文档

[项目背景](docs/课程设计文档/01_项目背景.md) · [需求分析](docs/课程设计文档/02_需求分析.md) · [概念设计](docs/课程设计文档/03_概念设计.md) · [逻辑设计](docs/课程设计文档/04_逻辑设计.md) · [物理设计](docs/课程设计文档/05_物理设计.md) · [面向主题分析与建模方法](docs/课程设计文档/06_面向主题分析与建模方法.md)

文档结构与跨主题选题参考 [SHUJUCANGKU](https://github.com/huoyuan123/SHUJUCANGKU/tree/9e4e3b58ddab8199eb1c5c309ec992dc33740746)，按本项目的表结构、指标口径和实测结果重新编写。

## 成员

| 姓名 | 学号 | 分工 |
|---|---|---|
| 经伟昊 | | 共同参与项目开发 |
| 霍俊燃 | | 共同参与项目开发 |
| 郑宗豪 | | 共同参与项目开发 |
| 杜奕含 | | 共同参与项目开发 |

成员信息统一保存在 project.json，报告生成时读取该文件。


## 建模方法与分层关系

- **面向主题**：按用户、商品、流量、转化四个主题域组织分析，每个主题域映射到 DWS 支撑表、ADS 应用指标与看板页面，共享日期、小时、行为、用户、商品、类目 6 个一致性维度；看板提供跨主题分析页（用户×商品、商品×转化、流量×转化）。
- **事实表设计**：按 Kimball 四步法（选择业务过程 → 声明粒度 → 确定维度 → 确定事实）推导。业务过程为用户浏览/收藏/加购/购买商品；粒度为用户 × 商品 × 类目 × 行为 × 北京时间小时的记录集合；度量为可加的 `behavior_cnt`。事实表类型为**事务事实表**；周期快照与累积快照不单独建 DWD 表（DWS 日/周期汇总由事务事实派生）。
- **概念/逻辑结构表达**：概念结构用**总线矩阵（业务过程 × 一致性维度）+ 维度—事实关系**表达，逻辑结构用**星型模型（事实表外键 → 维度表主键）**表达，不使用数据库 E-R 图。
- **星型模型与 ODS-DWD-DWS-ADS 分层**：二者正交。星型模型是建模方法，落地在 **DWD**（1 张事务事实表 + 6 张一致性维度表）；**DWS** 是基于星型模型的派生聚合事实层（按主题域汇总，复用一致性维度键，不另建维表）；**ADS** 是面向看板的应用宽表层；**ODS** 为贴源层，不套用星型模型。

详细说明见 [06_面向主题分析与建模方法.md](docs/课程设计文档/06_面向主题分析与建模方法.md) 及 02～04 号文档；示例查询见 [sql/50_subject_analysis_examples.sql](sql/50_subject_analysis_examples.sql)。

## 数据与模型

- 数据：Kaggle 镜像 yijiajia/taobao-userbehavior，固定版本 1，来源字段对应 tianchi_mobile_recommend_train_user。
- 日期：2014-11-18 至 2014-12-18，北京时间，源时间仅精确到小时。
- 原始记录：12,256,906 条；用户 10,000；商品 2,876,947；类目 8,916。
- DWD：6,213,379 个“用户 × 商品 × 类目 × 行为 × 小时”组合，behavior_cnt 合计仍为 12,256,906。
- 表数量：ODS 2、DWD 7（1 事实＋6 维度）、DWS 12、ADS 17，共 38 张。
- 当前样本实测：PV 11,550,581，购买日志 120,205，购买用户 8,886，购买日志复购率 91.69%，加权次日留存 79.75%。

同小时重复出现的行为不能直接认定为错误重复上报，因此这里只合并计数，不丢弃次数。公开镜像提供了可复验的获取路径，但不等于已独立核验原始采集过程。

压缩包为 134,707,448 字节，SHA-256：
68ba70bd6727033b71ef9780ece65933adff3e4310c4e21d76a11577d3b26ad1

下载脚本会核对 Range 响应、ZIP CRC 和源文件 SHA-256；本地缓存也必须匹配其原始来源审计，不会因更换 URL 被重新标记成另一份数据。

## 本地环境与运行

需要 Windows、SQL Server 2019 或更高版本、ODBC Driver 17 for SQL Server、Python 3.9+。SQL Server 使用 Windows 身份认证，服务账户需能读取项目 data 目录中的 CSV。

在 PowerShell 中执行：

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe etl/run_all.py
~~~

完整流程为：下载或验证缓存、预处理、建库与分层 DDL、ODS 批量装载、DWD 小时合并、DWS 汇总、画像维度回灌、ADS 指标、质检、JSON 导出。

该命令会重建本项目分层业务表，请使用专用数据库。默认数据库为 taobao_dw，连接配置可以覆盖：

~~~powershell
$env:DW_SERVER = 'localhost'
$env:DW_DATABASE = 'taobao_dw'
$env:DW_ODBC_DRIVER = 'ODBC Driver 17 for SQL Server'
~~~

数据库初始化和各 SQL 文件使用同一配置，不再固定访问 localhost.taobao_dw。可以分步执行：

~~~powershell
.\.venv\Scripts\python.exe etl/00_download_data.py
.\.venv\Scripts\python.exe etl/01_prepare_data.py
.\.venv\Scripts\python.exe etl/run_sql_file.py --initial-database master sql/00_init_database.sql
.\.venv\Scripts\python.exe etl/run_sql_file.py sql/10_ods_ddl.sql sql/20_dwd_ddl.sql sql/30_dws_ddl.sql sql/40_ads_ddl.sql
.\.venv\Scripts\python.exe etl/10_load_ods.py
.\.venv\Scripts\python.exe etl/run_sql_file.py sql/21_dwd_load.sql sql/31_dws_load.sql sql/22_dwd_dim_load.sql sql/41_ads_load.sql
.\.venv\Scripts\python.exe etl/03_quality_check.py
.\.venv\Scripts\python.exe etl/04_export_dashboard_data.py
~~~

这是人工触发的离线全量批处理，尚未实现每日增量、定时调度或实时链路。当前本机一次完整缓存数据重跑为 299 秒，含质检与导出，不含首次公网下载。

## 看板与指标口径

直接打开 dashboard/index.html；ECharts 和 bundle.js 均在本地，也可进入 dashboard 目录执行 python -m http.server 8000。

看板共七页，包括数仓概览、大盘概览、行为到达、留存复购、商品类目、用户时段和[跨主题分析](dashboard/index.html#cross)。支持日期筛选、页面直达和类目下钻。

跨主题页固定使用全周期画像。切换人群可查看该组互动最多的三个类目，下方两张图表始终面向全部用户。返回其他页面时保留原日期选择。在 SSMS 中选择目标数仓后运行[只读分析 SQL](sql/50_subject_analysis_examples.sql)，可以复核网页的三个结果集。重新导出时由 Python 执行同一份查询。

- **行为到达**：按用户在所选区间重新去重。“收藏及更深”包含收藏、加购或购买，“加购及更深”包含加购或购买；均要求该区间内有浏览。这不是同商品、按时间先后发生的顺序漏斗。
- **留存**：采用 Σ次日回访用户 / Σ观察日活跃用户的加权口径。选择观察日期后，次日允许位于区间外；数据末日没有次日数据，不纳入。
- **复购**：购买日志次数不少于 2 次的用户 / 购买用户。源数据没有订单号，不能称为订单复购率。
- **用户行为分层**：最近活跃、活跃天数、购买日志次数，不含金额；不是标准金额型 RFM。并列评分按 user_id 排序以保证可重复。
- **类目与小时自选区间**：日汇总后累计，明确展示活跃人日、购买人日及加权日购买率；全周期采用周期去重人数，两种口径不能直接混比。
- **商品榜单**：自选区间在导出候选集内重排，不保证任意区间全库精确 TopN。商品“购买/浏览次数比”与用户购买率是不同指标。
- **加购未购**：区间内同一用户同一商品有加购而无购买，不判断行为顺序，不等同严格弃单率。

例如筛选 2014-12-12：行为到达人数为 7,718 / 5,477 / 4,970 / 3,896。筛选 2014-11-18 至 2014-12-17：活跃 8–9 天用户为 433，至少 10 天为 8,576。

## 质量检查与测试

本次 35 项数据质量检查通过，包含输入与剔除对账、小时粒度唯一、六维引用完整、日期覆盖、分桶边界及加权留存口径。

关键对账公式为：
ODS 行数 = DWD 行为次数 + 经过审计的清洗剔除行数。
小时合并本身不会造成行为次数减少。

~~~powershell
$env:DW_TEST_SQL = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

未设置 DW_TEST_SQL 时跳过需要本地 SQL Server 的集成检查，其余下载、预处理、浏览器和文档测试仍执行。浏览器测试需要 Chromium。

运行证据：
- logs/quality_report.json：分层质量结果与数据来源 SHA-256。
- logs/etl_run_*.log：每次 ETL 阶段耗时和状态。
- data/data_profile.json：输入、格式规范化与 DWD 剔除审计。
- data/taobao_behavior_sample.source.json：下载渠道、版本、长度和 SHA-256。

原始数据与普通运行日志不纳入 Git；已发布的报告验收快照位于 docs/verification。

## 重新生成 Word 报告

~~~powershell
.\.venv\Scripts\python.exe docs/make_diagrams.py
.\.venv\Scripts\python.exe scripts/capture_dashboard.py
.\.venv\Scripts\python.exe docs/generate_report.py
~~~

报告读取已验证的 JSON 和审计数据，沿用课程模板的封面、成员表、章节及页面结构。无需在文档生成过程中重新连接数据库。快照缺失时先完整运行 ETL。

交付物包括 Word 报告与答辩 PPT（`docs/淘宝用户行为离线数据仓库_答辩.pptx`）；PPT 由 `docs/make_ppt.py` 生成。

## 目录

~~~text
etl/          数据接入、装载、分层编排、质量检查和导出
sql/          四层 DDL 与加工 SQL
dashboard/    ECharts 页面、本地资源与导出数据
tests/        下载、预处理、数据库配置、看板和报告回归测试
scripts/      当前看板截图与 Word 只读渲染工具
docs/         报告、PPT、图表、课程设计文档和验收快照
docs/课程设计文档/  01 项目背景～06 面向主题分析与建模方法
project.json  题目与成员信息
期末大作业文档模版.docx / 期末大作业要求.pdf  课程模板与要求
~~~
