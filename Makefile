# The binary that the integration tests run. Built from this checkout by default.
BMAP ?= bmap-dev

.PHONY: up down test test-integration bmap-dev

up: ## Start the real services of compose.yaml and wait until they answer
	docker compose up -d --wait

down:
	docker compose down -v

test: ## Everything to run before a push
	scripts/verify.sh

test-integration: $(BMAP) ## Needs `make up`
	python3 scripts/run_cases.py --integration "$(abspath $(BMAP))"

bmap-dev:
	blood build -o $@
