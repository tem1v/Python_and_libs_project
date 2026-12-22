"""Estimate calculations: best offers per item, one-store vs multi-store plans, delivery.

All money is Decimal; packaging is converted to a common base unit before comparing
(ТЗ п. 3.4). The function is pure — it only reads the DB and returns dataclasses.
"""
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

from catalog.models import Store
from catalog.units import normalize_unit

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class OfferChoice:
    store: str
    store_id: int
    url: str
    unit_price: Decimal  # price of one packaging
    total: Decimal       # price for the requested quantity of this product
    per_base: Decimal | None  # price per kg / l / m2, if unit is recognized
    base_unit: str
    offer_id: int


@dataclass
class EstimateRow:
    item_id: int
    product: object
    quantity: Decimal
    unit: str
    fixed_store_id: int | None = None
    choices: list[OfferChoice] = field(default_factory=list)
    # all stores with an in-stock compatible offer, BEFORE fixed_store filtering;
    # used to populate the store switcher in the UI
    available_stores: list[tuple[int, str]] = field(default_factory=list)

    @property
    def best(self) -> OfferChoice | None:
        return min(self.choices, key=lambda c: (c.total, c.store)) if self.choices else None


@dataclass
class Plan:
    title: str
    lines: list[dict]  # {"row": EstimateRow, "choice": OfferChoice}
    goods_total: Decimal
    delivery_total: Decimal
    total: Decimal
    stores: list[str]
    missing: list = field(default_factory=list)

    @property
    def orders(self) -> int:
        return len(self.stores)

    @property
    def covers_all(self) -> bool:
        return not self.missing


@dataclass
class EstimateResult:
    rows: list[EstimateRow]
    one_store: Plan | None
    best_prices: Plan | None
    optimal: Plan | None
    savings: Decimal = Decimal("0.00")
    savings_pct: float | None = None
    warnings: list[str] = field(default_factory=list)


def _delivery_total(stores: dict[int, Store], subtotals: dict[int, Decimal]) -> Decimal:
    """Delivery is charged once per used store, unless its free threshold is reached."""
    total = Decimal("0")
    for store_id, subtotal in subtotals.items():
        store = stores.get(store_id)
        if store is None:
            continue
        cost = store.delivery_cost or Decimal("0")
        if store.free_delivery_from is not None and subtotal >= store.free_delivery_from:
            cost = Decimal("0")
        total += cost
    return money(total)


def _plan(title: str, lines: list[dict], stores: dict[int, Store], missing: list) -> Plan:
    goods = money(sum((line["choice"].total for line in lines), Decimal("0")))
    subtotals: dict[int, Decimal] = {}
    for line in lines:
        sid = line["choice"].store_id
        subtotals[sid] = subtotals.get(sid, Decimal("0")) + line["choice"].total
    delivery = _delivery_total(stores, subtotals)
    names = sorted({line["choice"].store for line in lines})
    return Plan(
        title=title,
        lines=lines,
        goods_total=goods,
        delivery_total=delivery,
        total=money(goods + delivery),
        stores=names,
        missing=missing,
    )


def build_estimate(shopping_list) -> EstimateResult:
    """Compare purchase strategies for ``shopping_list`` (active or archived)."""
    items = list(
        shopping_list.items.select_related("product", "fixed_store").prefetch_related("product__offers__store")
    )
    stores = {s.pk: s for s in Store.objects.all()}
    warnings: list[str] = []
    rows: list[EstimateRow] = []

    for item in items:
        product = item.product
        qty_packs = Decimal(item.quantity)
        list_base_qty, list_base = normalize_unit(product.unit)
        row = EstimateRow(
            item_id=item.pk, product=product, quantity=qty_packs, unit=product.unit,
            fixed_store_id=item.fixed_store_id,
        )
        for offer in product.offers.filter(in_stock=True).select_related("store"):
            offer_base_qty, offer_base = normalize_unit(getattr(offer, "unit", "") or product.unit)
            if list_base and offer_base and list_base != offer_base:
                continue  # kg vs l — not comparable
            if (offer.store_id, offer.store.name) not in row.available_stores:
                row.available_stores.append((offer.store_id, offer.store.name))
            if item.fixed_store_id and offer.store_id != item.fixed_store_id:
                continue
            factor = list_base_qty if list_base_qty and list_base_qty > 0 else Decimal("1")
            offer_factor = offer_base_qty if offer_base_qty and offer_base_qty > 0 else factor
            # bring requested volume to the offer's packaging
            total = money(offer.current_price * (qty_packs * factor / offer_factor))
            per_base = money(offer.current_price / offer_factor) if offer_factor and offer_factor > 0 else None
            row.choices.append(
                OfferChoice(
                    store=offer.store.name,
                    store_id=offer.store_id,
                    url=offer.url,
                    unit_price=offer.current_price,
                    total=total,
                    per_base=per_base,
                    base_unit=list_base or offer_base,
                    offer_id=offer.pk,
                )
            )
        if not row.choices:
            label = f"«{product.name}»"
            if item.fixed_store:
                label += f" в {item.fixed_store.name}"
            warnings.append(f"Нет предложений в наличии для {label}")
        rows.append(row)

    if not rows:
        return EstimateResult(rows=[], one_store=None, best_prices=None, optimal=None, warnings=warnings)

    # 1) Everything in one store
    store_ids = sorted({c.store_id for row in rows for c in row.choices})
    one_candidates: list[Plan] = []
    for sid in store_ids:
        lines, missing = [], []
        for row in rows:
            choice = min((c for c in row.choices if c.store_id == sid), key=lambda c: c.total, default=None)
            if choice is None:
                missing.append(row.product)
            else:
                lines.append({"row": row, "choice": choice})
        one_candidates.append(_plan("Всё в одном магазине", lines, stores, missing))
    complete = [p for p in one_candidates if p.covers_all]
    one_store = min(complete, key=lambda p: p.total) if complete else None
    if one_store is None:
        one_store = min(one_candidates, key=lambda p: (len(p.missing), p.total), default=None)
        if one_store is not None:
            warnings.append(
                f"Ни один магазин не покрывает всю смету: в «{one_store.stores[0]}» нет "
                f"{len(one_store.missing)} позиции(й)"
            )

    # 2) Cheapest offer for every item, ignoring the number of orders
    best_lines, best_missing = [], []
    for row in rows:
        if row.best is None:
            best_missing.append(row.product)
        else:
            best_lines.append({"row": row, "choice": row.best})
    best_prices = _plan("По лучшим ценам", best_lines, stores, best_missing)

    # 3) Optimum including delivery and number of stores (exact search for <= 8 stores)
    involved = sorted({c.store_id for row in rows for c in row.choices})
    optimal = None
    if len(involved) <= 8:
        for size in range(1, len(involved) + 1):
            for subset in combinations(involved, size):
                allowed = set(subset)
                lines = []
                for row in rows:
                    choice = min(
                        (c for c in row.choices if c.store_id in allowed),
                        key=lambda c: c.total,
                        default=None,
                    )
                    if choice is None:
                        break
                    lines.append({"row": row, "choice": choice})
                if len(lines) != len(rows):
                    continue
                candidate = _plan("Оптимально с доставкой", lines, stores, [])
                if optimal is None or (candidate.total, candidate.orders) < (optimal.total, optimal.orders):
                    optimal = candidate
    else:
        optimal = best_prices  # fallback for a very large number of stores

    if one_store and optimal and one_store.covers_all:
        savings = max(Decimal("0.00"), money(one_store.total - optimal.total))
        pct = round(float(savings) / float(one_store.total) * 100, 2) if one_store.total > 0 else None
    else:
        savings, pct = Decimal("0.00"), None

    return EstimateResult(
        rows=rows,
        one_store=one_store,
        best_prices=best_prices,
        optimal=optimal,
        savings=savings,
        savings_pct=pct,
        warnings=warnings,
    )
