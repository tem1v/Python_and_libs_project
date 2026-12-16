"""Price analytics built on pandas / numpy."""
from decimal import Decimal
from typing import Iterable

import numpy as np
import pandas as pd


def percent_change(p1, p2) -> float | None:
    """ΔP = ((P2 - P1) / P1) * 100%. Returns None when P1 == 0 or values are missing."""
    if p1 is None or p2 is None:
        return None
    p1, p2 = float(p1), float(p2)
    if p1 == 0:
        return None
    return round((p2 - p1) / p1 * 100, 2)


def price_per_unit(price, quantity) -> float | None:
    """Цена за базовую единицу (кг, л, шт). quantity — число в базовых единицах."""
    if price is None or quantity is None:
        return None
    try:
        qty = float(quantity)
        if qty <= 0:
            return None
        return round(float(price) / qty, 2)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def offer_summary(prices: Iterable) -> dict:
    """min / max / mean / median / spread for a list of current prices."""
    arr = np.array([float(p) for p in prices], dtype=float)
    if arr.size == 0:
        return {"count": 0}
    minimum, maximum = float(arr.min()), float(arr.max())
    return {
        "count": int(arr.size),
        "min": round(minimum, 2),
        "max": round(maximum, 2),
        "mean": round(float(arr.mean()), 2),
        "median": round(float(np.median(arr)), 2),
        "spread": round(maximum - minimum, 2),
        "spread_pct": percent_change(minimum, maximum),
    }


def history_dataframe(history_qs) -> pd.DataFrame:
    """PriceHistory queryset -> DataFrame[store, price, recorded_at]."""
    rows = [
        {
            "store": h.store_product.store.name,
            "price": float(h.price),
            "recorded_at": h.recorded_at,
        }
        for h in history_qs
    ]
    df = pd.DataFrame(rows, columns=["store", "price", "recorded_at"])
    if not df.empty:
        df["recorded_at"] = pd.to_datetime(df["recorded_at"])
        df = df.dropna().sort_values("recorded_at")
    return df


def history_stats(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    df = df.sort_values("recorded_at")
    first, last = df["price"].iloc[0], df["price"].iloc[-1]
    return {
        "min": round(float(df["price"].min()), 2),
        "max": round(float(df["price"].max()), 2),
        "mean": round(float(df["price"].mean()), 2),
        "median": round(float(df["price"].median()), 2),
        "first": first,
        "last": last,
        "change_pct": percent_change(first, last),
        "points": int(len(df)),
    }


def category_dataframe(offers_qs) -> pd.DataFrame:
    rows = [
        {
            "category": o.product.category.name,
            "store": o.store.name,
            "product": o.product.name,
            "price": float(o.current_price),
        }
        for o in offers_qs
    ]
    return pd.DataFrame(rows, columns=["category", "store", "product", "price"])


def category_stats(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    grouped = (
        df.groupby("category")["price"]
        .agg(["count", "min", "max", "mean", "median"])
        .round(2)
        .reset_index()
    )
    return grouped.to_dict("records")


def top_movers(history_qs, limit: int = 10) -> list[dict]:
    """Offers with the largest % change between first and last recorded price."""
    rows = [
        {
            "offer_id": h.store_product_id,
            "product": h.store_product.product.name,
            "product_id": h.store_product.product_id,
            "store": h.store_product.store.name,
            "price": float(h.price),
            "recorded_at": h.recorded_at,
        }
        for h in history_qs
    ]
    if not rows:
        return []
    df = pd.DataFrame(rows).sort_values("recorded_at")
    agg = df.groupby(["offer_id", "product", "product_id", "store"])["price"].agg(["first", "last"])
    agg = agg[agg["first"] > 0]
    agg["change_pct"] = ((agg["last"] - agg["first"]) / agg["first"] * 100).round(2)
    agg = agg.reindex(agg["change_pct"].abs().sort_values(ascending=False).index)
    return agg.head(limit).reset_index().to_dict("records")


def dashboard_summary(df: pd.DataFrame) -> dict:
    """Сводные показатели для дашборда аналитики."""
    if df is None or df.empty:
        return {"offers": 0, "products": 0, "categories": 0, "stores": 0}
    return {
        "offers": int(len(df)),
        "products": int(df["product"].nunique()),
        "categories": int(df["category"].nunique()),
        "stores": int(df["store"].nunique()),
        "min_price": round(float(df["price"].min()), 2),
        "max_price": round(float(df["price"].max()), 2),
        "mean_price": round(float(df["price"].mean()), 2),
        "median_price": round(float(df["price"].median()), 2),
    }


def to_decimal(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))
