from django.db import models


class ScrapingLog(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running", "Выполняется"
        SUCCESS = "success", "Успешно"
        PARTIAL = "partial", "С ошибками"
        FAILED = "failed", "Ошибка"

    store = models.ForeignKey(
        "catalog.Store",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scraping_logs",
        verbose_name="магазин",
    )
    parser_key = models.CharField("парсер", max_length=50)
    status = models.CharField(
        "статус", max_length=10, choices=Status.choices, default=Status.RUNNING
    )
    started_at = models.DateTimeField("начало", auto_now_add=True)
    finished_at = models.DateTimeField("окончание", null=True, blank=True)
    items_found = models.PositiveIntegerField("найдено", default=0)
    items_saved = models.PositiveIntegerField("сохранено", default=0)
    errors_count = models.PositiveIntegerField("ошибок", default=0)
    message = models.TextField("сообщение", blank=True)

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "запуск парсинга"
        verbose_name_plural = "журнал парсинга"

    def __str__(self):
        return f"{self.parser_key} [{self.get_status_display()}] {self.started_at:%Y-%m-%d %H:%M}"

    @property
    def duration(self):
        if self.finished_at:
            return self.finished_at - self.started_at
        return None
