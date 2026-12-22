import csv
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from catalog.models import Product, Store

from .models import ShoppingList, ShoppingListItem
from .pdf import render_estimate_pdf
from .services import build_estimate


def _parse_quantity(value, default=Decimal("1")) -> Decimal | None:
    try:
        qty = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return qty if qty > 0 else None


def _active(user) -> ShoppingList:
    return ShoppingList.get_active(user)


def _safe_next(request, fallback):
    target = request.POST.get("next") or ""
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return target
    return fallback


@login_required
def estimate_list(request):
    lst = _active(request.user)
    result = build_estimate(lst)
    archived = ShoppingList.objects.filter(user=request.user, is_archived=True)[:8]
    return render(
        request,
        "estimate/list.html",
        {
            "shopping_list": lst,
            "estimate": result,
            "plans": [p for p in (result.one_store, result.best_prices, result.optimal) if p is not None],
            "archived": archived,
        },
    )


@login_required
@require_POST
def estimate_add(request):
    product = get_object_or_404(Product, pk=request.POST.get("product_id"))
    qty = _parse_quantity(request.POST.get("quantity"))
    if qty is None:
        messages.error(request, "Укажите корректное количество больше нуля")
        return redirect(_safe_next(request, product.get_absolute_url()))
    store = None
    if request.POST.get("store_id"):
        store = Store.objects.filter(pk=request.POST["store_id"], offers__product=product).first()
    item, created = ShoppingListItem.objects.get_or_create(
        shopping_list=_active(request.user), product=product, defaults={"quantity": qty, "fixed_store": store}
    )
    if not created:
        item.quantity += qty
        if store is not None:
            item.fixed_store = store
        item.save(update_fields=["quantity", "fixed_store"])
    messages.success(request, f"«{product.name}» добавлен в смету")
    return redirect(_safe_next(request, "estimate:list"))


@login_required
@require_POST
def estimate_update(request, item_id):
    item = get_object_or_404(
        ShoppingListItem, pk=item_id, shopping_list__user=request.user, shopping_list__is_archived=False
    )
    qty = _parse_quantity(request.POST.get("quantity"))
    if qty is None:
        item.delete()
        messages.info(request, "Позиция удалена из сметы")
    else:
        item.quantity = qty
        store_id = request.POST.get("fixed_store", "").strip()
        if store_id == "":
            item.fixed_store = None
        elif store_id.isdigit():
            item.fixed_store = Store.objects.filter(
                pk=int(store_id), offers__product=item.product, offers__in_stock=True
            ).first()
        item.save(update_fields=["quantity", "fixed_store"])
    return redirect("estimate:list")


@login_required
@require_POST
def estimate_remove(request, item_id):
    ShoppingListItem.objects.filter(
        pk=item_id, shopping_list__user=request.user, shopping_list__is_archived=False
    ).delete()
    messages.info(request, "Позиция удалена из сметы")
    return redirect("estimate:list")


@login_required
@require_POST
def estimate_clear(request):
    _active(request.user).items.all().delete()
    messages.info(request, "Смета очищена")
    return redirect("estimate:list")


@login_required
@require_POST
def estimate_save(request):
    lst = _active(request.user)
    if not lst.items.exists():
        messages.warning(request, "Смета пуста — нечего сохранять")
        return redirect("estimate:list")
    result = build_estimate(lst)
    lst.saved_total = result.optimal.total if result.optimal else None
    lst.saved_savings = result.savings
    lst.saved_at = timezone.now()
    lst.is_archived = True
    lst.save(update_fields=["saved_total", "saved_savings", "saved_at", "is_archived"])
    messages.success(request, "Смета сохранена в архив. Можно собирать новую.")
    return redirect("estimate:list")


def _csv_response(lst: ShoppingList) -> HttpResponse:
    result = build_estimate(lst)
    filename = f"estimate-{lst.pk}.csv" if lst.is_archived else "estimate.csv"
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")  # BOM for Excel on Windows
    writer = csv.writer(response)
    writer.writerow([f"Смета: {lst.name}"])
    if lst.is_archived:
        writer.writerow([
            "Сохранена", lst.saved_at.strftime("%d.%m.%Y %H:%M") if lst.saved_at else "—",
            "Итог при сохранении, ₽", lst.saved_total if lst.saved_total is not None else "—",
            "Экономия при сохранении, ₽", lst.saved_savings if lst.saved_savings is not None else "—",
        ])
    writer.writerow([])
    writer.writerow(["Позиция сметы"])
    writer.writerow(["Товар", "Фасовка", "Количество", "Лучший магазин", "Цена за упаковку, ₽", "Сумма, ₽", "За базовую единицу"])
    for row in result.rows:
        best = row.best
        writer.writerow([
            row.product.name,
            row.unit or "—",
            row.quantity,
            best.store if best else "нет предложений",
            best.unit_price if best else "—",
            best.total if best else "—",
            f"{best.per_base} ₽/{best.base_unit}" if best and best.per_base else "—",
        ])
    writer.writerow([])
    writer.writerow(["Сравнение вариантов закупки"])
    writer.writerow(["Вариант", "Магазины", "Товары, ₽", "Доставка, ₽", "Итого, ₽", "Заказов"])
    for plan in (result.one_store, result.best_prices, result.optimal):
        if plan is None:
            continue
        writer.writerow([
            plan.title, ", ".join(plan.stores), plan.goods_total, plan.delivery_total, plan.total, plan.orders
        ])
    return response


@login_required
def estimate_detail(request, pk):
    lst = get_object_or_404(ShoppingList, pk=pk, user=request.user, is_archived=True)
    result = build_estimate(lst)
    return render(
        request,
        "estimate/detail.html",
        {
            "shopping_list": lst,
            "estimate": result,
            "plans": [p for p in (result.one_store, result.best_prices, result.optimal) if p is not None],
        },
    )


def _export_list(request, pk=None) -> ShoppingList:
    """Return the active list (no pk) or an archived snapshot owned by the user."""
    if pk is None:
        return _active(request.user)
    return get_object_or_404(ShoppingList, pk=pk, user=request.user, is_archived=True)


@login_required
def estimate_csv(request, pk=None):
    lst = _export_list(request, pk)
    return _csv_response(lst)


@login_required
def estimate_pdf(request, pk=None):
    lst = _export_list(request, pk)
    filename = f"estimate-{lst.pk}.pdf" if lst.is_archived else "estimate.pdf"
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write(render_estimate_pdf(lst))
    return response
