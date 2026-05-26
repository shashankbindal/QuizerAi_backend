.PHONY: dev down logs shell migrate seed help

help:           ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?##' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

dev:            ## Build images and start all services (API, db, Redis, Celery)
	docker-compose up --build

down:           ## Stop and remove containers (keeps postgres volume)
	docker-compose down

down-v:         ## Stop and remove containers AND wipe the postgres volume
	docker-compose down -v

logs:           ## Tail API container logs
	docker-compose logs -f api

logs-worker:    ## Tail Celery worker logs
	docker-compose logs -f celery_worker

shell:          ## Open a bash shell in the running API container
	docker-compose exec api bash

migrate:        ## Run Alembic migrations inside the API container
	docker-compose exec api alembic upgrade head

seed:           ## Re-seed the global admin account
	docker-compose exec api python -c "from app.main import seed_global_admin; seed_global_admin()"
