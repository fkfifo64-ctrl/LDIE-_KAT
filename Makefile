# ILDE — Makefile
.PHONY: up down logs test lint psql shell

up: ## تشغيل جميع الخدمات
	docker compose up -d

down: ## إيقاف جميع الخدمات
	docker compose down

logs: ## عرض السجلات
	docker compose logs -f

psql: ## الاتصال بقاعدة البيانات
	docker compose exec postgres psql -U ilde -d ilde

test: ## تشغيل الاختبارات
	python -m pytest tests/ -v

lint: ## فحص الكود
	python -m flake8 services/ || true

shell: ## دخول حاوية المحور
	docker compose exec orchestrator bash
