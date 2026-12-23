"""/healthz/ — machine-readable status for Docker healthcheck, Render and monitoring.

200 when the app and the database work, 503 otherwise. Also reports pending
migrations and when data was last scraped, so an admin can spot problems fast.
"""
from django.db import DatabaseError, connection
from django.db.migrations.executor import MigrationExecutor
from django.http import JsonResponse
from django.utils import timezone


def healthz(request):
    data = {"status": "ok", "database": "ok", "time": timezone.now().isoformat(timespec="seconds")}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        data["migrations"] = "pending" if pending else "ok"

        from scraper import schedule
        from scraper.models import ScrapingLog

        last = ScrapingLog.objects.exclude(finished_at=None).order_by("-finished_at").first()
        data["last_scrape"] = (
            {
                "parser": last.parser_key,
                "status": last.status,
                "finished_at": last.finished_at.isoformat(timespec="seconds"),
            }
            if last
            else None
        )
        nxt = schedule.next_run()
        data["next_scheduled_scrape"] = nxt.isoformat(timespec="minutes") if nxt else None
    except DatabaseError as exc:
        data.update(status="error", database=f"unavailable: {exc.__class__.__name__}")
        return JsonResponse(data, status=503)
    return JsonResponse(data, json_dumps_params={"ensure_ascii": False})
