# Supply Chain Analytics Pipeline — 供应链数据分析看板

## 项目说明
基于 **DataCo Smart Supply Chain** 数据集（Kaggle），构建端到端供应链分析流水线。从原始订单/物流 CSV 出发，经过数据清洗、指标计算、需求预测三个阶段，最终输出一份**深色科技风交互式 HTML 看板**，支持中英文一键切换。

## 原材料

### 数据集
| 文件 | 说明 |
|------|------|
| `DataCoSupplyChainDataset.csv` | 主数据集，约 18 万条订单记录，涵盖订单、物流、产品、客户等字段 |
| `DescriptionDataCoSupplyChain.csv` | 字段说明（数据字典） |
| `tokenized_access_logs.csv` | 用户访问日志（备用） |

### 技术栈
- Python 3.x + pandas + numpy + PyYAML
- Chart.js 4.4.1（浏览器端可视化）
- 纯 HTML/CSS/JS，无后端依赖

## 方法论

### 流水线架构

```
CSV 原始数据 → ingest.py → analysis.py → forecast.py → report.py → HTML 看板
```

四个模块职责如下：

| 阶段 | 模块 | 核心工作 |
|------|------|----------|
| **数据清洗** | `src/ingest.py` | 编码检测、列名标准化、日期解析、缺失值填充（数值→中位数，分类→众数）、IQR 异常值裁剪、类型转换、衍生特征（发货延迟天数、is_late、利润率等） |
| **指标分析** | `src/analysis.py` | KPI 汇总、ABC 分类、库存指标（安全库存 / 再订货点 / 周转率 / 库存天数）、满足率分析、物流绩效、月度趋势（含 MoM% / YoY%）、市场与客户分群、预警检测 |
| **需求预测** | `src/forecast.py` | 移动平均（7/14/30 天窗口）、简单指数平滑（SES，alpha 网格搜索最优化）、双指数平滑（Holt 线性趋势）；按 RMSE 自动选优；30 天预测 + 95% 置信区间 |
| **看板生成** | `src/report.py` | 将所有分析结果序列化为 JSON 嵌入自包含 HTML；7 个标签页；Chart.js 交互图表；i18n 中英文切换；深色科技主题 |

### 核心指标一览

**供应链 KPI：**
总收入、总利润、利润率、平均订单金额、延迟交付率、订单完成率、取消率

**ABC 分类：**
按累计收入贡献排序 — A 类（前 80%）、B 类（80–95%）、C 类（剩余）

**库存指标：**
- 安全库存 = Z × √(LT × σ_d² + d² × σ_LT²)，Z = 1.65（95% 服务水平）
- 再订货点 = 平均日需求 × 平均前置时间 + 安全库存
- 库存周转率 = 年需求 / 平均库存
- 库存天数 = 365 / 周转率

**预警系统（分组卡片式）：**
- 高延迟风险：品类延迟率 > 55%
- 库存积压：周转率 < 5
- A 类产品亏损：A 类产品利润为负
- 异常取消：月取消率 > 3%

## 主交付件

### `output/reports/supply_chain_dashboard.html` — 交互式供应链看板

| 标签页 | 内容 |
|--------|------|
| **总览** | KPI 卡片（收入 / 利润 / 利润率 / 延迟率 / 完成率等）+ 收入与利润趋势 + 品类分布 |
| **趋势** | 月度订单量 / 数量趋势 + 营收增长率（柱状+折线双轴图：绝对值 + MoM% + YoY%） |
| **库存 & ABC** | ABC 分类饼图 + 库存指标表（安全库存 / 再订货点 / 周转率 / 库存天数） |
| **物流** | 各物流方式绩效（平均天数 / 延迟率 / 平均收入）+ 交付状态分布 |
| **市场** | 各市场收入利润 + 客户分群分析（柱+线双轴图：绝对值 + 占比%） |
| **预测** | 全局需求预测 + Top-5 品类预测 + 月度收入预测（实际值 + 拟合值 + 预测值 + 置信区间） |
| **预警** | 分组预警卡片（危险/警告级别，每组显示规则描述 + 命中项列表） |

### 看板核心特色
1. **深色科技主题**：渐变色 KPI 卡片 + 悬停动效
2. **中英文切换**：`data-i18n` 属性 + JS 字典系统，一键切换所有文本、图表标签、表格和预警
3. **双轴组合图表**：柱状图显示绝对值（左轴），折线图显示百分比变化率（右轴）
4. **分组预警**：按风险类型聚合，每组有标题、规则描述、计数徽章和详情列表
5. **全自包含**：单个 HTML 文件，仅依赖 Chart.js CDN，可直接用浏览器打开
6. **幂等更新**：每次运行覆盖输出，数据更新后重跑即可刷新看板

## 项目结构

```
Supply-Chain-Analytics-Pipeline/
├── README.md                          # 本文件
├── config.yaml                        # 全局配置（路径、阈值、预测参数、主题色）
├── requirements.txt                   # Python 依赖
├── run_pipeline.bat                   # Windows 一键运行脚本
├── DataCoSupplyChainDataset.csv       # 主数据集
├── DescriptionDataCoSupplyChain.csv   # 数据字典
├── src/
│   ├── ingest.py                      # Stage 1：数据清洗
│   ├── analysis.py                    # Stage 2：指标分析
│   ├── forecast.py                    # Stage 3：需求预测
│   └── report.py                      # Stage 4：看板生成（主入口）
├── output/
│   └── reports/
│       └── supply_chain_dashboard.html  # 生成的交互式看板
└── skills/
    └── supply-chain-analytics/
        └── SKILL.md                   # Cowork 复用 Skill 文档
```

## 使用方式

### 方式一：一键运行（推荐）
双击 `run_pipeline.bat`，脚本自动检查 Python → 安装依赖 → 运行流水线 → 浏览器打开看板。

### 方式二：手动运行
```bash
pip install -r requirements.txt
python src/report.py
```
生成的看板文件位于 `output/reports/supply_chain_dashboard.html`，用浏览器直接打开即可。

### 自定义配置
编辑 `config.yaml` 可调整：
- 数据文件路径与编码
- ABC 分类阈值（默认 A=80%, B=95%）
- 安全库存服务水平 Z 值（默认 1.65 = 95%）
- 预测窗口、步长、最小数据量
- 主题色（primary / secondary / success / warning / danger）

## 适配新数据集

本流水线可快速适配其他供应链数据集：
1. 将新 CSV/Excel 放入项目目录
2. 修改 `config.yaml` 的 `main_file` 和 `encoding`
3. 修改 `src/ingest.py` 中的列名映射（对齐到标准概念：order_date, sales, quantity, category, shipping_days 等）
4. 根据数据特点调整 `analysis.py` 的预警阈值
5. 运行 `python src/report.py`

分析逻辑、预测方法和看板生成层与具体数据集无关，只要清洗层输出标准化列名即可。

## 依赖

| 包 | 版本 | 用途 |
|----|------|------|
| pandas | ≥ 1.5.0 | 数据处理 |
| numpy | ≥ 1.23.0 | 数值计算 |
| pyyaml | ≥ 6.0 | 配置文件解析 |

## 数据分析思考

> - 数据分析师的工作门槛大幅下降：我19年在量化公司实习，光是用numpy和pandas洗数据，就占了所有工作的80%-90%。虽然随着各家数据供应商卷数据质量，这个活现在应该没有之前那么累了，但是这显然是一项推理远远不如计算的工作。
> - 数据分析会不会被替代：我的答案是不会，AI时代人的价值不是完成工作，而是【找到值得被解决的问题，并给出对未来的判断】。因此，数据分析师（以及所有分析岗位）的价值，将回归到分析这件事本身，竞争力不来源于谁增删改查更快、谁画图更快，而来自对业务本身的理解。
> - 对自身工作的启示：少做重复工作，多思考业务模式、行业趋势、竞争格局，做对的事情>做对事情。毕竟把活干好这一块，谁也不如AI。
