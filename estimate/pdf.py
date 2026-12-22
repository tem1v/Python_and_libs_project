"""Server-side PDF for purchase estimates (A4 landscape, no HTML scrollbars).

Uses Matplotlib's PdfPages with DejaVu Sans (supports Cyrillic and ₽),
so no extra dependency or system font is needed.
"""
import io
import textwrap
from datetime import datetime

import matplotlib

matplotlib.use("Agg")

from matplotlib import font_manager, rc_context  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from .services import build_estimate, money  # noqa: E402

FONT = font_manager.FontProperties(family="DejaVu Sans")
FONT_BOLD = font_manager.FontProperties(family="DejaVu Sans", weight="bold")

HEADER_BG = "#e9eef5"
STRIPE_BG = "#f7f9fc"
INK = "#1f2937"
MUTED = "#6b7280"
GREEN = "#15803d"
RED = "#b91c1c"

PAGE_W, PAGE_H = 11.69, 8.27  # A4 landscape, inches
MARGIN = 0.025
BOTTOM = 0.065


def _fmt(value) -> str:
    return "" if value is None else str(value)


def _wrap(text: str, width: int, max_lines: int = 4) -> list[str]:
    text = _fmt(text).strip() or "—"
    lines = textwrap.wrap(text, width=width, break_long_words=True, break_on_hyphens=False)
    if not lines:
        return ["—"]
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
    return lines


class _Writer:
    def __init__(self, title: str, meta: str, created: str):
        self.title = title
        self.meta = meta
        self.created = created
        self.buf = io.BytesIO()
        self.pdf = PdfPages(self.buf)
        self.fig = None
        self.ax = None
        self.y = 0.94
        self.page = 0
        self._new_page()

    def _new_page(self):
        if self.fig is not None:
            self.pdf.savefig(self.fig)
            plt.close(self.fig)
        self.page += 1
        self.fig = plt.figure(figsize=(PAGE_W, PAGE_H), facecolor="white")
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_axis_off()
        self.ax.set_xlim(0, 1)
        self.ax.set_ylim(0, 1)
        self.y = 0.955

        heading = self.title if self.page == 1 else f"{self.title} (продолжение)"
        heading = _wrap(heading, 85, max_lines=1)[0]
        self.ax.text(MARGIN, self.y, heading, fontproperties=FONT_BOLD, fontsize=15,
                     color=INK, va="top", ha="left")
        self.y -= 0.032
        if self.page == 1 and self.meta:
            self.ax.text(MARGIN, self.y, self.meta, fontproperties=FONT, fontsize=9,
                         color=MUTED, va="top", ha="left")
            self.y -= 0.028
        self.ax.plot([MARGIN, 1 - MARGIN], [self.y, self.y], color="#cbd5e1", lw=0.8)
        self.y -= 0.022
        self.ax.text(MARGIN, 0.018, f"BuildPrice Monitor · сформировано {self.created}",
                     fontproperties=FONT, fontsize=7.5, color=MUTED, va="bottom", ha="left")
        self.ax.text(1 - MARGIN, 0.018, f"Страница {self.page}",
                     fontproperties=FONT, fontsize=7.5, color=MUTED, va="bottom", ha="right")

    def ensure(self, height: float):
        if self.y - height < BOTTOM:
            self._new_page()

    def section(self, title: str):
        self.ensure(0.045)
        self.y -= 0.008
        self.ax.text(MARGIN, self.y, title, fontproperties=FONT_BOLD, fontsize=11,
                     color=INK, va="top", ha="left")
        self.y -= 0.028

    def note(self, text: str, color: str = INK, bold: bool = False):
        lines = _wrap(text, 120)
        height = 0.018 * len(lines)
        self.ensure(height + 0.008)
        for line in lines:
            self.ax.text(MARGIN, self.y, line,
                         fontproperties=FONT_BOLD if bold else FONT,
                         fontsize=9, color=color, va="top", ha="left")
            self.y -= 0.018
        self.y -= 0.006

    def table(self, headers: list[str], rows: list[list[str]], widths: list[float],
              wraps: list[int], aligns: list[str] | None = None, font_size: float = 8.5):
        aligns = aligns or ["left"] * len(headers)
        # Normalize widths so the table always fits the printable area exactly.
        usable = 1 - 2 * MARGIN
        total_w = sum(widths)
        widths = [w * usable / total_w for w in widths]
        x_starts = []
        x = MARGIN
        for w in widths:
            x_starts.append(x)
            x += w

        def cell_x(i: int) -> float:
            return x_starts[i] + (widths[i] - 0.008 if aligns[i] == "right" else 0.004)

        header_lines = [_wrap(h, wraps[i], max_lines=2) for i, h in enumerate(headers)]
        header_h = 0.017 * max(len(l) for l in header_lines) + 0.010
        self.ensure(header_h + 0.03)
        self.ax.axhspan(self.y - header_h, self.y, color=HEADER_BG, zorder=0)
        for i, lines in enumerate(header_lines):
            self.ax.text(cell_x(i), self.y - 0.005, "\n".join(lines),
                         fontproperties=FONT_BOLD, fontsize=font_size, color=INK,
                         va="top", ha=aligns[i], linespacing=1.25, zorder=1)
        self.y -= header_h

        for idx, row in enumerate(rows):
            cell_lines = [_wrap(cell, wraps[i]) for i, cell in enumerate(row)]
            row_h = 0.015 * max(len(l) for l in cell_lines) + 0.008
            if self.y - row_h < BOTTOM:
                self._new_page()
                # repeat the table header on the new page
                self.ax.axhspan(self.y - header_h, self.y, color=HEADER_BG, zorder=0)
                for i, lines in enumerate(header_lines):
                    self.ax.text(cell_x(i), self.y - 0.005, "\n".join(lines),
                                 fontproperties=FONT_BOLD, fontsize=font_size, color=INK,
                                 va="top", ha=aligns[i], linespacing=1.25, zorder=1)
                self.y -= header_h
            if idx % 2 == 1:
                self.ax.axhspan(self.y - row_h, self.y, color=STRIPE_BG, zorder=0)
            for i, lines in enumerate(cell_lines):
                self.ax.text(cell_x(i), self.y - 0.004, "\n".join(lines),
                             fontproperties=FONT, fontsize=font_size, color=INK,
                             va="top", ha=aligns[i], linespacing=1.25, zorder=1)
            self.ax.plot([MARGIN, 1 - MARGIN], [self.y - row_h, self.y - row_h],
                         color="#e5e7eb", lw=0.4, zorder=2)
            self.y -= row_h
        self.y -= 0.010

    def finish(self) -> bytes:
        self.pdf.savefig(self.fig)
        plt.close(self.fig)
        self.pdf.close()
        return self.buf.getvalue()


def render_estimate_pdf(shopping_list) -> bytes:
    """Return a complete PDF document for the active or archived shopping list."""
    result = build_estimate(shopping_list)
    created = datetime.now().strftime("%d.%m.%Y %H:%M")
    title = f"Смета закупки — {shopping_list.name}"
    if shopping_list.is_archived:
        saved = shopping_list.saved_at.strftime("%d.%m.%Y %H:%M") if shopping_list.saved_at else "—"
        total = shopping_list.saved_total if shopping_list.saved_total is not None else "—"
        savings = shopping_list.saved_savings if shopping_list.saved_savings is not None else "—"
        meta = f"Сохранена: {saved}   |   Итог при сохранении: {total} ₽   |   Экономия: {savings} ₽"
    else:
        meta = f"Текущая смета   |   Сформирована: {created}"

    with rc_context({"font.family": "DejaVu Sans", "axes.unicode_minus": False}):
        w = _Writer(title, meta, created)

        if not result.rows:
            w.note("Смета пока пуста. Добавьте материалы из каталога.")
            return w.finish()

        w.section("Материалы")
        item_rows = []
        for row in result.rows:
            best = row.best
            per_base = (f"{best.per_base} ₽/{best.base_unit}"
                        if best and best.per_base is not None else "—")
            item_rows.append([
                row.product.name,
                row.unit or "—",
                str(row.quantity),
                best.store if best else "нет предложений",
                f"{best.unit_price} ₽" if best else "—",
                per_base,
                f"{best.total} ₽" if best else "—",
            ])
        w.table(
            ["Товар", "Фасовка", "Кол-во", "Магазин", "За упаковку", "За базовую ед.", "Сумма"],
            item_rows,
            widths=[0.275, 0.115, 0.075, 0.145, 0.115, 0.135, 0.115],
            wraps=[34, 15, 9, 18, 14, 16, 14],
            aligns=["left", "left", "right", "left", "right", "right", "right"],
        )

        plans = [p for p in (result.one_store, result.best_prices, result.optimal) if p is not None]
        if plans:
            w.section("Сравнение вариантов закупки (по текущим ценам)")
            plan_rows = [[
                p.title,
                ", ".join(p.stores),
                f"{p.goods_total} ₽",
                f"{p.delivery_total} ₽",
                f"{p.total} ₽",
                str(p.orders),
            ] for p in plans]
            w.table(
                ["Вариант", "Магазины", "Товары", "Доставка", "Итого", "Заказов"],
                plan_rows,
                widths=[0.23, 0.30, 0.11, 0.11, 0.12, 0.10],
                wraps=[28, 42, 13, 13, 14, 9],
                aligns=["left", "left", "right", "right", "right", "right"],
            )
            if result.savings > 0:
                pct = f" ({result.savings_pct}%)" if result.savings_pct is not None else ""
                w.note(f"Выгода по лучшим ценам: {result.savings} ₽{pct} по сравнению с закупкой в одном магазине",
                       color=GREEN, bold=True)

        if result.optimal:
            w.section("Разбивка оптимального варианта по магазинам")
            for store in result.optimal.stores:
                store_lines = [line for line in result.optimal.lines if line["choice"].store == store]
                lines = [
                    [line["row"].product.name, str(line["row"].quantity), f"{line['choice'].total} ₽"]
                    for line in store_lines
                ]
                subtotal = money(sum((line["choice"].total for line in store_lines), start=0))
                w.note(store, bold=True)
                w.table(
                    ["Товар", "Кол-во", "Сумма"],
                    lines + [["Итого по магазину", "", f"{subtotal} ₽"]],
                    widths=[0.60, 0.15, 0.21],
                    wraps=[80, 12, 18],
                    aligns=["left", "right", "right"],
                    font_size=8.0,
                )

        if result.warnings:
            w.section("Предупреждения")
            for warning in result.warnings:
                w.note(f"• {warning}", color=RED)

        return w.finish()
