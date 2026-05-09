"""
forecast.py - 需求预测模块
使用移动平均和指数平滑方法进行需求预测
"""

import pandas as pd
import numpy as np
from pathlib import Path

try:
    from .ingest import load_config, run_ingest
except ImportError:
    from ingest import load_config, run_ingest


def prepare_daily_series(df, group_col=None):
    """
    将订单数据转换为日维度时间序列
    Args:
        df: 清洗后的DataFrame
        group_col: 分组列名 (如 'Category Name')，None 则汇总全局
    Returns:
        DataFrame or dict of DataFrames (按分组)
    """
    df_copy = df.copy()
    df_copy["date"] = df_copy["order_date"].dt.date

    if group_col is None:
        daily = (
            df_copy.groupby("date")
            .agg(quantity=("Order Item Quantity", "sum"), revenue=("Sales", "sum"))
            .reset_index()
        )
        daily["date"] = pd.to_datetime(daily["date"])
        daily = daily.set_index("date").asfreq("D").fillna(0).reset_index()
        return daily

    groups = {}
    for name, group in df_copy.groupby(group_col):
        daily = (
            group.groupby("date")
            .agg(quantity=("Order Item Quantity", "sum"), revenue=("Sales", "sum"))
            .reset_index()
        )
        daily["date"] = pd.to_datetime(daily["date"])
        daily = daily.set_index("date").asfreq("D").fillna(0).reset_index()
        groups[name] = daily
    return groups


def moving_average_forecast(series, windows, horizon):
    """
    移动平均预测
    Args:
        series: pd.Series，时间序列值
        windows: list of int，窗口大小列表
        horizon: int，预测步数
    Returns:
        dict of forecast results for each window
    """
    results = {}
    for w in windows:
        if len(series) < w:
            continue

        # 历史拟合值
        ma = series.rolling(window=w, min_periods=1).mean()

        # 预测值 = 最后一个窗口的均值
        last_ma = series.iloc[-w:].mean()
        forecast = np.full(horizon, last_ma)

        # 预测区间（基于历史残差标准差）
        residuals = series.iloc[w:] - ma.iloc[w:]
        std_residual = residuals.std() if len(residuals) > 0 else 0

        results[f"MA_{w}"] = {
            "fitted": ma.values,
            "forecast": forecast,
            "lower": forecast - 1.96 * std_residual,
            "upper": forecast + 1.96 * std_residual,
            "rmse": np.sqrt((residuals**2).mean()) if len(residuals) > 0 else 0,
            "mae": residuals.abs().mean() if len(residuals) > 0 else 0,
        }

    return results


def exponential_smoothing_forecast(series, alpha, horizon):
    """
    简单指数平滑预测
    Args:
        series: pd.Series，时间序列值
        alpha: float，平滑系数 (0 < alpha < 1)
        horizon: int，预测步数
    Returns:
        dict with forecast results
    """
    n = len(series)
    if n < 2:
        return None

    # 计算拟合值
    fitted = np.zeros(n)
    fitted[0] = series.iloc[0]
    for t in range(1, n):
        fitted[t] = alpha * series.iloc[t] + (1 - alpha) * fitted[t - 1]

    # 预测 = 最后一个平滑值
    last_smoothed = fitted[-1]
    forecast = np.full(horizon, last_smoothed)

    # 残差
    residuals = series.values[1:] - fitted[1:]
    std_residual = np.std(residuals) if len(residuals) > 0 else 0

    # 指数平滑的预测区间会随步数增大
    steps = np.arange(1, horizon + 1)
    interval_factor = np.sqrt(1 + (steps - 1) * alpha**2)

    return {
        "fitted": fitted,
        "forecast": forecast,
        "lower": forecast - 1.96 * std_residual * interval_factor,
        "upper": forecast + 1.96 * std_residual * interval_factor,
        "rmse": np.sqrt(np.mean(residuals**2)) if len(residuals) > 0 else 0,
        "mae": np.mean(np.abs(residuals)) if len(residuals) > 0 else 0,
        "alpha": alpha,
    }


def double_exponential_smoothing(series, alpha, beta, horizon):
    """
    双参数指数平滑（Holt线性趋势法）
    捕捉水平 + 趋势
    """
    n = len(series)
    if n < 3:
        return None

    # 初始化
    level = np.zeros(n)
    trend = np.zeros(n)
    fitted = np.zeros(n)

    level[0] = series.iloc[0]
    trend[0] = series.iloc[1] - series.iloc[0]
    fitted[0] = level[0]

    for t in range(1, n):
        level[t] = alpha * series.iloc[t] + (1 - alpha) * (level[t-1] + trend[t-1])
        trend[t] = beta * (level[t] - level[t-1]) + (1 - beta) * trend[t-1]
        fitted[t] = level[t-1] + trend[t-1]

    # 预测
    forecast = np.array([level[-1] + (i + 1) * trend[-1] for i in range(horizon)])
    forecast = np.maximum(forecast, 0)  # 需求不能为负

    # 残差
    residuals = series.values[1:] - fitted[1:]
    std_residual = np.std(residuals) if len(residuals) > 0 else 0

    steps = np.arange(1, horizon + 1)

    return {
        "fitted": fitted,
        "forecast": forecast,
        "lower": np.maximum(forecast - 1.96 * std_residual * np.sqrt(steps), 0),
        "upper": forecast + 1.96 * std_residual * np.sqrt(steps),
        "rmse": np.sqrt(np.mean(residuals**2)),
        "mae": np.mean(np.abs(residuals)),
        "alpha": alpha,
        "beta": beta,
    }


def find_best_alpha(series, alpha_range=None):
    """通过网格搜索找到最优平滑系数"""
    if alpha_range is None:
        alpha_range = np.arange(0.05, 1.0, 0.05)

    best_alpha = 0.3
    best_rmse = float("inf")

    for alpha in alpha_range:
        n = len(series)
        fitted = np.zeros(n)
        fitted[0] = series.iloc[0]
        for t in range(1, n):
            fitted[t] = alpha * series.iloc[t] + (1 - alpha) * fitted[t - 1]
        residuals = series.values[1:] - fitted[1:]
        rmse = np.sqrt(np.mean(residuals**2))
        if rmse < best_rmse:
            best_rmse = rmse
            best_alpha = alpha

    return round(best_alpha, 2)


def run_forecast(df=None, config=None):
    """
    执行完整预测流程
    Returns: dict with forecast results
    """
    if config is None:
        config = load_config()
    if df is None:
        df = run_ingest(config)

    forecast_config = config["forecast"]
    windows = forecast_config["ma_windows"]
    alpha = forecast_config["ema_alpha"]
    horizon = forecast_config["horizon"]
    min_points = forecast_config["min_data_points"]

    print("[Forecast] 开始需求预测...")

    results = {}

    # ── 全局日需求预测 ──
    daily_global = prepare_daily_series(df)
    series = daily_global["quantity"]

    if len(series) >= min_points:
        # 最优 alpha
        best_alpha = find_best_alpha(series)
        print(f"  最优平滑系数 alpha = {best_alpha}")

        # 移动平均
        ma_results = moving_average_forecast(series, windows, horizon)

        # 简单指数平滑
        ses_result = exponential_smoothing_forecast(series, best_alpha, horizon)

        # Holt线性趋势
        holt_result = double_exponential_smoothing(series, best_alpha, 0.1, horizon)

        # 选择最佳模型
        all_models = {}
        all_models.update(ma_results)
        if ses_result:
            all_models["SES"] = ses_result
        if holt_result:
            all_models["Holt"] = holt_result

        best_model = min(all_models.items(), key=lambda x: x[1]["rmse"])
        print(f"  全局最佳模型: {best_model[0]} (RMSE={best_model[1]['rmse']:.2f})")

        results["global"] = {
            "daily_data": daily_global,
            "models": all_models,
            "best_model": best_model[0],
            "horizon": horizon,
        }

    # ── Top 品类预测 ──
    top_categories = (
        df.groupby("Category Name")["Sales"]
        .sum()
        .nlargest(5)
        .index.tolist()
    )

    category_forecasts = {}
    daily_by_cat = prepare_daily_series(df, "Category Name")

    for cat in top_categories:
        if cat not in daily_by_cat:
            continue
        cat_daily = daily_by_cat[cat]
        cat_series = cat_daily["quantity"]

        if len(cat_series) < min_points:
            continue

        cat_alpha = find_best_alpha(cat_series)
        cat_models = moving_average_forecast(cat_series, windows, horizon)
        ses = exponential_smoothing_forecast(cat_series, cat_alpha, horizon)
        if ses:
            cat_models["SES"] = ses

        best = min(cat_models.items(), key=lambda x: x[1]["rmse"])
        category_forecasts[cat] = {
            "daily_data": cat_daily,
            "models": cat_models,
            "best_model": best[0],
        }
        print(f"  品类 [{cat}] 最佳模型: {best[0]} (RMSE={best[1]['rmse']:.2f})")

    results["categories"] = category_forecasts

    # ── 月度趋势预测 ──
    monthly_revenue = (
        df.groupby(df["order_date"].dt.to_period("M"))["Sales"]
        .sum()
        .reset_index()
    )
    monthly_revenue.columns = ["period", "revenue"]
    monthly_revenue["period_str"] = monthly_revenue["period"].astype(str)

    if len(monthly_revenue) >= 6:
        rev_series = monthly_revenue["revenue"]
        best_a = find_best_alpha(rev_series)
        rev_forecast = exponential_smoothing_forecast(rev_series, best_a, 6)
        holt_rev = double_exponential_smoothing(rev_series, best_a, 0.1, 6)

        results["monthly_revenue"] = {
            "history": monthly_revenue,
            "ses_forecast": rev_forecast,
            "holt_forecast": holt_rev,
        }
        print(f"  月度收入预测完成 (6个月)")

    print("[Forecast] 预测完成!\n")
    return results


if __name__ == "__main__":
    results = run_forecast()
    if "global" in results:
        print(f"\n全局最佳模型: {results['global']['best_model']}")
        for name, model in results["global"]["models"].items():
            print(f"  {name}: RMSE={model['rmse']:.2f}, MAE={model['mae']:.2f}")
