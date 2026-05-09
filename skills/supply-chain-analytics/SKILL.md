---
name: supply-chain-analytics
description: "Use this skill whenever the user wants to build a supply chain data analytics pipeline or dashboard. Triggers include: any mention of 'supply chain', 'inventory analysis', 'ABC classification', 'demand forecast', 'inventory turnover', 'safety stock', 'fill rate', 'shipping performance', or requests to analyze order/logistics/warehouse data. Also trigger when the user has CSV/Excel files containing order data, shipping records, product catalogs, or customer purchase histories and wants to extract supply chain insights, compute KPIs, generate HTML dashboards, or create automated analysis reports. Works with ANY supply chain dataset — not limited to a specific schema. If the user mentions 'logistics dashboard', 'order analysis', 'delivery performance', or 'stock management', use this skill."
---

# Supply Chain Analytics Pipeline Skill

Build end-to-end supply chain analytics pipelines from raw order/logistics data to interactive HTML dashboards.

## When to Use

Trigger this skill when the user wants to:
- Analyze supply chain, logistics, or inventory data
- Build KPI dashboards from order/shipping/product datasets
- Compute inventory metrics (turnover, safety stock, reorder points)
- Run ABC classification on product portfolios
- Forecast demand using time series methods
- Generate automated analysis reports with alerts/warnings

## Pipeline Architecture

The pipeline follows a 4-stage architecture. Each stage is a standalone Python module that can be run independently or chained together:

```
data (CSV/Excel) → ingest.py → analysis.py → forecast.py → report.py → HTML Dashboard
```

### Stage 1: Data Ingestion (`ingest.py`)

Responsible for loading raw data and producing a clean, standardized DataFrame.

**Key steps:**
- Load CSV/Excel with encoding detection (try `utf-8`, fall back to `latin-1`)
- Standardize column names (strip whitespace, consistent casing)
- Parse date columns using `pd.to_datetime(format="mixed")`
- Handle missing values: numeric → median, categorical → mode, dates → drop rows
- Outlier treatment: IQR-based clipping at 1st/99th percentile on key numeric columns
- Type conversion: integers, floats, and categoricals
- Derive features: shipping delay days, is_late flag, year/month/quarter, profit margin, discount flag

**Adapting to new datasets:** The column names in `ingest.py` are dataset-specific. When working with a new dataset:
1. First read the data dictionary or first few rows to understand the schema
2. Map the new column names to the standard concepts: order_date, shipping_date, product_name, category, quantity, sales/revenue, profit, shipping_days, order_status, customer_id, market/region
3. Update the column references in `parse_dates()`, `handle_outliers()`, `convert_types()`, and `add_derived_features()`
4. The rest of the pipeline operates on the standardized column names produced by ingest

### Stage 2: Core Analysis (`analysis.py`)

Computes supply chain KPIs and generates analytical outputs.

**KPI Summary:**
- Total revenue, profit, profit margin, avg order value
- Late delivery rate, order completion rate, cancellation rate
- Customer count, product count, category count

**ABC Classification:**
- Sort products by cumulative revenue contribution
- A = top 80%, B = 80-95%, C = remaining (configurable via `config.yaml`)
- Output: per-product classification + summary stats per class

**Inventory Metrics (per category):**
- Average daily demand and standard deviation
- Average lead time from actual shipping data
- Safety Stock = Z * sqrt(LT * sigma_d^2 + d^2 * sigma_LT^2) where Z = 1.65 for 95% service level
- Reorder Point = avg_demand * avg_lead_time + safety_stock
- Inventory Turnover = annual_demand / avg_inventory
- Days of Inventory = 365 / turnover_rate

**Fill Rate Analysis:**
- Monthly and by-category order fulfillment rates
- Completion rate = COMPLETE orders / total orders

**Shipping Performance:**
- By shipping mode: avg days, late rate, avg revenue
- Delivery status distribution

**Monthly Trends:**
- Revenue, profit, order count, quantity with MoM (month-over-month) and YoY (year-over-year) growth rates

**Market & Customer Analysis:**
- Revenue, profit, margin by market/region
- Customer segment analysis with revenue % and profit % contribution

**Alert Detection (grouped format):**
- High delay risk: categories with late rate > 55%
- Inventory backlog: categories with turnover < 5
- Class-A product losses: A-class products with negative profit
- Abnormal cancellation: months with cancel rate > 3%
- Output as grouped structure: each group has type, rule, and list of items (not individual messages)

### Stage 3: Demand Forecasting (`forecast.py`)

Time series forecasting using statistical methods.

**Methods implemented:**
1. **Moving Average** (configurable windows: 7, 14, 30 days)
2. **Simple Exponential Smoothing** (SES) with auto-optimized alpha via grid search
3. **Double Exponential Smoothing** (Holt linear trend) capturing level + trend

**Process:**
- Convert order data to daily time series (quantity and revenue)
- Run all models on global demand and top-5 categories
- Select best model by RMSE
- Generate 30-day forecast with 95% confidence intervals
- Also forecast monthly revenue (6-month horizon)

**Output:** forecast values, fitted values, confidence bounds, model name, RMSE/MAE per model

### Stage 4: Report Generation (`report.py`)

Generates a self-contained HTML dashboard with embedded Chart.js visualizations.

**Dashboard features:**
- 7 tab panels: Overview, Trends, Inventory & ABC, Shipping, Market, Forecast, Alerts
- KPI cards with hover effects and gradient accents
- Interactive charts (line, bar, doughnut, combo bar+line)
- Data tables with right-aligned numeric columns
- Grouped alert cards (not individual messages)
- Chinese/English language toggle (i18n system with `data-i18n` attributes)
- Dark tech theme (configurable colors in `config.yaml`)
- Responsive layout for desktop and tablet
- Fully self-contained: single HTML file, no external dependencies except Chart.js CDN

**i18n implementation:**
- All UI text uses `data-i18n` attributes
- JavaScript `I18N` object holds en/zh translations
- `setLang()` function updates all text, rebuilds charts (for dataset labels), and re-renders tables and alerts
- Language toggle button in header

**Chart specifics:**
- Revenue trend: combo bar (absolute value) + line (MoM%, YoY%) with dual Y-axes
- Customer segment: bar (revenue, profit) + line (revenue%, profit%) with dual Y-axes
- Tooltip formatting: use `fmtK()` for currency (K unit, integer) in tooltips; `fmt()` for axis labels
- Forecast: actual + fitted + forecast lines with confidence interval shading

## Configuration (`config.yaml`)

```yaml
data:
  raw_dir: "data/raw"
  main_file: "YourDataFile.csv"
  encoding: "utf-8"  # or latin-1

analysis:
  abc_thresholds:
    A: 0.80
    B: 0.95
  service_level_z: 1.65
  working_days_per_year: 365

forecast:
  ma_windows: [7, 14, 30]
  ema_alpha: 0.3
  horizon: 30
  min_data_points: 30

output:
  reports_dir: "output/reports"
  dashboard_file: "supply_chain_dashboard.html"

display:
  theme: "dark"
  chart_colors:
    primary: "#00d4ff"
    secondary: "#7c3aed"
    success: "#10b981"
    warning: "#f59e0b"
    danger: "#ef4444"
    info: "#6366f1"
```

## Dependencies

Only standard data science packages — no heavy ML frameworks needed:
- pandas >= 1.5.0
- numpy >= 1.23.0
- pyyaml >= 6.0

## Data Update Workflow

The pipeline is idempotent: every run reads fresh data and overwrites the output HTML. To update the dashboard after new data arrives, simply re-run `python src/report.py`. The generated HTML includes a timestamp showing when it was last built.

## Adapting to New Datasets

When applying this pipeline to a different supply chain dataset:

1. **Examine the new data** — read the first few rows and any data dictionary
2. **Update `config.yaml`** — set `main_file`, `encoding`
3. **Update `ingest.py`** — map new column names to standard concepts (order_date, sales, quantity, category, shipping_days, order_status, etc.)
4. **Adjust analysis thresholds** — ABC cutoffs, alert thresholds may need tuning
5. **Run the pipeline** — `python src/report.py`

The analysis logic, forecasting methods, and dashboard generation are dataset-agnostic once the ingest layer produces the expected standardized columns.
