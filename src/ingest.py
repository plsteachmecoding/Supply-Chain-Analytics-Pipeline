"""
ingest.py - 数据加载与清洗模块
负责读取原始CSV数据，处理缺失值、异常值、数据类型转换，输出标准化的干净DataFrame
"""

import os
import pandas as pd
import numpy as np
import yaml
from pathlib import Path


def load_config(config_path=None):
    """加载配置文件"""
    if config_path is None:
        config_path = Path(__file__).parent.parent / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_raw_data(config=None):
    """
    加载原始供应链数据集
    Returns: raw DataFrame
    """
    if config is None:
        config = load_config()

    base_dir = Path(__file__).parent.parent
    # 优先从 data/raw/ 读取，找不到则从根目录读
    raw_dir = base_dir / config["data"]["raw_dir"]
    main_file = config["data"]["main_file"]
    encoding = config["data"].get("encoding", "latin-1")

    file_path = raw_dir / main_file
    if not file_path.exists():
        file_path = base_dir / main_file

    if not file_path.exists():
        raise FileNotFoundError(f"找不到数据文件: {main_file}")

    print(f"[Ingest] 正在加载数据: {file_path}")
    df = pd.read_csv(file_path, encoding=encoding)
    print(f"[Ingest] 原始数据: {df.shape[0]} 行 × {df.shape[1]} 列")
    return df


def clean_column_names(df):
    """标准化列名：去空格、统一格式"""
    df.columns = df.columns.str.strip()
    return df


def parse_dates(df):
    """解析日期列"""
    date_cols = {
        "order date (DateOrders)": "order_date",
        "shipping date (DateOrders)": "shipping_date",
    }
    for raw_col, new_col in date_cols.items():
        if raw_col in df.columns:
            df[new_col] = pd.to_datetime(df[raw_col], format="mixed", dayfirst=False)
            df.drop(columns=[raw_col], inplace=True)
    return df


def handle_missing_values(df):
    """处理缺失值"""
    # 记录缺失情况
    missing = df.isnull().sum()
    missing_cols = missing[missing > 0]
    if len(missing_cols) > 0:
        print(f"[Ingest] 发现缺失值列:")
        for col, count in missing_cols.items():
            pct = count / len(df) * 100
            print(f"         {col}: {count} ({pct:.1f}%)")

    # 数值列用中位数填充
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    for col in numeric_cols:
        if df[col].isnull().any():
            df[col].fillna(df[col].median(), inplace=True)

    # 分类列用众数填充
    cat_cols = df.select_dtypes(include=["object", "category"]).columns
    for col in cat_cols:
        if df[col].isnull().any():
            mode_val = df[col].mode()
            if len(mode_val) > 0:
                df[col].fillna(mode_val[0], inplace=True)

    # 日期列删除缺失行（通常极少）
    date_cols = df.select_dtypes(include=["datetime64"]).columns
    if len(date_cols) > 0:
        before = len(df)
        df.dropna(subset=date_cols, inplace=True)
        dropped = before - len(df)
        if dropped > 0:
            print(f"[Ingest] 因日期缺失删除 {dropped} 行")

    return df


def handle_outliers(df):
    """处理关键数值列的异常值（IQR 方法裁剪）"""
    outlier_cols = ["Sales", "Order Item Quantity", "Benefit per order", "Order Item Product Price"]
    for col in outlier_cols:
        if col not in df.columns:
            continue
        Q1 = df[col].quantile(0.01)
        Q99 = df[col].quantile(0.99)
        before_clip = df[col].describe()
        df[col] = df[col].clip(lower=Q1, upper=Q99)

    return df


def convert_types(df):
    """转换数据类型"""
    # 整数型字段
    int_cols = [
        "Days for shipping (real)", "Days for shipment (scheduled)",
        "Late_delivery_risk", "Category Id", "Customer Id",
        "Order Id", "Order Item Id", "Order Item Quantity",
        "Product Card Id", "Product Category Id", "Product Status",
    ]
    for col in int_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    # 浮点型字段
    float_cols = [
        "Benefit per order", "Sales per customer", "Sales",
        "Order Item Discount", "Order Item Discount Rate",
        "Order Item Product Price", "Order Item Profit Ratio",
        "Order Item Total", "Order Profit Per Order",
        "Latitude", "Longitude", "Product Price",
    ]
    for col in float_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # 分类型字段
    cat_cols = [
        "Type", "Delivery Status", "Category Name", "Customer Segment",
        "Department Name", "Market", "Order Region", "Order Status",
        "Shipping Mode",
    ]
    for col in cat_cols:
        if col in df.columns:
            df[col] = df[col].astype("category")

    return df


def add_derived_features(df):
    """添加派生特征"""
    # 发货延迟天数
    if "shipping_date" in df.columns and "order_date" in df.columns:
        df["actual_shipping_days"] = (df["shipping_date"] - df["order_date"]).dt.days

    # 是否延迟发货（实际 > 计划）
    if "Days for shipping (real)" in df.columns and "Days for shipment (scheduled)" in df.columns:
        df["is_late"] = (df["Days for shipping (real)"] > df["Days for shipment (scheduled)"]).astype(int)

    # 订单年/月/季度
    if "order_date" in df.columns:
        df["order_year"] = df["order_date"].dt.year
        df["order_month"] = df["order_date"].dt.month
        df["order_quarter"] = df["order_date"].dt.quarter
        df["order_year_month"] = df["order_date"].dt.to_period("M").astype(str)

    # 利润率
    if "Order Profit Per Order" in df.columns and "Sales" in df.columns:
        df["profit_margin"] = np.where(
            df["Sales"] > 0,
            df["Order Profit Per Order"] / df["Sales"],
            0,
        )

    # 折扣标记
    if "Order Item Discount Rate" in df.columns:
        df["has_discount"] = (df["Order Item Discount Rate"] > 0).astype(int)

    return df


def run_ingest(config=None):
    """
    执行完整的数据加载与清洗流程
    Returns: 清洗后的 DataFrame
    """
    if config is None:
        config = load_config()

    print("=" * 60)
    print("[Ingest] 开始数据加载与清洗流程")
    print("=" * 60)

    # 1. 加载原始数据
    df = load_raw_data(config)

    # 2. 清理列名
    df = clean_column_names(df)

    # 3. 解析日期
    df = parse_dates(df)

    # 4. 处理缺失值
    df = handle_missing_values(df)

    # 5. 处理异常值
    df = handle_outliers(df)

    # 6. 转换数据类型
    df = convert_types(df)

    # 7. 添加派生特征
    df = add_derived_features(df)

    print(f"\n[Ingest] 清洗完成: {df.shape[0]} 行 × {df.shape[1]} 列")
    print(f"[Ingest] 日期范围: {df['order_date'].min()} ~ {df['order_date'].max()}")
    print(f"[Ingest] 产品数量: {df['Product Name'].nunique()}")
    print(f"[Ingest] 订单数量: {df['Order Id'].nunique()}")
    print("=" * 60)

    return df


if __name__ == "__main__":
    df = run_ingest()
    print(df.info())
    print(df.head())
