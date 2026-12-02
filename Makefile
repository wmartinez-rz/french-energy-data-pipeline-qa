.PHONY: up down ingest dbt-run dbt-test dbt-freshness dbt-docs powerbi-views dashboard test lint

PYTHON ?= python
DBT ?= dbt
DAYS ?= 7

up:
	@test -f .env || cp .env.example .env
	docker compose up -d

down:
	docker compose down

ingest:
	$(PYTHON) -m ingest.main --days $(DAYS)

dbt-run:
	@test -f dbt_energy/profiles.yml || cp dbt_energy/profiles.yml.example dbt_energy/profiles.yml
	cd dbt_energy && $(DBT) run --profiles-dir .

dbt-test:
	@test -f dbt_energy/profiles.yml || cp dbt_energy/profiles.yml.example dbt_energy/profiles.yml
	cd dbt_energy && $(DBT) test --profiles-dir .

dbt-freshness:
	@test -f dbt_energy/profiles.yml || cp dbt_energy/profiles.yml.example dbt_energy/profiles.yml
	cd dbt_energy && $(DBT) source freshness --profiles-dir .

dbt-docs:
	@test -f dbt_energy/profiles.yml || cp dbt_energy/profiles.yml.example dbt_energy/profiles.yml
	cd dbt_energy && $(DBT) docs generate --profiles-dir . && $(DBT) docs serve --profiles-dir .

powerbi-views:
	docker compose exec -T postgis psql -U energy_user -d energy_fr < sql/powerbi_views.sql

dashboard:
	streamlit run app/dashboard.py

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check src tests app
