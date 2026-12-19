# 淘宝用户行为离线数据仓库

基于阿里天池《淘宝移动端用户行为数据集》，采用 Kimball 维度建模与 ODS-DWD-DWS-ADS 四层架构，
实现从数据获取、清洗、分层建模、ETL、质量校验到 ECharts 可视化看板的完整离线数仓闭环。

## 项目规模

| 项目 | 数值 |
| --- | --- |
| 原始行为日志 | 12,256,906 行 |
| 时间范围 | 2014-11-18 ~ 2014-12-18（北京时间，UTC+8） |
| 用户 / 商品 / 类目 | 10,000 / 2,876,947 / 8,916 |
| DWD 事实表 | 6,213,379 行（五元组去重，behavior_cnt 保留总次数） |
| 分层 | ODS 2 表、DWD 1 事实 + 6 维度、DWS 12 表、ADS 17 表 |
| 质量校验 | 19 项，全部通过 |
| 核心 KPI | PV 11,550,581、UV 10,000、购买用户 8,886、复购率 91.69% |

## 目录结构

```
数据仓库/
├─ etl/                        # Python ETL 编排与装载
│  ├─ run_all.py               # 一键执行：下载→预处理→建库→分层加载→质检→导出
│  ├─ 00_download_data.py      # HTTP Range 分片并行下载（curl）
│  ├─ 01_prepare_data.py       # 解压、字段/行为/时间校验、按原始六字段原样输出 CSV
│  ├─ 10_load_ods.py           # BULK INSERT 批量装载 ODS
│  ├─ 03_quality_check.py      # 19 项分层数据质量校验
│  ├─ 04_export_dashboard_data.py  # 导出 JSON 与 bundle.js
│  ├─ run_sql_file.py          # 执行单个 SQL 脚本
│  └─ config.py                # 数据库连接与路径配置
├─ sql/                        # 分层 DDL 与加工 SQL
│  ├─ 00_init_database.sql     # 建库与 ods/dwd/dws/ads Schema
│  ├─ 10_ods_ddl.sql
│  ├─ 20_dwd_ddl.sql  / 21_dwd_load.sql  / 22_dwd_dim_load.sql
│  ├─ 30_dws_ddl.sql  / 31_dws_load.sql
│  ├─ 40_ads_ddl.sql  / 41_ads_load.sql
│  └─ 50_subject_analysis_examples.sql  # 四个主题域的面向主题分析示例查询
├─ dashboard/                  # ECharts 静态看板（免服务器可直接打开）
│  ├─ index.html
│  ├─ assets/ (app.js, style.css, echarts.min.js)
│  └─ data/ (JSON 数据与 bundle.js)
├─ docs/                       # 报告、PPT、生成脚本与图片
│  ├─ 课程设计文档/            # 01 背景～05 物理设计 + 06 面向主题分析与建模方法
│  ├─ 淘宝用户行为离线数据仓库_期末大作业.docx
│  ├─ 淘宝用户行为离线数据仓库_答辩.pptx
│  ├─ 答辩演示脚本.md
│  ├─ make_diagrams.py / generate_report.py / make_ppt.py
│  └─ images/
├─ data/                       # 原始 zip、六字段 CSV、审计 Profile
├─ logs/                       # 运行日志与 quality_report.json
└─ README.md
```

## 环境要求

- Windows 10/11
- SQL Server 2019 Developer Edition（或更高），启用 Windows 身份认证，本机实例 `localhost`
- ODBC Driver 17 for SQL Server
- Python 3.9+（推荐 Anaconda），依赖：
  ```bash
  pip install pyodbc python-docx python-pptx matplotlib PyMuPDF pywin32
  ```
- `curl`（Windows 10+ 自带）与 `sqlcmd`（随 SQL Server 客户端工具安装）

数据库连接参数通过环境变量覆盖：`DW_SERVER`、`DW_DATABASE`、`DW_ODBC_DRIVER`。

## 一键运行

在项目根目录执行：

```bash
python etl/run_all.py
```

流程：下载（首次）→ 预处理 → 建库建 Schema → ODS DDL/装载 → DWD → DWS → 维度回灌 → ADS
→ 19 项质检 → 导出看板数据。全过程幂等，可重复执行；日志写入 `logs/etl_run_*.log`。

首次运行若 `data/taobao_behavior_sample.zip` 不存在，会自动从公开镜像下载。

### 分步执行

```bash
python etl/00_download_data.py
python etl/01_prepare_data.py
sqlcmd -S localhost -E -b -i sql/00_init_database.sql
python etl/run_sql_file.py sql/10_ods_ddl.sql
python etl/run_sql_file.py sql/20_dwd_ddl.sql
python etl/run_sql_file.py sql/30_dws_ddl.sql
python etl/run_sql_file.py sql/40_ads_ddl.sql
python etl/10_load_ods.py
python etl/run_sql_file.py sql/21_dwd_load.sql
python etl/run_sql_file.py sql/31_dws_load.sql
python etl/run_sql_file.py sql/22_dwd_dim_load.sql
python etl/run_sql_file.py sql/41_ads_load.sql
python etl/03_quality_check.py
python etl/04_export_dashboard_data.py
```

## 查看看板

方式一（直接打开）：双击 `dashboard/index.html`，`bundle.js` 已内联全部数据，无需服务器。

方式二（本地服务）：

```bash
cd dashboard
python -m http.server 8000
# 浏览器访问 http://localhost:8000
```

六个页面支持 hash 深链接：
`#overview` 数仓概览、`#dashboard` 大盘概览、`#funnel` 转化漏斗、
`#retention` 留存复购、`#product` 商品类目、`#user` 用户时段。
日期筛选对六个页面全部生效（商品/用户页基于日粒度明细实时重算），
支持类目柱条下钻 Top 商品与上卷返回。
也可通过 `?from=2014-12-01&to=2014-12-07` 直接指定区间，如
`index.html?from=2014-12-01&to=2014-12-07#product`。

## 交付物

- 报告：`docs/淘宝用户行为离线数据仓库_期末大作业.docx`
- 答辩 PPT：`docs/淘宝用户行为离线数据仓库_答辩.pptx`
- 演示/录屏脚本：`docs/答辩演示脚本.md`
- 质量报告：`logs/quality_report.json`

重新生成报告与 PPT（需已存在 `dashboard/data`、`logs/quality_report.json` 与数据库）：

```bash
cd docs
python make_diagrams.py
python generate_report.py
python make_ppt.py
```


## 建模方法与分层关系（核心说明）

- **面向主题**：按 **用户、商品、流量、转化** 四个主题域组织分析，每个主题域有业务问题、指标、DWS/ADS 支撑表与看板页面，共享 6 个一致性维度（日期、小时、行为、用户、商品、类目），支持跨主题分析（如流量×转化、商品×转化、用户×商品）。示例 SQL 见 `sql/50_subject_analysis_examples.sql`。
- **事实表设计**：按 Kimball 四步法推导——业务过程（用户浏览/收藏/加购/购买商品）→ 粒度（用户×商品×类目×行为×时刻，五元组去重后一行）→ 维度（6 个一致性维度）→ 事实（`behavior_cnt`，可加）。事实表类型为**事务事实表**；数据中没有独立周期快照与订单流程节点，周期快照与累积快照不单独建 DWD 表（DWS 日/周期汇总由事务事实派生）。
- **概念/逻辑结构表达**：概念结构用**总线矩阵（业务过程 × 一致性维度）+ 维度—事实关系图**表达，逻辑结构用**星型模型（事实表 FK → 维度表 PK）**表达；**不使用数据库 E-R 图**（E-R 图面向关系数据库/3NF，不是数仓表示）。
- **星型模型与 ODS-DWD-DWS-ADS 分层**：二者正交。星型模型是建模方法，分层是数据加工架构。**星型模型落地在 DWD**（1 张事务事实表 + 6 张一致性维度表）；**DWS** 是基于星型的派生聚合事实层（按主题域做日/周期汇总，复用一致性维度键，不另建维表）；**ADS** 是面向看板的应用宽表层（预计算比率/TopN/分桶）；**ODS** 为贴源层，不套用星型模型。

详细说明见 [docs/课程设计文档/06_面向主题分析与建模方法.md](docs/课程设计文档/06_面向主题分析与建模方法.md)，以及 `03_概念设计.md` 3.4～3.7、`04_逻辑设计.md` 第 2 节。

## 口径说明

- **时间**：源数据 `time` 为北京时间墙钟字符串，ODS 原样保留六字段原文；视图 `ods.v_user_behavior` 将其解析为 Unix 时间戳，DWD 加工时按 UTC+8 还原为北京时间与 `dt` / `hour_key`。
- **区间口径**：商品与用户页按日粒度明细在浏览器端重算，商品浏览/加购/购买次数与精确值一致；类目、小时的 UV 与转化率采用“各日去重后累计”口径（全周期仍使用 ADS 去重口径）。
- **去重**：按 `user_id + item_id + category_id + behavior_code + event_ts` 五元组去重，
  `behavior_cnt` 记录合并前的日志条数，因此行为总量不丢失（DWD 合计 = ODS 行数）。
- **漏斗**：采用“到达口径”逐层嵌套（浏览 ⊇ 收藏/加购/购买），保证各环节转化率 ≤ 1。
- **归类**：数据集仅含行为日志，不含退款/退货，购买指 `behavior_type = 4` 的日志次数。
- **复购**：周期内购买次数 ≥ 2 的用户数 / 购买用户数。

## 小组成员与分工

| 成员 | 分工 |
| --- | --- |
| A（姓名，学号） | 需求分析、概念/逻辑/物理设计、DWD 清洗与星型建模 |
| B（姓名，学号） | DWS 主题汇总、ADS 指标开发与数据质量校验 |
| C（姓名，学号） | 可视化看板设计与多维分析、PPT 制作与演示录制 |
| D（姓名，学号） | 数据获取预处理、ETL 调度部署、报告统稿 |
