"""Matplotlib / Seaborn charts rendered to base64 PNG for templates."""
import base64
import io

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import seaborn as sns  # noqa: E402

sns.set_theme(style="whitegrid")


def _to_base64(fig) -> str:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def price_history_chart(df) -> str | None:
    """Line chart: price over time for each store."""
    if df is None or df.empty:
        return None
    fig, ax = plt.subplots(figsize=(8, 3.5))
    sns.lineplot(data=df, x="recorded_at", y="price", hue="store", marker="o", ax=ax)
    ax.set_xlabel("Дата")
    ax.set_ylabel("Цена, ₽")
    ax.set_title("Динамика цены")
    fig.autofmt_xdate()
    return _to_base64(fig)


def store_comparison_chart(offers) -> str | None:
    """Bar chart: current price per store."""
    offers = list(offers)
    if not offers:
        return None
    names = [o.store.name for o in offers]
    prices = [float(o.current_price) for o in offers]
    fig, ax = plt.subplots(figsize=(6, 3))
    sns.barplot(x=names, y=prices, hue=names, palette="crest", legend=False, ax=ax)
    ax.set_xlabel("")
    ax.set_ylabel("Цена, ₽")
    ax.set_title("Сравнение магазинов")
    return _to_base64(fig)


def category_distribution_chart(df) -> str | None:
    """Box plot: price distribution per category."""
    if df is None or df.empty:
        return None
    fig, ax = plt.subplots(figsize=(9, 4))
    sns.boxplot(data=df, y="category", x="price", ax=ax)
    ax.set_xlabel("Цена, ₽")
    ax.set_ylabel("")
    ax.set_title("Распределение цен по категориям")
    return _to_base64(fig)


def price_histogram(df) -> str | None:
    if df is None or df.empty:
        return None
    fig, ax = plt.subplots(figsize=(7, 3))
    sns.histplot(data=df, x="price", bins=20, ax=ax)
    ax.set_xlabel("Цена, ₽")
    ax.set_title("Распределение цен")
    return _to_base64(fig)
