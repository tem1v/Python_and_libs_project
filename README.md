# BuildPrice Monitor

Веб-сервис мониторинга и сравнения цен на строительные материалы в интернет-магазинах РФ.
Итоговый проект № 2 по дисциплине «Язык Python и его библиотеки».

**Стек:** Python 3.11+ · Django 4.2 · PostgreSQL (prod) / SQLite (dev) · BeautifulSoup4, Scrapy, Selenium ·
pandas, NumPy · Matplotlib, Seaborn · pytest, pytest-django, unittest · Docker, docker-compose · Bootstrap 5.

## Быстрый старт (Docker)

```bash
cp .env.example .env          # при необходимости поменять пароли и порты
docker compose up -d --build  # web + PostgreSQL + scheduler
```

Откройте http://localhost:8000. При старте контейнер применяет миграции, создаёт суперпользователя
из `DJANGO_SUPERUSER_*` и (если `SEED_DEMO=1`) загружает демо-данные.

Админка: http://localhost:8000/admin/ (по умолчанию `admin` / `admin` из `.env.example`).

## Локальный запуск (venv)

```bash
python3 -m venv venv
source venv/bin/activate         # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # DATABASE_URL пустой → SQLite
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo       # демо-магазины + синтетическая история цен
python manage.py runserver
```

Для PostgreSQL укажите в `.env`:
`DATABASE_URL=postgres://buildprice:buildprice@localhost:5432/buildprice`
(можно поднять только БД: `docker compose up -d db`).

## Тесты

```bash
python -m pytest                     # все тесты (pytest + pytest-django)
python -m pytest -m "not slow"       # без запуска Scrapy-подпроцесса
python -m unittest tests.test_units  # unittest-тесты
```

CI (GitHub Actions) прогоняет тесты на PostgreSQL и smoke-тест `docker compose` на каждый push/PR.

## Парсинг

```bash
python manage.py run_scrapers                       # все парсеры из SCRAPER_ENABLED_PARSERS
python manage.py run_scrapers --parser demo_bs4     # один парсер
```

Администратор также может запустить сбор со страницы **Парсинг** (`/scraper/logs/`) или
действием «Запустить парсинг» в админке магазинов. Сбор идёт в фоновом потоке, не блокируя HTTP-запрос.
Результаты и ошибки каждого запуска пишутся в `ScrapingLog`.

| Ключ | Инструмент | Источник |
|------|------------|----------|
| `demo_bs4` | requests + BeautifulSoup4 | `scraper/fixtures/demo_store_a.html` |
| `demo_scrapy` | Scrapy Spider (в подпроцессе) | `scraper/fixtures/demo_store_b.html` |
| `demo_selenium` | Selenium (headless Chrome) | `scraper/fixtures/demo_store_c.html` (JS-рендеринг) |
| `maxidom` | requests + BeautifulSoup4 | **реальный** сайт maxidom.ru, категории из `MAXIDOM_CATEGORIES` |
| `stroylandia` | Scrapy Spider (robots.txt соблюдается) | **реальный** сайт stroylandiya.ru, категории из `STROYLANDIA_CATEGORIES` |
| `mirkrasok` | requests + BeautifulSoup4 | **реальный** сайт mirkrasok.ru (краски, грунты, шпаклёвки), категории из `MIRKRASOK_CATEGORIES` |

Проверить на реальных сайтах: `python manage.py run_scrapers --parser maxidom --parser stroylandia`.

Демо-источники — сохранённые HTML-страницы вымышленных магазинов, чтобы сквозной сценарий и тесты
работали без интернета. **Реальные магазины** добавляются так:

1. Создать класс в `scraper/parsers/` (наследник `BaseParser`, `ScrapyParser` или `SeleniumParser`),
   указать `key`, `store_name`, `website`, `start_urls` и реализовать `parse()`.
2. Зарегистрировать его в `scraper/parsers/__init__.py` (`REGISTRY`).
3. Добавить ключ в `SCRAPER_ENABLED_PARSERS`.

Парсер возвращает только словари единого формата (ТЗ, п. 4.4) — валидацию, сопоставление товаров
и запись в БД выполняет `scraper/services.py`. Соблюдайте robots.txt и `SCRAPER_REQUEST_DELAY`.

## Сбор по ссылке

На странице **«Сбор данных»** (`/scraper/logs/`, для админа) есть поле **«Собрать по ссылке»**:

| Что вставить | Что произойдёт |
|---|---|
| раздел Максидома или Стройландии, напр. `https://stroylandiya.ru/catalog/nalivnoi-pol/` | соберутся все товары раздела парсером этого магазина |
| страницу товара Максидома или Стройландии | товар добавится / обновится цена |
| страницу товара **любого другого магазина** | универсальный парсер прочитает разметку schema.org (JSON-LD, microdata, OpenGraph) — название, цену, бренд; магазин создастся по домену |

* Перед сбором проверяется **robots.txt** сайта; запрещённые страницы (поиск, фильтры) не собираются, админ видит понятную ошибку.
* В журнале видна исходная ссылка и кнопка **«Открыть товар»**.
* Если магазин подставляет цену JavaScript'ом (например, после выбора города), в HTML её нет — в журнале будет сообщение «на странице нет данных о товаре».
* Из консоли: `python manage.py run_scrapers --url <ссылка>`.

## Автосбор по расписанию

`docker compose up` поднимает три контейнера: `db`, `web` и `scheduler`.
`scheduler` запускает все парсеры из `SCRAPER_ENABLED_PARSERS` каждый день в `SCRAPER_SCHEDULE`
(время по Москве, можно несколько: `SCRAPER_SCHEDULE=03:00,15:00`; пусто — выключено).

```bash
docker compose logs -f scheduler                              # когда следующий запуск и результаты
docker compose exec scheduler python manage.py run_scheduler --once   # прогнать прямо сейчас
```

* Одновременно идёт только один сбор: блокировка через БД, работает между контейнерами
  (ручной запуск из админки во время автосбора будет отклонён, и наоборот).
* В журнале парсинга видно, кто запустил: админ, расписание или команда.
* Временные сетевые ошибки (таймаут, 429, 5xx) повторяются 3 раза с паузой.
* Без Docker: `python manage.py run_scheduler` в отдельном терминале.

## Сравнение товаров из разных магазинов

Магазины называют один товар по-разному («пол наливной FORMAN 33 морозостойкий 20 кг» и
«Наливной пол FORMAN серый 33 20 кг»), поэтому на карточке товара есть блок
**«Похожие товары в других магазинах»**: подбор по словам названия, бренду/модели (латиница и номера
должны совпадать) и одинаковой фасовке. Пользователь сразу видит, где дешевле.

Администратор отмечает похожие товары и жмёт **«Это тот же товар — объединить»** (или действие
«Объединить выбранные товары» в админке): предложения и история цен переносятся в один товар,
дальше он сравнивается между магазинами, а следующие сборы обновляют уже объединённую карточку.

## Уведомления о снижении цены

* При добавлении в избранное запоминается цена; на странице «Избранное» видно изменение (↓ / ↑).
* После каждого автосбора пользователям уходит одно письмо со списком подешевевших товаров
  (порог — `PRICE_DROP_THRESHOLD`, %). Вручную: `python manage.py notify_price_drops`.
* Без `EMAIL_HOST` письма печатаются в лог контейнера `scheduler`; для реальной отправки задайте SMTP в `.env`.

## Смета закупки

В разделе **«Смета»** (`/estimate/`) пользователь собирает список материалов с количеством
(кнопка «В смету» в каталоге, карточке товара и строке сравнения) и сравнивает три стратегии закупки:

1. **Всё в одном магазине** — минимум заказов;
2. **По лучшим ценам** — самая дешёвая позиция независимо от числа магазинов;
3. **Оптимально с доставкой** — точный перебор подмножеств магазинов по сумме товаров + доставки
   (с учётом порога бесплатной доставки `free_delivery_from`).

На странице показываются экономия в рублях и процентах, цена за базовую единицу (кг, л, м²),
разбивка по магазинам со ссылками на товары, предупреждения о товарах без предложений/не в наличии.
Доступны «Скачать CSV», «Скачать PDF», закрепление конкретного магазина для позиции и сохранение
снимка сметы в архив (раздел «Сохранённые сметы» в профиле). Для архивной сметы тоже есть
свои «Скачать CSV» (`/estimate/csv/<id>/`) и «Скачать PDF» (`/estimate/pdf/<id>/`); CSV содержит
снимок итога и экономии на момент сохранения. PDF формируется на сервере (`estimate/pdf.py`,
A4 альбомная, перенос строк по колонкам, без горизонтальной прокрутки).

Тарифы доставки задаёт администратор в админке у магазина: `delivery_cost`, `free_delivery_from`,
`delivery_days`. Расчёт в `estimate/services.py` использует только `Decimal` и `catalog/units.py`,
поэтому не сравнивает напрямую несовместимые фасовки (кг против л).

## Эксплуатация: мониторинг и резервные копии

**Состояние сервиса** — `GET /healthz/` (JSON, 200 / 503): БД доступна, миграции применены,
последний сбор данных и следующий автосбор. Его используют healthcheck в docker-compose, Render и CI.

```bash
make health                 # или: curl http://localhost:8000/healthz/
```

**Резервная копия PostgreSQL** (сжатый `pg_dump`, хранятся последние 14 копий в `backups/`, папка в `.gitignore`):

```bash
make backup                                   # scripts/backup.sh
make restore                                  # самая свежая копия, с подтверждением
make restore FILE=backups/buildprice_2026-12-23_13-01-02.sql.gz
```

При восстановлении контейнер `scheduler` останавливается, чтобы автосбор не писал в БД, затем применяются
миграции и `scheduler` запускается снова. Ежедневную копию можно поставить в cron хоста:
`0 4 * * * cd /path/to/project && scripts/backup.sh`.

## Структура

```
config/      настройки Django (через переменные окружения)
accounts/    регистрация, вход, личный кабинет; роли User / Admin (is_staff)
catalog/     Category, Product, Store, StoreProduct, PriceHistory; каталог, карточка, сравнение
scraper/     парсеры, Scrapy-проект, сервисный слой сохранения, ScrapingLog, команды
analytics/   расчёты pandas/NumPy, графики Matplotlib/Seaborn
favorites/   избранное пользователя
estimate/    смета закупки: ShoppingList, ShoppingListItem, расчёт стратегий, CSV и PDF
templates/   минимальные Django-шаблоны на Bootstrap 5
tests/       pytest + unittest
docs/        ТЗ, архитектура, схема БД
```

Подробнее — архитектура, сценарии использования, диаграммы и скриншоты: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Деплой

### Сервер с Docker (DigitalOcean, любой VPS)

```bash
# на сервере (Ubuntu 24.04)
apt-get update && apt-get install -y docker.io docker-compose-v2 git
git clone https://github.com/tem1v/Python_and_libs_project.git buildprice && cd buildprice
cp .env.example .env   # задать DJANGO_SECRET_KEY, пароли, DJANGO_ALLOWED_HOSTS, SITE_DOMAIN, SEED_DEMO=0
docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build
```

`deploy/docker-compose.prod.yml` добавляет **Caddy** с автоматическим HTTPS (Let's Encrypt) для `SITE_DOMAIN`;
снаружи открыты только 80/443, приложение и PostgreSQL слушают localhost, `DEBUG=0`, secure cookies.
Без своего домена подойдёт `<ip-через-дефисы>.sslip.io`.

**Проверка ограничений платформы (ТЗ, п. 10).** С зарубежного сервера (DigitalOcean, Франкфурт) Максидом и
Мир Красок открываются, а Стройландия отвечает 503 «доступ ограничен владельцем» — её данные переносятся
с локального сбора (`make backup` → `scripts/restore.sh` на сервере), автосбор там идёт по `maxidom,mirkrasok`.

### Render / PythonAnywhere

* **Render** — `render.yaml` (Blueprint: web-сервис из Dockerfile + PostgreSQL).
* **PythonAnywhere** — без Docker и (на бесплатном тарифе) без доступа к сайтам магазинов и PostgreSQL:
  `pip install -r requirements.txt`, WSGI на `config.wsgi`, SQLite, данные — снимком.

## Git

Ветки: `main` — стабильная версия, `frontend`, `infrastructure`, `scraping` — работа участников.
Изменения вливаются в `main` через Pull Request. Секреты (`.env`) в репозиторий не коммитятся.
