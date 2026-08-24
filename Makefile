COMPOSE ?= docker compose
BASE_URL ?= http://localhost:8000

DEV_TOOLS = ruff==0.8.4 black==24.10.0 mypy==1.14.0 pytest==8.3.4 pytest-asyncio==0.25.0
DEV_RUN = docker run --rm -u root -v "$(CURDIR)":/w:z -w /w -e PYTHONPATH=/w \
	-e EMBEDDING_PROVIDER=stub -e LLM_PROVIDER=stub -e STORAGE_DIR=/tmp/storage \
	-e MYPY_CACHE_DIR=/tmp/mypy -e RUFF_CACHE_DIR=/tmp/ruff -e PYTEST_ADDOPTS=-p\ no:cacheprovider \
	tender-rag:latest sh -c

.PHONY: up down logs ps rebuild seed eval eval-report check test lint fmt shell psql clean llm-up llm-pull

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

clean:
	$(COMPOSE) down -v

logs:
	$(COMPOSE) logs -f api worker

ps:
	$(COMPOSE) ps

rebuild:
	$(COMPOSE) build --no-cache

seed:
	curl -sS -X POST $(BASE_URL)/documents \
		-F "file=@data/samples/procurement_regulation.md;type=text/markdown" \
		-F "title=Регламент закупочной деятельности" | python3 -m json.tool

eval:
	$(COMPOSE) exec -T api python eval/run_eval.py --base-url http://localhost:8000

eval-report:
	$(COMPOSE) exec -T api python eval/run_eval.py --base-url http://localhost:8000 \
		--json-out /tmp/eval.json --markdown-out /tmp/eval.md

check:
	$(DEV_RUN) "pip install -q $(DEV_TOOLS) && ruff check app tests eval && black --check app tests eval && mypy app && pytest tests/unit -q"

test:
	$(DEV_RUN) "pip install -q pytest==8.3.4 pytest-asyncio==0.25.0 && pytest tests/unit -v"

lint:
	$(DEV_RUN) "pip install -q ruff==0.8.4 black==24.10.0 mypy==1.14.0 && ruff check app tests eval && black --check app tests eval && mypy app"

fmt:
	$(DEV_RUN) "pip install -q ruff==0.8.4 black==24.10.0 && black app tests eval && ruff check --fix app tests eval"

shell:
	$(COMPOSE) exec api bash

psql:
	$(COMPOSE) exec postgres psql -U rag -d rag

llm-up:
	$(COMPOSE) --profile llm up -d ollama

llm-pull:
	$(COMPOSE) exec ollama ollama pull qwen2.5:7b-instruct
