# Архитектура

```mermaid
flowchart LR
    U[Пользователь] -->|HTTP| V[Django views + templates]
    V --> C[(PostgreSQL)]
    V --> A[analytics: pandas / numpy<br/>matplotlib / seaborn]
    A --> C
    ADM[Admin] -->|run| R[scraper.runner<br/>фоновый поток]
    CMD[manage.py run_scrapers] --> R
    R --> P1[BeautifulSoup parser]
    R --> P2[Scrapy spider<br/>подпроцесс]
    R --> P3[Selenium parser]
    P1 & P2 & P3 -->|ParsedOffer| S[scraper.services<br/>валидация, сопоставление]
    S -->|transaction| C
    R -->|ScrapingLog| C
```

Поток данных: парсер → `ParsedOffer` (единый формат) → `services.save_offer()`
(поиск товара по `match_key` = нормализованное название + производитель + фасовка,
создание/обновление `StoreProduct`, запись `PriceHistory` только при изменении цены) → БД.

Сбой одного источника фиксируется в `ScrapingLog` и не останавливает остальные.

## Схема БД

```mermaid
erDiagram
    User ||--o{ Favorite : has
    Product ||--o{ Favorite : "in"
    Category ||--o{ Product : contains
    Product ||--o{ StoreProduct : "offered as"
    Store ||--o{ StoreProduct : sells
    StoreProduct ||--o{ PriceHistory : tracks
    Store ||--o{ ScrapingLog : logs

    Category {
        bigint id PK
        varchar name UK
        varchar slug UK
        text description
    }
    Product {
        bigint id PK
        varchar name
        bigint category_id FK
        varchar manufacturer
        varchar unit
        json specifications
        varchar match_key UK
        bool is_verified
    }
    Store {
        bigint id PK
        varchar name UK
        varchar website
        varchar parser_key
        bool is_active
    }
    StoreProduct {
        bigint id PK
        bigint product_id FK
        bigint store_id FK
        varchar url
        decimal current_price
        bool in_stock
        timestamp last_updated
    }
    PriceHistory {
        bigint id PK
        bigint store_product_id FK
        decimal price
        timestamp recorded_at
    }
    Favorite {
        bigint id PK
        int user_id FK
        bigint product_id FK
        timestamp created_at
    }
    ScrapingLog {
        bigint id PK
        bigint store_id FK
        varchar parser_key
        varchar status
        timestamp started_at
        timestamp finished_at
        int items_found
        int items_saved
        int errors_count
        text message
    }
```

Ограничения:
* цены — `DecimalField(12, 2)`, валюта RUB, `CHECK price > 0`;
* `UNIQUE(store, url)` для `StoreProduct`, `UNIQUE(user, product)` для `Favorite`;
* `Product.match_key` уникален — один товар на сочетание название/производитель/фасовка,
  поэтому разные фасовки не сравниваются напрямую;
* категории по умолчанию создаются data-миграцией `catalog/0002_default_categories`.
