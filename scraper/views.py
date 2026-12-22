from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import runner, schedule
from .link import KNOWN_STORES, LinkError, validate
from .models import ScrapingLog
from .parsers import REGISTRY


@staff_member_required
def logs(request):
    return render(
        request,
        "scraper/logs.html",
        {
            "logs": ScrapingLog.objects.select_related("store", "result_product")[:50],
            "known_stores": [s.name for s in KNOWN_STORES.values()],
            "parsers": REGISTRY.keys(),
            "running": runner.is_running(),
            "schedule": schedule.describe(),
            "next_run": schedule.next_run(),
        },
    )


@staff_member_required
@require_POST
def run(request):
    keys = request.POST.getlist("parser") or None
    if runner.start_in_background(keys):
        messages.success(request, "Сбор данных запущен в фоне. Обновите страницу через минуту.")
    else:
        messages.warning(request, "Сбор данных уже выполняется")
    return redirect("scraper:logs")


@staff_member_required
@require_POST
def run_link(request):
    """Scrape a pasted link: a category of a known store or any product page."""
    url = request.POST.get("url", "")
    try:
        target = validate(url)
    except LinkError as exc:
        messages.error(request, f"Не получится собрать: {exc}")
        return redirect("scraper:logs")
    if runner.start_link_in_background(target):
        messages.success(
            request,
            f"Собираю {target.kind_display} — {target.store_name}. Результат появится в журнале через несколько секунд.",
        )
    else:
        messages.warning(request, "Сейчас уже идёт сбор данных, попробуйте через минуту")
    return redirect("scraper:logs")
