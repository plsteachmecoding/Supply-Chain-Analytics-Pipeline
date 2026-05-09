"""
report.py - 自动生成深色科技风 HTML 数据分析看板（中英文双语）
整合 ingest → analysis → forecast 的完整流水线，输出独立HTML文件
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

# 处理模块导入
sys.path.insert(0, str(Path(__file__).parent))
from ingest import load_config, run_ingest
from analysis import run_analysis
from forecast import run_forecast


def df_to_json(df, max_rows=500):
    """DataFrame 转 JSON（用于嵌入 HTML）"""
    if isinstance(df, pd.DataFrame):
        df = df.head(max_rows)
        return df.to_dict(orient="records")
    return df


def generate_dashboard_html(analysis_results, forecast_results, config):
    """生成完整的 HTML 看板"""

    kpi = analysis_results["kpi"]
    alerts = analysis_results["alerts"]
    monthly = analysis_results["monthly_trends"]
    abc_summary = analysis_results["abc_summary"]
    abc_products = analysis_results["abc_products"]
    inventory = analysis_results["inventory_metrics"]
    shipping_mode = analysis_results["shipping_mode"]
    delivery_status = analysis_results["delivery_status"]
    market = analysis_results["market_analysis"]
    customer_seg = analysis_results["customer_segments"]
    fill_monthly = analysis_results["fill_rate_monthly"]

    # 准备图表数据
    monthly_json = json.dumps(df_to_json(monthly))
    abc_summary_json = json.dumps(df_to_json(abc_summary))
    abc_top_json = json.dumps(df_to_json(abc_products.head(20)))
    inventory_json = json.dumps(df_to_json(inventory))
    shipping_json = json.dumps(df_to_json(shipping_mode))
    delivery_json = json.dumps(df_to_json(delivery_status))
    market_json = json.dumps(df_to_json(market))
    customer_json = json.dumps(df_to_json(customer_seg))
    fill_monthly_json = json.dumps(df_to_json(fill_monthly))
    alerts_json = json.dumps(alerts)
    total_alert_items = sum(len(g["items"]) for g in alerts)

    # 预测数据
    forecast_global = {}
    if "global" in forecast_results:
        g = forecast_results["global"]
        best = g["best_model"]
        model = g["models"][best]
        daily_data = g["daily_data"]
        forecast_global = {
            "dates": daily_data["date"].dt.strftime("%Y-%m-%d").tolist()[-90:],
            "actual": daily_data["quantity"].tolist()[-90:],
            "fitted": model["fitted"].tolist()[-90:] if hasattr(model["fitted"], "tolist") else list(model["fitted"])[-90:],
            "forecast": model["forecast"].tolist() if hasattr(model["forecast"], "tolist") else list(model["forecast"]),
            "lower": model["lower"].tolist() if hasattr(model["lower"], "tolist") else list(model["lower"]),
            "upper": model["upper"].tolist() if hasattr(model["upper"], "tolist") else list(model["upper"]),
            "model_name": best,
            "rmse": round(model["rmse"], 2),
        }
        last_date = daily_data["date"].max()
        forecast_dates = [(last_date + timedelta(days=i+1)).strftime("%Y-%m-%d")
                          for i in range(len(model["forecast"]))]
        forecast_global["forecast_dates"] = forecast_dates

    forecast_json = json.dumps(forecast_global)

    monthly_rev_forecast = {}
    if "monthly_revenue" in forecast_results:
        mr = forecast_results["monthly_revenue"]
        history = mr["history"]
        holt = mr.get("holt_forecast") or mr.get("ses_forecast")
        if holt:
            monthly_rev_forecast = {
                "history_periods": history["period_str"].tolist(),
                "history_values": history["revenue"].tolist(),
                "forecast": holt["forecast"].tolist() if hasattr(holt["forecast"], "tolist") else list(holt["forecast"]),
                "lower": holt["lower"].tolist() if hasattr(holt["lower"], "tolist") else list(holt["lower"]),
                "upper": holt["upper"].tolist() if hasattr(holt["upper"], "tolist") else list(holt["upper"]),
            }
    monthly_rev_json = json.dumps(monthly_rev_forecast)

    colors = config["display"]["chart_colors"]
    gen_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Supply Chain Analytics Dashboard</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root {{
  --bg-primary: #0a0e1a;
  --bg-secondary: #111827;
  --bg-card: #1a1f35;
  --bg-card-hover: #222845;
  --border: #2a3050;
  --text-primary: #e8ecf4;
  --text-secondary: #94a3b8;
  --text-muted: #64748b;
  --accent: {colors["primary"]};
  --accent2: {colors["secondary"]};
  --success: {colors["success"]};
  --warning: {colors["warning"]};
  --danger: {colors["danger"]};
  --info: {colors["info"]};
  --glow: 0 0 20px rgba(0, 212, 255, 0.15);
  --radius: 12px;
}}
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Microsoft YaHei', sans-serif;
  background: var(--bg-primary);
  color: var(--text-primary);
  line-height: 1.6;
  min-height: 100vh;
}}
.header {{
  background: linear-gradient(135deg, var(--bg-secondary) 0%, #0f172a 100%);
  border-bottom: 1px solid var(--border);
  padding: 24px 40px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}}
.header-left {{ display: flex; align-items: center; gap: 16px; }}
.header h1 {{
  font-size: 1.6rem; font-weight: 700;
  background: linear-gradient(135deg, var(--accent), var(--accent2));
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  letter-spacing: -0.5px;
}}
.header-right {{ display: flex; align-items: center; gap: 16px; }}
.header-meta {{ color: var(--text-muted); font-size: 0.85rem; }}
/* ── 语言切换按钮 ── */
.lang-switch {{
  display: flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden;
}}
.lang-btn {{
  padding: 6px 14px; font-size: 0.82rem; font-weight: 600; cursor: pointer;
  background: transparent; color: var(--text-muted); border: none;
  transition: all 0.2s; letter-spacing: 0.3px;
}}
.lang-btn:first-child {{ border-right: 1px solid var(--border); }}
.lang-btn.active {{
  background: rgba(0,212,255,0.12); color: var(--accent);
}}
.lang-btn:hover:not(.active) {{ color: var(--text-primary); background: var(--bg-card); }}
/* ── 导航 ── */
.nav-tabs {{
  display: flex; gap: 4px; padding: 12px 40px;
  background: var(--bg-secondary); border-bottom: 1px solid var(--border); overflow-x: auto;
}}
.nav-tab {{
  padding: 8px 20px; border-radius: 8px; cursor: pointer;
  font-size: 0.88rem; font-weight: 500; color: var(--text-secondary);
  background: transparent; border: 1px solid transparent;
  transition: all 0.2s; white-space: nowrap;
}}
.nav-tab:hover {{ background: var(--bg-card); color: var(--text-primary); }}
.nav-tab.active {{
  background: var(--bg-card); color: var(--accent);
  border-color: var(--accent); box-shadow: var(--glow);
}}
.container {{ max-width: 1440px; margin: 0 auto; padding: 24px 40px 60px; }}
.tab-panel {{ display: none; }}
.tab-panel.active {{ display: block; }}
/* ── KPI ── */
.kpi-grid {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px; margin-bottom: 28px;
}}
.kpi-card {{
  background: var(--bg-card); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 20px;
  transition: all 0.3s; position: relative; overflow: hidden;
}}
.kpi-card::before {{
  content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px;
  background: linear-gradient(90deg, var(--accent), var(--accent2));
  opacity: 0; transition: opacity 0.3s;
}}
.kpi-card:hover {{ background: var(--bg-card-hover); transform: translateY(-2px); box-shadow: var(--glow); }}
.kpi-card:hover::before {{ opacity: 1; }}
.kpi-label {{
  font-size: 0.78rem; color: var(--text-muted);
  text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 8px;
}}
.kpi-value {{
  font-size: 1.7rem; font-weight: 700;
  color: var(--text-primary); font-variant-numeric: tabular-nums;
}}
.kpi-sub {{ font-size: 0.8rem; color: var(--text-secondary); margin-top: 4px; }}
/* ── 图表卡片 ── */
.chart-grid {{ display: grid; gap: 20px; margin-bottom: 24px; }}
.chart-grid.cols-2 {{ grid-template-columns: repeat(2, 1fr); }}
.chart-grid.cols-3 {{ grid-template-columns: repeat(3, 1fr); }}
.chart-grid.full {{ grid-template-columns: 1fr; }}
.chart-card {{
  background: var(--bg-card); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 24px; transition: box-shadow 0.3s;
}}
.chart-card:hover {{ box-shadow: var(--glow); }}
.chart-title {{
  font-size: 1rem; font-weight: 600; margin-bottom: 16px;
  color: var(--text-primary); display: flex; align-items: center; gap: 8px;
}}
.chart-title .badge {{
  font-size: 0.7rem; padding: 2px 8px; border-radius: 4px; font-weight: 500;
}}
.badge-accent {{ background: rgba(0,212,255,0.15); color: var(--accent); }}
.badge-success {{ background: rgba(16,185,129,0.15); color: var(--success); }}
.badge-warning {{ background: rgba(245,158,11,0.15); color: var(--warning); }}
.chart-canvas {{ width: 100%; max-height: 340px; }}
/* ── 预警（分组卡片） ── */
.alert-groups {{ display: flex; flex-direction: column; gap: 20px; }}
.alert-group {{
  background: var(--bg-card); border: 1px solid var(--border);
  border-radius: var(--radius); overflow: hidden;
}}
.alert-group-header {{
  display: flex; align-items: center; gap: 10px;
  padding: 14px 20px; border-bottom: 1px solid var(--border);
}}
.alert-group-header.danger {{ border-left: 4px solid var(--danger); }}
.alert-group-header.warning {{ border-left: 4px solid var(--warning); }}
.alert-group-icon {{ font-size: 1.1rem; }}
.alert-group-title {{ font-weight: 700; font-size: 0.92rem; }}
.alert-group-header.danger .alert-group-title {{ color: var(--danger); }}
.alert-group-header.warning .alert-group-title {{ color: var(--warning); }}
.alert-group-rule {{
  font-size: 0.78rem; color: var(--text-muted); margin-left: auto;
  background: rgba(255,255,255,0.04); padding: 3px 10px; border-radius: 4px;
}}
.alert-group-body {{ padding: 4px 0; }}
.alert-row {{
  display: flex; align-items: center; justify-content: space-between;
  padding: 9px 20px; font-size: 0.85rem; color: var(--text-secondary);
  transition: background 0.15s;
}}
.alert-row:hover {{ background: rgba(255,255,255,0.02); color: var(--text-primary); }}
.alert-row-name {{ flex: 1; }}
.alert-row-value {{
  font-weight: 600; font-variant-numeric: tabular-nums; min-width: 60px; text-align: right;
}}
.alert-row-value.danger {{ color: var(--danger); }}
.alert-row-value.warning {{ color: var(--warning); }}
.alert-row-extra {{
  font-size: 0.75rem; color: var(--text-muted); min-width: 50px; text-align: right; margin-left: 8px;
}}
/* ── 表格 ── */
.data-table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
.data-table th {{
  background: rgba(0,212,255,0.06); color: var(--accent); font-weight: 600;
  text-align: left; padding: 10px 14px; border-bottom: 1px solid var(--border);
  font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.4px;
}}
.data-table td {{
  padding: 10px 14px; border-bottom: 1px solid rgba(42,48,80,0.5); color: var(--text-secondary);
}}
.data-table td.num, .data-table th.num {{
  text-align: right; font-variant-numeric: tabular-nums;
}}
.data-table tr:hover td {{ background: rgba(0,212,255,0.03); color: var(--text-primary); }}
.abc-tag {{ display: inline-block; padding: 2px 10px; border-radius: 4px; font-weight: 600; font-size: 0.78rem; }}
.abc-A {{ background: rgba(16,185,129,0.2); color: var(--success); }}
.abc-B {{ background: rgba(245,158,11,0.2); color: var(--warning); }}
.abc-C {{ background: rgba(239,68,68,0.2); color: var(--danger); }}
@media (max-width: 1024px) {{
  .chart-grid.cols-2, .chart-grid.cols-3 {{ grid-template-columns: 1fr; }}
  .kpi-grid {{ grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); }}
  .container {{ padding: 16px 20px 40px; }}
  .header {{ padding: 16px 20px; }}
  .nav-tabs {{ padding: 10px 20px; }}
}}
::-webkit-scrollbar {{ width: 6px; height: 6px; }}
::-webkit-scrollbar-track {{ background: var(--bg-secondary); }}
::-webkit-scrollbar-thumb {{ background: var(--border); border-radius: 3px; }}
::-webkit-scrollbar-thumb:hover {{ background: var(--text-muted); }}
</style>
</head>
<body>

<!-- ── 头部 ── -->
<div class="header">
  <div class="header-left">
    <h1>&#x1f4e6; <span data-i18n="title">Supply Chain Analytics Dashboard</span></h1>
  </div>
  <div class="header-right">
    <div class="header-meta">
      <span data-i18n="generated">Generated</span>: {gen_time} &nbsp;|&nbsp;
      <span data-i18n="orders_label">Orders</span>: {kpi['total_orders']:,} &nbsp;|&nbsp;
      <span data-i18n="products_label">Products</span>: {kpi['total_products']:,}
    </div>
    <div class="lang-switch">
      <button class="lang-btn" id="btn-en" onclick="setLang('en')">EN</button>
      <button class="lang-btn active" id="btn-zh" onclick="setLang('zh')">CN</button>
    </div>
  </div>
</div>

<!-- ── 导航 ── -->
<div class="nav-tabs" id="main-nav">
  <div class="nav-tab active" data-tab="overview" data-i18n="nav_overview">Overview</div>
  <div class="nav-tab" data-tab="trends" data-i18n="nav_trends">Trends</div>
  <div class="nav-tab" data-tab="inventory" data-i18n="nav_inventory">Inventory & ABC</div>
  <div class="nav-tab" data-tab="shipping" data-i18n="nav_shipping">Shipping</div>
  <div class="nav-tab" data-tab="market" data-i18n="nav_market">Market</div>
  <div class="nav-tab" data-tab="forecast" data-i18n="nav_forecast">Forecast</div>
  <div class="nav-tab" data-tab="alerts" data-i18n="nav_alerts">Alerts ({total_alert_items})</div>
</div>

<div class="container">

<!-- ═══ Overview ═══ -->
<div id="tab-overview" class="tab-panel active">
  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label" data-i18n="kpi_revenue">Total Revenue</div>
      <div class="kpi-value">${kpi['total_revenue']:,.0f}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label" data-i18n="kpi_profit">Total Profit</div>
      <div class="kpi-value">${kpi['total_profit']:,.0f}</div>
      <div class="kpi-sub"><span data-i18n="kpi_margin">Margin</span>: {kpi['overall_profit_margin']}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label" data-i18n="kpi_orders">Total Orders</div>
      <div class="kpi-value">{kpi['total_orders']:,}</div>
      <div class="kpi-sub">{kpi['total_customers']:,} <span data-i18n="kpi_customers">customers</span></div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label" data-i18n="kpi_aov">Avg Order Value</div>
      <div class="kpi-value">${kpi['avg_order_value']:,.0f}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label" data-i18n="kpi_completion">Completion Rate</div>
      <div class="kpi-value">{kpi['order_completion_rate']}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label" data-i18n="kpi_late">Late Delivery</div>
      <div class="kpi-value" style="color:var(--warning)">{kpi['late_delivery_rate']}%</div>
      <div class="kpi-sub"><span data-i18n="kpi_avg">Avg</span> {kpi['avg_shipping_days']} <span data-i18n="kpi_days">days</span></div>
    </div>
  </div>
  <div class="chart-grid cols-2">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_rev_trend">Revenue & Profit Trend</span> <span class="badge badge-accent" data-i18n="badge_monthly">Monthly</span></div>
      <canvas id="chart-revenue-trend" class="chart-canvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_order_vol">Order Volume</span> <span class="badge badge-success" data-i18n="badge_monthly">Monthly</span></div>
      <canvas id="chart-order-trend" class="chart-canvas"></canvas>
    </div>
  </div>
  <div class="chart-grid cols-2">
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_delivery_dist">Delivery Status Distribution</div>
      <canvas id="chart-delivery-pie" class="chart-canvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_rev_market">Revenue by Market</div>
      <canvas id="chart-market-bar" class="chart-canvas"></canvas>
    </div>
  </div>
</div>

<!-- ═══ Trends ═══ -->
<div id="tab-trends" class="tab-panel">
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_rev_growth">Monthly Revenue & Growth</span> <span class="badge badge-accent">MoM / YoY</span></div>
      <canvas id="chart-growth" class="chart-canvas"></canvas>
    </div>
  </div>
  <div class="chart-grid cols-2">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_fill_rate">Order Fill Rate</span> <span class="badge badge-success" data-i18n="badge_monthly">Monthly</span></div>
      <canvas id="chart-fill-rate" class="chart-canvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_cust_seg">Customer Segment Analysis</div>
      <canvas id="chart-customer-seg" class="chart-canvas"></canvas>
    </div>
  </div>
</div>

<!-- ═══ Inventory & ABC ═══ -->
<div id="tab-inventory" class="tab-panel">
  <div class="chart-grid cols-2">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_abc">ABC Classification</span> <span class="badge badge-accent" data-i18n="badge_by_rev">By Revenue</span></div>
      <canvas id="chart-abc-pie" class="chart-canvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_abc_summary">ABC Summary</div>
      <table class="data-table" id="table-abc-summary"></table>
    </div>
  </div>
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_turnover">Inventory Turnover by Category</span> <span class="badge badge-warning" data-i18n="badge_top_cat">Top Categories</span></div>
      <canvas id="chart-turnover" class="chart-canvas"></canvas>
    </div>
  </div>
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_top20">Top 20 Products (ABC)</div>
      <div style="overflow-x:auto;">
        <table class="data-table" id="table-abc-products"></table>
      </div>
    </div>
  </div>
</div>

<!-- ═══ Shipping ═══ -->
<div id="tab-shipping" class="tab-panel">
  <div class="chart-grid cols-2">
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_ship_perf">Shipping Mode Performance</div>
      <canvas id="chart-shipping-mode" class="chart-canvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_late_mode">Late Delivery Rate by Mode</div>
      <canvas id="chart-late-by-mode" class="chart-canvas"></canvas>
    </div>
  </div>
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_ship_detail">Shipping Mode Details</div>
      <table class="data-table" id="table-shipping"></table>
    </div>
  </div>
</div>

<!-- ═══ Market ═══ -->
<div id="tab-market" class="tab-panel">
  <div class="chart-grid cols-2">
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_mkt_rev">Revenue by Market</div>
      <canvas id="chart-market-revenue" class="chart-canvas"></canvas>
    </div>
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_mkt_margin">Profit Margin by Market</div>
      <canvas id="chart-market-margin" class="chart-canvas"></canvas>
    </div>
  </div>
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title" data-i18n="chart_mkt_summary">Market Performance Summary</div>
      <table class="data-table" id="table-market"></table>
    </div>
  </div>
</div>

<!-- ═══ Forecast ═══ -->
<div id="tab-forecast" class="tab-panel">
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_fc_global">Daily Demand Forecast (Global)</span> <span class="badge badge-accent" id="forecast-model-badge"></span></div>
      <canvas id="chart-forecast-global" class="chart-canvas" style="max-height:400px"></canvas>
    </div>
  </div>
  <div class="chart-grid full">
    <div class="chart-card">
      <div class="chart-title"><span data-i18n="chart_fc_revenue">Monthly Revenue Forecast</span> <span class="badge badge-success">Holt Trend</span></div>
      <canvas id="chart-forecast-revenue" class="chart-canvas" style="max-height:380px"></canvas>
    </div>
  </div>
</div>

<!-- ═══ Alerts ═══ -->
<div id="tab-alerts" class="tab-panel">
  <div class="chart-card">
    <div class="chart-title"><span data-i18n="chart_alerts">Supply Chain Alerts & Warnings</span> <span class="badge badge-warning">{total_alert_items} <span data-i18n="items">items</span></span></div>
    <div class="alert-groups" id="alert-groups"></div>
  </div>
</div>

</div>

<script>
// ═══════════════════════════════════════════
//  i18n 国际化系统
// ═══════════════════════════════════════════
const I18N = {{
  en: {{
    title: "Supply Chain Analytics Dashboard",
    generated: "Generated", orders_label: "Orders", products_label: "Products",
    nav_overview: "Overview", nav_trends: "Trends", nav_inventory: "Inventory & ABC",
    nav_shipping: "Shipping", nav_market: "Market", nav_forecast: "Forecast",
    nav_alerts: "Alerts ({total_alert_items})",
    kpi_revenue: "TOTAL REVENUE", kpi_profit: "TOTAL PROFIT", kpi_orders: "TOTAL ORDERS",
    kpi_aov: "AVG ORDER VALUE", kpi_completion: "COMPLETION RATE", kpi_late: "LATE DELIVERY",
    kpi_margin: "Margin", kpi_customers: "customers", kpi_avg: "Avg", kpi_days: "days",
    badge_monthly: "Monthly", badge_by_rev: "By Revenue", badge_top_cat: "Top Categories",
    items: "items",
    chart_rev_trend: "Revenue & Profit Trend", chart_order_vol: "Order Volume",
    chart_delivery_dist: "Delivery Status Distribution", chart_rev_market: "Revenue by Market",
    chart_growth: "Monthly Revenue Growth Rate", chart_fill_rate: "Order Fill Rate",
    chart_cust_seg: "Customer Segment Analysis",
    chart_abc: "ABC Classification", chart_abc_summary: "ABC Summary",
    chart_turnover: "Inventory Turnover by Category", chart_top20: "Top 20 Products (ABC)",
    chart_ship_perf: "Shipping Mode Performance", chart_late_mode: "Late Delivery Rate by Mode",
    chart_ship_detail: "Shipping Mode Details",
    chart_mkt_rev: "Revenue by Market", chart_mkt_margin: "Profit Margin by Market",
    chart_mkt_summary: "Market Performance Summary",
    chart_fc_global: "Daily Demand Forecast (Global)", chart_fc_revenue: "Monthly Revenue Forecast",
    chart_alerts: "Supply Chain Alerts & Warnings",
    // Chart dataset labels
    ds_revenue: "Revenue", ds_profit: "Profit", ds_orders: "Orders",
    ds_growth: "Revenue Growth %", ds_fill: "Fill Rate %", ds_cancel: "Cancel Rate %",
    ds_turnover: "Turnover Rate", ds_late_rate: "Late Rate %",
    ds_margin: "Profit Margin %", ds_actual: "Actual", ds_fitted: "Fitted",
    ds_forecast: "Forecast", ds_historical: "Historical", ds_daily_qty: "Daily Quantity",
    ds_mom: "MoM %", ds_yoy: "YoY %",
    ds_rev_pct: "Revenue %", ds_profit_pct: "Profit %",
    chart_rev_growth: "Monthly Revenue & Growth",
    inv_days: "Inv. Days",
    // Table headers
    th_class: "Class", th_products: "Products", th_product_pct: "Product %",
    th_revenue: "Revenue", th_revenue_pct: "Revenue %", th_profit: "Profit",
    th_product: "Product", th_qty: "Qty", th_orders: "Orders",
    th_mode: "Mode", th_avg_days: "Avg Days", th_scheduled: "Scheduled",
    th_late_rate: "Late Rate", th_avg_revenue: "Avg Revenue",
    th_market: "Market", th_margin: "Margin", th_late_pct: "Late %",
  }},
  zh: {{
    title: "供应链数据分析看板",
    generated: "生成时间", orders_label: "订单数", products_label: "产品数",
    nav_overview: "总览", nav_trends: "趋势", nav_inventory: "库存 & ABC",
    nav_shipping: "物流", nav_market: "市场", nav_forecast: "预测",
    nav_alerts: "预警 ({total_alert_items})",
    kpi_revenue: "总营收", kpi_profit: "总利润", kpi_orders: "总订单数",
    kpi_aov: "平均订单额", kpi_completion: "完成率", kpi_late: "迟发率",
    kpi_margin: "利润率", kpi_customers: "客户", kpi_avg: "平均", kpi_days: "天",
    badge_monthly: "月度", badge_by_rev: "按营收", badge_top_cat: "主要品类",
    items: "条",
    chart_rev_trend: "营收与利润趋势", chart_order_vol: "订单量",
    chart_delivery_dist: "发货状态分布", chart_rev_market: "各市场营收",
    chart_growth: "月度营收增长率", chart_fill_rate: "订单满足率",
    chart_cust_seg: "客户分群分析",
    chart_abc: "ABC 分类", chart_abc_summary: "ABC 汇总",
    chart_turnover: "各品类库存周转率", chart_top20: "Top 20 产品 (ABC)",
    chart_ship_perf: "物流模式绩效", chart_late_mode: "各模式迟发率",
    chart_ship_detail: "物流模式明细",
    chart_mkt_rev: "各市场营收", chart_mkt_margin: "各市场利润率",
    chart_mkt_summary: "市场绩效汇总",
    chart_fc_global: "日度需求预测（全局）", chart_fc_revenue: "月度营收预测",
    chart_alerts: "供应链预警信息",
    ds_revenue: "营收", ds_profit: "利润", ds_orders: "订单数",
    ds_growth: "营收增长率 %", ds_fill: "满足率 %", ds_cancel: "取消率 %",
    ds_turnover: "周转率", ds_late_rate: "迟发率 %",
    ds_margin: "利润率 %", ds_actual: "实际值", ds_fitted: "拟合值",
    ds_forecast: "预测值", ds_historical: "历史值", ds_daily_qty: "日需求量",
    ds_mom: "环比 %", ds_yoy: "同比 %",
    ds_rev_pct: "营收占比 %", ds_profit_pct: "利润占比 %",
    chart_rev_growth: "月度营收与增长率",
    inv_days: "库存天数",
    th_class: "分类", th_products: "产品数", th_product_pct: "产品占比",
    th_revenue: "营收", th_revenue_pct: "营收占比", th_profit: "利润",
    th_product: "产品", th_qty: "数量", th_orders: "订单数",
    th_mode: "模式", th_avg_days: "平均天数", th_scheduled: "计划天数",
    th_late_rate: "迟发率", th_avg_revenue: "平均营收",
    th_market: "市场", th_margin: "利润率", th_late_pct: "迟发 %",
  }}
}};

let currentLang = 'zh';

function t(key) {{ return (I18N[currentLang] && I18N[currentLang][key]) || (I18N['en'][key]) || key; }}

function applyI18n() {{
  document.querySelectorAll('[data-i18n]').forEach(el => {{
    const key = el.getAttribute('data-i18n');
    el.textContent = t(key);
  }});
}}

function setLang(lang) {{
  currentLang = lang;
  document.getElementById('btn-en').classList.toggle('active', lang === 'en');
  document.getElementById('btn-zh').classList.toggle('active', lang === 'zh');
  applyI18n();
  rebuildAllCharts();
  rebuildAllTables();
  renderAlerts();
}}

// ═══════════════════════════════════════════
//  Data
// ═══════════════════════════════════════════
const monthlyData = {monthly_json};
const abcSummary = {abc_summary_json};
const abcTop = {abc_top_json};
const inventoryData = {inventory_json};
const shippingData = {shipping_json};
const deliveryData = {delivery_json};
const marketData = {market_json};
const customerData = {customer_json};
const fillMonthly = {fill_monthly_json};
const alertsData = {alerts_json};
const forecastGlobal = {forecast_json};
const monthlyRevForecast = {monthly_rev_json};

// ═══════════════════════════════════════════
//  Chart.js defaults & helpers
// ═══════════════════════════════════════════
Chart.defaults.color = '#94a3b8';
Chart.defaults.borderColor = 'rgba(42,48,80,0.6)';
Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Microsoft YaHei', sans-serif";
Chart.defaults.font.size = 12;
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.legend.labels.pointStyle = 'circle';
Chart.defaults.plugins.legend.labels.padding = 16;

function fmt(n) {{ return n >= 1e6 ? (n/1e6).toFixed(1)+'M' : n >= 1e3 ? (n/1e3).toFixed(1)+'K' : n.toFixed(0); }}
function fmtK(n) {{ return n >= 1e6 ? (n/1e6).toFixed(1)+'M' : n >= 1e3 ? Math.round(n/1e3)+'K' : n.toFixed(0); }}

// Tab switching
document.getElementById('main-nav').addEventListener('click', function(e) {{
  const tab = e.target.closest('.nav-tab');
  if (!tab) return;
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
  document.getElementById('tab-' + tab.dataset.tab).classList.add('active');
  tab.classList.add('active');
}});

// ═══════════════════════════════════════════
//  Chart registry — destroy & rebuild on lang switch
// ═══════════════════════════════════════════
const chartInstances = {{}};
function makeChart(id, cfg) {{
  if (chartInstances[id]) chartInstances[id].destroy();
  chartInstances[id] = new Chart(document.getElementById(id), cfg);
}}

function rebuildAllCharts() {{
  // 1. Revenue & Profit
  makeChart('chart-revenue-trend', {{
    type:'line',
    data:{{
      labels: monthlyData.map(d=>d.order_year_month),
      datasets:[
        {{ label:t('ds_revenue'), data:monthlyData.map(d=>d.revenue), borderColor:'{colors["primary"]}', backgroundColor:'rgba(0,212,255,0.1)', fill:true, tension:0.3, pointRadius:3, borderWidth:2 }},
        {{ label:t('ds_profit'), data:monthlyData.map(d=>d.profit), borderColor:'{colors["success"]}', backgroundColor:'rgba(16,185,129,0.1)', fill:true, tension:0.3, pointRadius:3, borderWidth:2 }}
      ]
    }},
    options:{{ responsive:true, interaction:{{mode:'index',intersect:false}},
      plugins:{{tooltip:{{mode:'index',intersect:false,callbacks:{{label:ctx=>ctx.dataset.label+': $'+fmtK(ctx.parsed.y)}}}}}},
      scales:{{y:{{ticks:{{callback:v=>'$'+fmt(v)}}}}}}
    }}
  }});
  // 2. Order Volume
  makeChart('chart-order-trend', {{
    type:'bar',
    data:{{ labels:monthlyData.map(d=>d.order_year_month), datasets:[{{ label:t('ds_orders'), data:monthlyData.map(d=>d.order_count), backgroundColor:'rgba(124,58,237,0.6)', borderColor:'{colors["secondary"]}', borderWidth:1, borderRadius:4 }}] }},
    options:{{ responsive:true, scales:{{y:{{beginAtZero:true}}}} }}
  }});
  // 3. Delivery Pie
  makeChart('chart-delivery-pie', {{
    type:'doughnut',
    data:{{ labels:deliveryData.map(d=>d.status), datasets:[{{ data:deliveryData.map(d=>d.count), backgroundColor:['{colors["danger"]}','{colors["primary"]}','{colors["warning"]}','{colors["success"]}'], borderWidth:0 }}] }},
    options:{{ responsive:true, cutout:'55%', plugins:{{ legend:{{position:'right'}}, tooltip:{{callbacks:{{label:ctx=>ctx.label+': '+ctx.parsed.toLocaleString()+' ('+deliveryData[ctx.dataIndex].pct+'%)'}}}}}} }}
  }});
  // 4. Market Bar (overview)
  makeChart('chart-market-bar', {{
    type:'bar',
    data:{{ labels:marketData.map(d=>d.Market), datasets:[{{ label:t('ds_revenue'), data:marketData.map(d=>d.revenue), backgroundColor:'rgba(0,212,255,0.6)', borderRadius:6 }}] }},
    options:{{ responsive:true, indexAxis:'y',
      plugins:{{tooltip:{{callbacks:{{label:ctx=>ctx.dataset.label+': $'+fmtK(ctx.parsed.x)}}}}}},
      scales:{{x:{{ticks:{{callback:v=>'$'+fmt(v)}}}}}}
    }}
  }});
  // 5. Monthly Revenue + MoM/YoY (combo bar+line)
  makeChart('chart-growth', {{
    type:'bar',
    data:{{ labels:monthlyData.map(d=>d.order_year_month), datasets:[
      {{ label:t('ds_revenue'), data:monthlyData.map(d=>d.revenue), backgroundColor:'rgba(0,212,255,0.5)', borderRadius:4, yAxisID:'y', order:2 }},
      {{ label:t('ds_mom'), data:monthlyData.map(d=>d.revenue_mom!=null?+d.revenue_mom.toFixed(1):null), type:'line', borderColor:'{colors["success"]}', backgroundColor:'rgba(16,185,129,0.1)', tension:0.3, borderWidth:2, pointRadius:3, yAxisID:'y1', order:1 }},
      {{ label:t('ds_yoy'), data:monthlyData.map(d=>d.revenue_yoy!=null?+d.revenue_yoy.toFixed(1):null), type:'line', borderColor:'{colors["warning"]}', borderDash:[5,3], tension:0.3, borderWidth:2, pointRadius:3, yAxisID:'y1', order:0 }}
    ] }},
    options:{{
      responsive:true,
      interaction:{{ mode:'index', intersect:false }},
      plugins:{{ tooltip:{{ mode:'index', intersect:false,
        callbacks:{{ label: function(ctx) {{
          if(ctx.dataset.yAxisID==='y') return ctx.dataset.label+': $'+fmt(ctx.parsed.y);
          if(ctx.parsed.y==null) return '';
          return ctx.dataset.label+': '+(ctx.parsed.y>0?'+':'')+ctx.parsed.y.toFixed(1)+'%';
        }} }}
      }} }},
      scales:{{
        y:{{ type:'linear', position:'left', ticks:{{callback:v=>'$'+fmt(v)}}, title:{{display:true,text:t('ds_revenue')}} }},
        y1:{{ type:'linear', position:'right', grid:{{drawOnChartArea:false}}, ticks:{{callback:v=>v+'%'}}, title:{{display:true,text:'%'}} }}
      }}
    }}
  }});
  // 6. Fill Rate
  makeChart('chart-fill-rate', {{
    type:'line',
    data:{{ labels:fillMonthly.map(d=>d.order_year_month), datasets:[
      {{ label:t('ds_fill'), data:fillMonthly.map(d=>d.fill_rate), borderColor:'{colors["success"]}', backgroundColor:'rgba(16,185,129,0.1)', fill:true, tension:0.3, borderWidth:2 }},
      {{ label:t('ds_cancel'), data:fillMonthly.map(d=>d.cancel_rate), borderColor:'{colors["danger"]}', tension:0.3, borderWidth:2 }}
    ] }},
    options:{{ responsive:true, scales:{{y:{{min:0}}}} }}
  }});
  // 7. Customer Segment (bar + 2 pct lines)
  makeChart('chart-customer-seg', {{
    type:'bar',
    data:{{ labels:customerData.map(d=>d['Customer Segment']), datasets:[
      {{ label:t('ds_revenue'), data:customerData.map(d=>d.revenue), backgroundColor:'rgba(0,212,255,0.6)', borderRadius:4, yAxisID:'y', order:2 }},
      {{ label:t('ds_profit'), data:customerData.map(d=>d.profit), backgroundColor:'rgba(16,185,129,0.6)', borderRadius:4, yAxisID:'y', order:3 }},
      {{ label:t('ds_rev_pct'), data:customerData.map(d=>d.revenue_pct), type:'line', borderColor:'{colors["warning"]}', borderWidth:2.5, pointRadius:5, pointBackgroundColor:'{colors["warning"]}', tension:0.2, yAxisID:'y1', order:0 }},
      {{ label:t('ds_profit_pct'), data:customerData.map(d=>d.profit_pct), type:'line', borderColor:'#e879f9', borderWidth:2.5, pointRadius:5, pointBackgroundColor:'#e879f9', tension:0.2, yAxisID:'y1', order:1 }}
    ] }},
    options:{{
      responsive:true,
      interaction:{{ mode:'index', intersect:false }},
      plugins:{{ tooltip:{{ mode:'index', intersect:false,
        callbacks:{{ label: function(ctx) {{
          if(ctx.dataset.yAxisID==='y') return ctx.dataset.label+': $'+fmt(ctx.parsed.y);
          return ctx.dataset.label+': '+ctx.parsed.y.toFixed(1)+'%';
        }} }}
      }} }},
      scales:{{
        y:{{ type:'linear', position:'left', ticks:{{callback:v=>'$'+fmt(v)}} }},
        y1:{{ type:'linear', position:'right', grid:{{drawOnChartArea:false}}, ticks:{{callback:v=>v+'%'}} }}
      }}
    }}
  }});
  // 8. ABC Pie
  makeChart('chart-abc-pie', {{
    type:'doughnut',
    data:{{ labels:abcSummary.map(d=>'Class '+d.abc_class+' ('+d.product_count+' '+t('th_products')+')'), datasets:[{{ data:abcSummary.map(d=>d.total_sales), backgroundColor:['{colors["success"]}','{colors["warning"]}','{colors["danger"]}'], borderWidth:0 }}] }},
    options:{{ responsive:true, cutout:'50%', plugins:{{ legend:{{position:'right'}}, tooltip:{{callbacks:{{label:ctx=>'$'+fmt(ctx.parsed)+' ('+abcSummary[ctx.dataIndex].sales_pct+'%)'}}}}}} }}
  }});
  // 9. Turnover
  (function() {{
    const sorted=[...inventoryData].sort((a,b)=>b.inventory_turnover-a.inventory_turnover).slice(0,15);
    makeChart('chart-turnover', {{
      type:'bar',
      data:{{ labels:sorted.map(d=>d.category.length>20?d.category.slice(0,20)+'...':d.category), datasets:[{{ label:t('ds_turnover'), data:sorted.map(d=>d.inventory_turnover), backgroundColor:sorted.map(d=>d.inventory_turnover<5?'rgba(239,68,68,0.6)':d.inventory_turnover<15?'rgba(245,158,11,0.6)':'rgba(16,185,129,0.6)'), borderRadius:4 }}] }},
      options:{{ responsive:true, indexAxis:'y', scales:{{x:{{beginAtZero:true}}}} }}
    }});
  }})();
  // 10. Shipping
  makeChart('chart-shipping-mode', {{
    type:'bar',
    data:{{ labels:shippingData.map(d=>d['Shipping Mode']), datasets:[{{ label:t('ds_orders'), data:shippingData.map(d=>d.order_count), backgroundColor:'rgba(0,212,255,0.6)', borderRadius:6 }}] }},
    options:{{ responsive:true }}
  }});
  makeChart('chart-late-by-mode', {{
    type:'bar',
    data:{{ labels:shippingData.map(d=>d['Shipping Mode']), datasets:[{{ label:t('ds_late_rate'), data:shippingData.map(d=>d.late_rate), backgroundColor:shippingData.map(d=>d.late_rate>55?'rgba(239,68,68,0.6)':'rgba(245,158,11,0.6)'), borderRadius:6 }}] }},
    options:{{ responsive:true, scales:{{y:{{ticks:{{callback:v=>v+'%'}}}}}} }}
  }});
  // 11. Market
  makeChart('chart-market-revenue', {{
    type:'bar',
    data:{{ labels:marketData.map(d=>d.Market), datasets:[
      {{ label:t('ds_revenue'), data:marketData.map(d=>d.revenue), backgroundColor:'rgba(0,212,255,0.6)', borderRadius:4 }},
      {{ label:t('ds_profit'), data:marketData.map(d=>d.profit), backgroundColor:'rgba(16,185,129,0.6)', borderRadius:4 }}
    ] }},
    options:{{ responsive:true,
      plugins:{{tooltip:{{callbacks:{{label:ctx=>ctx.dataset.label+': $'+fmtK(ctx.parsed.y)}}}}}},
      scales:{{y:{{ticks:{{callback:v=>'$'+fmt(v)}}}}}}
    }}
  }});
  makeChart('chart-market-margin', {{
    type:'bar',
    data:{{ labels:marketData.map(d=>d.Market), datasets:[
      {{ label:t('ds_margin'), data:marketData.map(d=>d.profit_margin), backgroundColor:'rgba(124,58,237,0.6)', borderRadius:4 }},
      {{ label:t('ds_late_rate'), data:marketData.map(d=>d.late_rate), backgroundColor:'rgba(239,68,68,0.6)', borderRadius:4 }}
    ] }},
    options:{{ responsive:true, scales:{{y:{{ticks:{{callback:v=>v+'%'}}}}}} }}
  }});
  // 12. Forecast
  if (forecastGlobal && forecastGlobal.dates) {{
    document.getElementById('forecast-model-badge').textContent = forecastGlobal.model_name+' | RMSE: '+forecastGlobal.rmse;
    const allDates=forecastGlobal.dates.concat(forecastGlobal.forecast_dates);
    const actualPad=forecastGlobal.actual.concat(Array(forecastGlobal.forecast.length).fill(null));
    const fittedPad=forecastGlobal.fitted.concat(Array(forecastGlobal.forecast.length).fill(null));
    const forecastPad=Array(forecastGlobal.dates.length).fill(null).concat(forecastGlobal.forecast);
    const lowerPad=Array(forecastGlobal.dates.length).fill(null).concat(forecastGlobal.lower);
    const upperPad=Array(forecastGlobal.dates.length).fill(null).concat(forecastGlobal.upper);
    makeChart('chart-forecast-global', {{
      type:'line',
      data:{{ labels:allDates, datasets:[
        {{ label:t('ds_actual'), data:actualPad, borderColor:'{colors["primary"]}', fill:false, tension:0.2, pointRadius:0, borderWidth:1.5 }},
        {{ label:t('ds_fitted'), data:fittedPad, borderColor:'{colors["secondary"]}', borderDash:[4,4], fill:false, tension:0.2, pointRadius:0, borderWidth:1.5 }},
        {{ label:t('ds_forecast'), data:forecastPad, borderColor:'{colors["success"]}', borderWidth:2.5, fill:false, tension:0.1, pointRadius:2 }},
        {{ label:'CI Upper', data:upperPad, borderColor:'transparent', backgroundColor:'rgba(16,185,129,0.12)', fill:'+1', pointRadius:0 }},
        {{ label:'CI Lower', data:lowerPad, borderColor:'transparent', backgroundColor:'rgba(16,185,129,0.12)', fill:false, pointRadius:0 }}
      ] }},
      options:{{ responsive:true, interaction:{{mode:'index',intersect:false}}, scales:{{ x:{{ticks:{{maxTicksLimit:15}}}}, y:{{beginAtZero:true,title:{{display:true,text:t('ds_daily_qty')}}}} }}, plugins:{{legend:{{labels:{{filter:item=>!['CI Upper','CI Lower'].includes(item.text)}}}}}} }}
    }});
  }}
  // 13. Revenue Forecast
  if (monthlyRevForecast && monthlyRevForecast.history_periods) {{
    const mr=monthlyRevForecast;
    const fLabels=mr.history_periods.slice(-6).map((_,i)=>'F+'+(i+1));
    const allLabels=mr.history_periods.concat(fLabels.slice(0,mr.forecast.length));
    const histPad=mr.history_values.concat(Array(mr.forecast.length).fill(null));
    const fcPad=Array(mr.history_values.length).fill(null).concat(mr.forecast);
    const loPad=Array(mr.history_values.length).fill(null).concat(mr.lower);
    const upPad=Array(mr.history_values.length).fill(null).concat(mr.upper);
    makeChart('chart-forecast-revenue', {{
      type:'line',
      data:{{ labels:allLabels, datasets:[
        {{ label:t('ds_historical'), data:histPad, borderColor:'{colors["primary"]}', tension:0.3, pointRadius:2, borderWidth:2 }},
        {{ label:t('ds_forecast'), data:fcPad, borderColor:'{colors["success"]}', borderWidth:2.5, tension:0.2, pointRadius:3 }},
        {{ label:'Upper', data:upPad, borderColor:'transparent', backgroundColor:'rgba(16,185,129,0.1)', fill:'+1', pointRadius:0 }},
        {{ label:'Lower', data:loPad, borderColor:'transparent', backgroundColor:'rgba(16,185,129,0.1)', fill:false, pointRadius:0 }}
      ] }},
      options:{{ responsive:true, scales:{{ x:{{ticks:{{maxTicksLimit:15}}}}, y:{{ticks:{{callback:v=>'$'+fmt(v)}}}} }}, plugins:{{legend:{{labels:{{filter:item=>!['Upper','Lower'].includes(item.text)}}}}}} }}
    }});
  }}
}}

// ═══════════════════════════════════════════
//  Tables (i18n-aware)
// ═══════════════════════════════════════════
function buildTable(id, data, columns) {{
  const tbl = document.getElementById(id);
  const numFmts = new Set(['$','%','n0','n1']);
  let h='<thead><tr>';
  columns.forEach(c => {{
    const cls = numFmts.has(c.fmt) ? ' class="num"' : '';
    h+='<th'+cls+'>'+t(c.labelKey)+'</th>';
  }});
  h+='</tr></thead><tbody>';
  data.forEach(row => {{
    h+='<tr>';
    columns.forEach(c => {{
      let v=row[c.key];
      const isNum = numFmts.has(c.fmt);
      if(c.fmt==='$') v='$'+Number(v).toLocaleString(undefined,{{maximumFractionDigits:0}});
      else if(c.fmt==='%') v=Number(v).toFixed(1)+'%';
      else if(c.fmt==='n1') v=Number(v).toFixed(1);
      else if(c.fmt==='n0') v=Number(v).toLocaleString(undefined,{{maximumFractionDigits:0}});
      else if(c.fmt==='abc') v='<span class="abc-tag abc-'+v+'">'+v+'</span>';
      const cls = isNum ? ' class="num"' : '';
      h+='<td'+cls+'>'+(v||'-')+'</td>';
    }});
    h+='</tr>';
  }});
  h+='</tbody>';
  tbl.innerHTML=h;
}}

function rebuildAllTables() {{
  buildTable('table-abc-summary', abcSummary, [
    {{key:'abc_class',labelKey:'th_class',fmt:'abc'}},
    {{key:'product_count',labelKey:'th_products',fmt:'n0'}},
    {{key:'product_pct',labelKey:'th_product_pct',fmt:'%'}},
    {{key:'total_sales',labelKey:'th_revenue',fmt:'$'}},
    {{key:'sales_pct',labelKey:'th_revenue_pct',fmt:'%'}},
    {{key:'total_profit',labelKey:'th_profit',fmt:'$'}},
  ]);
  buildTable('table-abc-products', abcTop, [
    {{key:'abc_class',labelKey:'th_class',fmt:'abc'}},
    {{key:'Product Name',labelKey:'th_product'}},
    {{key:'total_sales',labelKey:'th_revenue',fmt:'$'}},
    {{key:'total_quantity',labelKey:'th_qty',fmt:'n0'}},
    {{key:'total_profit',labelKey:'th_profit',fmt:'$'}},
    {{key:'order_count',labelKey:'th_orders',fmt:'n0'}},
  ]);
  buildTable('table-shipping', shippingData, [
    {{key:'Shipping Mode',labelKey:'th_mode'}},
    {{key:'order_count',labelKey:'th_orders',fmt:'n0'}},
    {{key:'avg_shipping_days',labelKey:'th_avg_days',fmt:'n1'}},
    {{key:'avg_scheduled_days',labelKey:'th_scheduled',fmt:'n1'}},
    {{key:'late_rate',labelKey:'th_late_rate',fmt:'%'}},
    {{key:'avg_revenue',labelKey:'th_avg_revenue',fmt:'$'}},
  ]);
  buildTable('table-market', marketData, [
    {{key:'Market',labelKey:'th_market'}},
    {{key:'revenue',labelKey:'th_revenue',fmt:'$'}},
    {{key:'profit',labelKey:'th_profit',fmt:'$'}},
    {{key:'profit_margin',labelKey:'th_margin',fmt:'%'}},
    {{key:'order_count',labelKey:'th_orders',fmt:'n0'}},
    {{key:'late_rate',labelKey:'th_late_pct',fmt:'%'}},
  ]);
}}

// ═══════════════════════════════════════════
//  Alerts (grouped cards)
// ═══════════════════════════════════════════
const alertIcons = {{ danger:'&#9888;&#65039;', warning:'&#9889;', info:'&#8505;&#65039;' }};
function renderAlerts() {{
  const container = document.getElementById('alert-groups');
  container.innerHTML = '';
  alertsData.forEach(group => {{
    const title = currentLang === 'zh' ? group.type : (group.type_en || group.type);
    const rule = currentLang === 'zh' ? group.rule : (group.rule_en || group.rule);
    let rows = '';
    group.items.forEach(item => {{
      const valClass = group.level;
      const valStr = item.unit === '$'
        ? '$' + Number(item.value).toLocaleString(undefined,{{maximumFractionDigits:0}})
        : item.value + item.unit;
      const extra = item.extra ? '<span class="alert-row-extra">' + item.extra + '</span>' : '';
      rows += '<div class="alert-row">'
        + '<span class="alert-row-name">' + item.name + '</span>'
        + '<span class="alert-row-value ' + valClass + '">' + valStr + '</span>'
        + extra
        + '</div>';
    }});
    container.innerHTML += '<div class="alert-group">'
      + '<div class="alert-group-header ' + group.level + '">'
      + '<span class="alert-group-icon">' + (alertIcons[group.level]||'') + '</span>'
      + '<span class="alert-group-title">' + title + '</span>'
      + '<span class="alert-group-rule">' + rule + '</span>'
      + '<span class="badge badge-warning" style="margin-left:8px;">' + group.items.length + '</span>'
      + '</div>'
      + '<div class="alert-group-body">' + rows + '</div>'
      + '</div>';
  }});
}}

// ═══════════════════════════════════════════
//  Initial render
// ═══════════════════════════════════════════
applyI18n();
rebuildAllCharts();
rebuildAllTables();
renderAlerts();
</script>
</body>
</html>"""

    return html


def run_pipeline(config=None):
    """执行完整的 ingest -> analysis -> forecast -> report 流水线"""
    if config is None:
        config = load_config()

    print("=" * 60)
    print("  Supply Chain Analytics Pipeline")
    print("=" * 60)

    df = run_ingest(config)
    analysis_results = run_analysis(df, config)
    forecast_results = run_forecast(df, config)

    print("[Report] 正在生成 HTML 看板...")
    html = generate_dashboard_html(analysis_results, forecast_results, config)

    base_dir = Path(__file__).parent.parent
    output_dir = base_dir / config["output"]["reports_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / config["output"]["dashboard_file"]

    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"[Report] 看板已保存: {output_file}")
    print(f"[Report] 文件大小: {output_file.stat().st_size / 1024:.1f} KB")
    print("=" * 60)
    print("  Pipeline 完成!")
    print("=" * 60)

    return str(output_file)


if __name__ == "__main__":
    run_pipeline()
