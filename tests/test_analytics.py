import pandas as pd
import pytest

from analytics import charts, services


def test_offer_summary():
    s = services.offer_summary([100, 200, 300, 1000])
    assert s == {
        "count": 4, "min": 100, "max": 1000, "mean": 400, "median": 250,
        "spread": 900, "spread_pct": 900.0,
    }


def test_offer_summary_empty():
    assert services.offer_summary([]) == {"count": 0}


@pytest.mark.parametrize("p1, p2, expected", [(100, 110, 10.0), (200, 150, -25.0), (450, 450, 0.0)])
def test_percent_change(p1, p2, expected):
    assert services.percent_change(p1, p2) == expected


def test_percent_change_zero_base():
    assert services.percent_change(0, 100) is None


def test_history_stats():
    df = pd.DataFrame(
        {"store": ["A", "A", "A"], "price": [100.0, 120.0, 90.0],
         "recorded_at": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"])}
    )
    s = services.history_stats(df)
    assert (s["min"], s["max"], s["median"], s["change_pct"]) == (90, 120, 100, -10.0)


def test_category_stats():
    df = pd.DataFrame({"category": ["a", "a", "b"], "store": ["x"] * 3, "product": ["p"] * 3, "price": [1.0, 3.0, 5.0]})
    rows = {r["category"]: r for r in services.category_stats(df)}
    assert rows["a"]["mean"] == 2 and rows["b"]["count"] == 1


def test_charts_return_png_base64():
    df = pd.DataFrame(
        {"store": ["A", "B"], "price": [1.0, 2.0], "recorded_at": pd.to_datetime(["2026-01-01", "2026-01-02"]),
         "category": ["c", "c"]}
    )
    assert charts.price_history_chart(df).startswith("iVBOR")  # PNG magic in base64
    assert charts.category_distribution_chart(df).startswith("iVBOR")
    assert charts.price_history_chart(pd.DataFrame()) is None


@pytest.mark.django_db
def test_dashboard_view(client, offers):
    resp = client.get("/analytics/")
    assert resp.status_code == 200
    movers = resp.context["top_movers"]
    assert {round(m["change_pct"], 2) for m in movers} == {-10.0, 8.33}
