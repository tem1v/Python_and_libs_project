.PHONY: venv install run migrate test seed scrape up down logs backup restore health

venv:
	python3 -m venv venv

install:
	pip install -r requirements.txt

run:
	python manage.py runserver

migrate:
	python manage.py migrate

test:
	python -m pytest

seed:
	python manage.py seed_demo

scrape:
	python manage.py run_scrapers

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f web

backup:
	scripts/backup.sh

restore:
	scripts/restore.sh $(FILE)

health:
	curl -s http://localhost:$${WEB_PORT:-8000}/healthz/ | python3 -m json.tool
