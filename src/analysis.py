"""
analysis.py - 核心供应链分析模块
计算库存周转率、安全库存、库存天数、订单满足率、ABC分类等核心指标
"""

import pandas as pd
import numpy as np
from pathlib import Path

try:
    from .ingest import load_config, run_ingest
except ImportError:
    from ingest import load_config, run_ingest


# ─────────────────────────────────────────────
#  1. 总览 KPI 指标
# ─────────────────────────────────────────────

def compute_kpi_summary(df):
    """计算总览KPI指标"""
    total_orders = df["Order Id"].nunique()
    total_revenue = df["Sales"].sum()
    total_profit = df["Order Profit Per Order"].sum()
    avg_order_value = total_revenue / total_orders if total_orders > 0 else 0
    overall_profit_margin = total_profit / total_revenue if total_revenue > 0 else 0

    # 延迟发货率
    late_count = df[df["Delivery Status"] == "Late delivery"].shape[0]
    late_rate = late_count / len(df) if len(df) > 0 else 0

    # 订单完成率 (COMPLETE 状态)
    complete_count = df[df["Order Status"] == "COMPLETE"].shape[0]
    completion_rate = complete_count / len(df) if len(df) > 0 else 0

    # 取消率
    cancel_count = df[df["Order Status"] == "CANCELED"].shape[0]
    cancel_rate = cancel_count / len(df) if len(df) > 0 else 0

    # 平均发货天数
    avg_shipping_days = df["Days for shipping (real)"].mean()

    return {
        "total_orders": int(total_orders),
        "total_revenue": round(total_revenue, 2),
        "total_profit": round(total_profit, 2),
        "avg_order_value": round(avg_order_value, 2),
        "overall_profit_margin": round(overall_profit_margin * 100, 2),
        "late_delivery_rate": round(late_rate * 100, 2),
        "order_completion_rate": round(completion_rate * 100, 2),
        "cancel_rate": round(cancel_rate * 100, 2),
        "avg_shipping_days": round(avg_shipping_days, 1),
        "total_customers": int(df["Customer Id"].nunique()),
        "total_products": int(df["Product Name"].nunique()),
        "total_categories": int(df["Category Name"].nunique()),
    }


# ─────────────────────────────────────────────
#  2. ABC 分类分析
# ─────────────────────────────────────────────

def abc_classification(df, config=None):
    """
    基于销售额的 ABC 分类分析
    A: 累计贡献前80%的产品
    B: 累计贡献80%-95%
    C: 剩余
    """
    if config is None:
        config = load_config()

    thresholds = config["analysis"]["abc_thresholds"]

    # 按产品汇总销售额
    product_sales = (
        df.groupby("Product Name")
        .agg(
            total_sales=("Sales", "sum"),
            total_quantity=("Order Item Quantity", "sum"),
            total_profit=("Order Profit Per Order", "sum"),
            order_count=("Order Id", "nunique"),
            avg_price=("Order Item Product Price", "mean"),
        )
        .reset_index()
        .sort_values("total_sales", ascending=False)
    )

    # 计算累计占比
    product_sales["cumulative_sales"] = product_sales["total_sales"].cumsum()
    product_sales["cumulative_pct"] = (
        product_sales["cumulative_sales"] / product_sales["total_sales"].sum()
    )

    # ABC 分类
    product_sales["abc_class"] = "C"
    product_sales.loc[
        product_sales["cumulative_pct"] <= thresholds["A"], "abc_class"
    ] = "A"
    product_sales.loc[
        (product_sales["cumulative_pct"] > thresholds["A"])
        & (product_sales["cumulative_pct"] <= thresholds["B"]),
        "abc_class",
    ] = "B"

    # 统计每个分类的汇总
    abc_summary = (
        product_sales.groupby("abc_class")
        .agg(
            product_count=("Product Name", "count"),
            total_sales=("total_sales", "sum"),
            total_profit=("total_profit", "sum"),
            avg_order_count=("order_count", "mean"),
        )
        .reset_index()
    )
    abc_summary["sales_pct"] = (
        abc_summary["total_sales"] / abc_summary["total_sales"].sum() * 100
    ).round(2)
    abc_summary["product_pct"] = (
        abc_summary["product_count"] / abc_summary["product_count"].sum() * 100
    ).round(2)

    return product_sales, abc_summary


# ─────────────────────────────────────────────
#  3. 库存与供应链指标 (基于订单数据推算)
# ─────────────────────────────────────────────

def compute_inventory_metrics(df, config=None):
    """
    基于订单数据计算库存相关指标
    注：该数据集无直接库存字段，使用销售/订单数据推算
    """
    if config is None:
        config = load_config()

    z = config["analysis"]["service_level_z"]
    working_days = config["analysis"]["working_days_per_year"]

    # 日维度销售汇总
    daily_sales = (
        df.groupby([df["order_date"].dt.date, "Category Name"])
        .agg(
            daily_quantity=("Order Item Quantity", "sum"),
            daily_revenue=("Sales", "sum"),
        )
        .reset_index()
    )
    daily_sales.rename(columns={"order_date": "date"}, inplace=True)

    # 按品类计算指标
    category_metrics = []
    for cat in df["Category Name"].unique():
        cat_data = daily_sales[daily_sales["Category Name"] == cat]
        if len(cat_data) < 7:
            continue

        avg_daily_demand = cat_data["daily_quantity"].mean()
        std_daily_demand = cat_data["daily_quantity"].std()
        avg_daily_revenue = cat_data["daily_revenue"].mean()

        # 平均交付周期 (使用实际发货天数)
        cat_orders = df[df["Category Name"] == cat]
        avg_lead_time = cat_orders["Days for shipping (real)"].mean()
        std_lead_time = cat_orders["Days for shipping (real)"].std()

        # 安全库存 = Z * sqrt(LT * σ_d² + d² * σ_LT²)
        safety_stock = z * np.sqrt(
            avg_lead_time * std_daily_demand**2
            + avg_daily_demand**2 * std_lead_time**2
        )

        # 再订货点 = 平均需求 * 平均交付周期 + 安全库存
        reorder_point = avg_daily_demand * avg_lead_time + safety_stock

        # 库存周转率 (年化) = 年销售量 / 平均库存
        annual_demand = avg_daily_demand * working_days
        avg_inventory = reorder_point  # 简化估算
        inventory_turnover = (
            annual_demand / avg_inventory if avg_inventory > 0 else 0
        )

        # 库存天数 = 365 / 周转率
        days_of_inventory = (
            working_days / inventory_turnover if inventory_turnover > 0 else 999
        )

        category_metrics.append({
            "category": cat,
            "avg_daily_demand": round(avg_daily_demand, 1),
            "std_daily_demand": round(std_daily_demand, 1),
            "avg_daily_revenue": round(avg_daily_revenue, 2),
            "avg_lead_time": round(avg_lead_time, 1),
            "safety_stock": round(safety_stock, 0),
            "reorder_point": round(reorder_point, 0),
            "inventory_turnover": round(inventory_turnover, 2),
            "days_of_inventory": round(days_of_inventory, 1),
        })

    return pd.DataFrame(category_metrics).sort_values(
        "avg_daily_revenue", ascending=False
    )


# ─────────────────────────────────────────────
#  4. 订单满足率分析
# ─────────────────────────────────────────────

def compute_fill_rate(df):
    """
    计算订单满足率（按月、按品类）
    满足率 = COMPLETE 订单数 / 总订单数
    """
    # 按月满足率
    monthly = (
        df.groupby("order_year_month")
        .apply(
            lambda x: pd.Series({
                "total_orders": len(x),
                "complete_orders": (x["Order Status"] == "COMPLETE").sum(),
                "canceled_orders": (x["Order Status"] == "CANCELED").sum(),
                "pending_orders": (x["Order Status"].isin(["PENDING", "PENDING_PAYMENT"])).sum(),
            })
        )
        .reset_index()
    )
    monthly["fill_rate"] = (monthly["complete_orders"] / monthly["total_orders"] * 100).round(2)
    monthly["cancel_rate"] = (monthly["canceled_orders"] / monthly["total_orders"] * 100).round(2)

    # 按品类满足率
    by_category = (
        df.groupby("Category Name")
        .apply(
            lambda x: pd.Series({
                "total_orders": len(x),
                "complete_orders": (x["Order Status"] == "COMPLETE").sum(),
                "fill_rate": round((x["Order Status"] == "COMPLETE").sum() / len(x) * 100, 2),
            })
        )
        .reset_index()
        .sort_values("fill_rate")
    )

    return monthly, by_category


# ─────────────────────────────────────────────
#  5. 发货绩效分析
# ─────────────────────────────────────────────

def compute_shipping_performance(df):
    """发货模式和延迟分析"""
    # 按发货模式统计
    shipping_mode = (
        df.groupby("Shipping Mode")
        .agg(
            order_count=("Order Id", "count"),
            avg_shipping_days=("Days for shipping (real)", "mean"),
            avg_scheduled_days=("Days for shipment (scheduled)", "mean"),
            late_rate=("Late_delivery_risk", "mean"),
            avg_revenue=("Sales", "mean"),
        )
        .reset_index()
    )
    shipping_mode["late_rate"] = (shipping_mode["late_rate"] * 100).round(2)

    # 按发货状态分布
    delivery_status = df["Delivery Status"].value_counts().reset_index()
    delivery_status.columns = ["status", "count"]
    delivery_status["pct"] = (delivery_status["count"] / delivery_status["count"].sum() * 100).round(2)

    return shipping_mode, delivery_status


# ─────────────────────────────────────────────
#  6. 月度趋势分析
# ─────────────────────────────────────────────

def compute_monthly_trends(df):
    """计算月度销售、利润、订单量趋势（含同比/环比）"""
    monthly = (
        df.groupby("order_year_month")
        .agg(
            revenue=("Sales", "sum"),
            profit=("Order Profit Per Order", "sum"),
            order_count=("Order Id", "nunique"),
            avg_order_value=("Sales", "mean"),
            quantity=("Order Item Quantity", "sum"),
            customer_count=("Customer Id", "nunique"),
        )
        .reset_index()
        .sort_values("order_year_month")
    )
    # 环比增长率 (MoM)
    monthly["revenue_mom"] = monthly["revenue"].pct_change() * 100
    # 同比增长率 (YoY) — 与12个月前比较
    monthly["revenue_yoy"] = monthly["revenue"].pct_change(periods=12) * 100
    # 兼容旧字段名
    monthly["revenue_growth"] = monthly["revenue_mom"]
    monthly["order_growth"] = monthly["order_count"].pct_change() * 100
    return monthly


# ─────────────────────────────────────────────
#  7. 区域与市场分析
# ─────────────────────────────────────────────

def compute_market_analysis(df):
    """按市场/区域分析"""
    market = (
        df.groupby("Market")
        .agg(
            revenue=("Sales", "sum"),
            profit=("Order Profit Per Order", "sum"),
            order_count=("Order Id", "nunique"),
            avg_order_value=("Sales", "mean"),
            late_rate=("Late_delivery_risk", "mean"),
        )
        .reset_index()
        .sort_values("revenue", ascending=False)
    )
    market["profit_margin"] = (market["profit"] / market["revenue"] * 100).round(2)
    market["late_rate"] = (market["late_rate"] * 100).round(2)
    return market


# ─────────────────────────────────────────────
#  8. 客户分析
# ─────────────────────────────────────────────

def compute_customer_segments(df):
    """按客户分群分析（含营收占比和利润占比）"""
    segment = (
        df.groupby("Customer Segment")
        .agg(
            revenue=("Sales", "sum"),
            profit=("Order Profit Per Order", "sum"),
            order_count=("Order Id", "nunique"),
            customer_count=("Customer Id", "nunique"),
            avg_order_value=("Sales", "mean"),
        )
        .reset_index()
    )
    segment["revenue_per_customer"] = (segment["revenue"] / segment["customer_count"]).round(2)
    # 营收占比和利润占比
    total_rev = segment["revenue"].sum()
    total_profit = segment["profit"].sum()
    segment["revenue_pct"] = (segment["revenue"] / total_rev * 100).round(2) if total_rev > 0 else 0.0
    # 利润占比：用绝对值总和做分母，保留正负方向
    abs_profit_sum = segment["profit"].abs().sum()
    segment["profit_pct"] = (segment["profit"] / abs_profit_sum * 100).round(2) if abs_profit_sum > 0 else 0.0
    return segment


# ─────────────────────────────────────────────
#  9. 预警检测
# ─────────────────────────────────────────────

def detect_alerts(df, inventory_metrics, abc_products):
    """
    生成供应链预警信息（分组结构）
    返回 list of groups, 每个 group = { level, type, type_en, rule, rule_en, items:[{name, value, unit}] }
    """
    alert_groups = []

    # ── 预警1: 高延迟风险品类（延迟率 > 55%） ──
    cat_late = (
        df.groupby("Category Name")["Late_delivery_risk"]
        .mean()
        .reset_index()
    )
    cat_late.columns = ["category", "late_rate"]
    high_late = cat_late[cat_late["late_rate"] > 0.55].sort_values("late_rate", ascending=False)
    if len(high_late) > 0:
        alert_groups.append({
            "level": "danger",
            "type": "高延迟风险",
            "type_en": "High Delay Risk",
            "rule": "延迟率超过 55%",
            "rule_en": "Late rate > 55%",
            "items": [
                {"name": row["category"], "value": round(row["late_rate"] * 100, 1), "unit": "%"}
                for _, row in high_late.iterrows()
            ],
        })

    # ── 预警2: 低库存周转品类（周转率 < 5） ──
    if not inventory_metrics.empty:
        low_turnover = inventory_metrics[inventory_metrics["inventory_turnover"] < 5].sort_values("inventory_turnover")
        if len(low_turnover) > 0:
            alert_groups.append({
                "level": "warning",
                "type": "库存积压风险",
                "type_en": "Inventory Backlog Risk",
                "rule": "周转率低于 5",
                "rule_en": "Turnover rate < 5",
                "items": [
                    {"name": row["category"], "value": round(row["inventory_turnover"], 1), "unit": "x",
                     "extra": f'{int(row["days_of_inventory"])}d'}
                    for _, row in low_turnover.iterrows()
                ],
            })

    # ── 预警3: A类产品负利润 ──
    a_products = abc_products[abc_products["abc_class"] == "A"]
    negative_profit_a = a_products[a_products["total_profit"] < 0].sort_values("total_profit")
    if len(negative_profit_a) > 0:
        alert_groups.append({
            "level": "danger",
            "type": "A类产品亏损",
            "type_en": "Class-A Product Loss",
            "rule": "A类产品总利润为负",
            "rule_en": "Class-A product with negative profit",
            "items": [
                {"name": row["Product Name"][:35], "value": round(row["total_profit"], 0), "unit": "$"}
                for _, row in negative_profit_a.iterrows()
            ],
        })

    # ── 预警4: 取消率异常月份（> 3%） ──
    monthly_cancel = (
        df.groupby("order_year_month")
        .apply(lambda x: (x["Order Status"] == "CANCELED").sum() / len(x) * 100)
        .reset_index()
    )
    monthly_cancel.columns = ["month", "cancel_rate"]
    high_cancel = monthly_cancel[monthly_cancel["cancel_rate"] > 3].sort_values("cancel_rate", ascending=False)
    if len(high_cancel) > 0:
        alert_groups.append({
            "level": "warning",
            "type": "取消率异常",
            "type_en": "Abnormal Cancel Rate",
            "rule": "月度取消率超过 3%",
            "rule_en": "Monthly cancel rate > 3%",
            "items": [
                {"name": row["month"], "value": round(row["cancel_rate"], 1), "unit": "%"}
                for _, row in high_cancel.iterrows()
            ],
        })

    # 按严重程度排序
    level_order = {"danger": 0, "warning": 1, "info": 2}
    alert_groups.sort(key=lambda x: level_order.get(x["level"], 99))

    return alert_groups


# ─────────────────────────────────────────────
#  主流程
# ─────────────────────────────────────────────

def run_analysis(df=None, config=None):
    """
    执行完整分析流程
    Returns: dict with all analysis results
    """
    if config is None:
        config = load_config()
    if df is None:
        df = run_ingest(config)

    print("\n[Analysis] 开始核心指标分析...")

    results = {}

    # KPI 总览
    results["kpi"] = compute_kpi_summary(df)
    print(f"  ✓ KPI 总览完成")

    # ABC 分类
    abc_products, abc_summary = abc_classification(df, config)
    results["abc_products"] = abc_products
    results["abc_summary"] = abc_summary
    print(f"  ✓ ABC 分类完成: A={len(abc_products[abc_products['abc_class']=='A'])} / "
          f"B={len(abc_products[abc_products['abc_class']=='B'])} / "
          f"C={len(abc_products[abc_products['abc_class']=='C'])}")

    # 库存指标
    results["inventory_metrics"] = compute_inventory_metrics(df, config)
    print(f"  ✓ 库存指标完成: {len(results['inventory_metrics'])} 个品类")

    # 订单满足率
    fill_monthly, fill_category = compute_fill_rate(df)
    results["fill_rate_monthly"] = fill_monthly
    results["fill_rate_category"] = fill_category
    print(f"  ✓ 订单满足率完成")

    # 发货绩效
    shipping_mode, delivery_status = compute_shipping_performance(df)
    results["shipping_mode"] = shipping_mode
    results["delivery_status"] = delivery_status
    print(f"  ✓ 发货绩效完成")

    # 月度趋势
    results["monthly_trends"] = compute_monthly_trends(df)
    print(f"  ✓ 月度趋势完成: {len(results['monthly_trends'])} 个月")

    # 市场分析
    results["market_analysis"] = compute_market_analysis(df)
    print(f"  ✓ 市场分析完成: {len(results['market_analysis'])} 个市场")

    # 客户分群
    results["customer_segments"] = compute_customer_segments(df)
    print(f"  ✓ 客户分群完成")

    # 预警信息
    results["alerts"] = detect_alerts(df, results["inventory_metrics"], abc_products)
    total_alert_items = sum(len(g["items"]) for g in results["alerts"])
    print(f"  ✓ 预警检测完成: {len(results['alerts'])} 组预警, 共 {total_alert_items} 条")

    print("[Analysis] 分析完成!\n")
    return results


if __name__ == "__main__":
    results = run_analysis()
    print("\n=== KPI 总览 ===")
    for k, v in results["kpi"].items():
        print(f"  {k}: {v}")
