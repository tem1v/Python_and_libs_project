from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import runner, schedule
from .models import ScrapingLog
from .parsers import REGISTRY


@staff_member_required
def logs(request):
    return render(
        request,
        "scraper/logs.html",
        {
            "logs": ScrapingLog.objects.select_related("store")[:50],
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
