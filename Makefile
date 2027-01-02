# The binary that the integration tests run. Built from this checkout by default.
BMAP ?= bmap-dev

.PHONY: up down test test-integration test-lab embed bmap-dev bmap-tools

up: ## Start the real services of compose.yaml and wait until they answer
	docker compose up -d --wait

down:
	docker compose down -v

test: ## Everything to run before a push. Without Docker: it skips the cases of the lab
	scripts/verify.sh

# The lab is a Linux container, so it can only run a Linux binary.
ifeq ($(shell uname -s),Linux)
test-integration: test-lab
endif
test-integration: $(BMAP) bmap-tools ## Needs `make up`
	./bmap-tools cases "$(abspath $(BMAP))" --integration

test-lab: $(BMAP) bmap-tools ## The literal cases in a closed network. BMAP must be inside this directory
	docker compose build lab
	docker compose run --rm -T lab "$(BMAP)"

embed: bmap-tools ## Write src/generated.blood from the contract files
	./bmap-tools embed

bmap-tools: ## The gate and the test runner
	scripts/build-tools.sh

bmap-dev:
	blood build -o $@
