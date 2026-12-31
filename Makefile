PYTHON ?= uv run --locked python

.PHONY: simulation
simulation:
	$(PYTHON) -m scripts.simulation

.PHONY: adversarial
adversarial: check-imports
	$(PYTHON) -m scripts.adversarial

.PHONY: swagger-assets swagger
swagger-assets:
	npm install --prefix "$$HOME/Library/Application Support/Alpha/swagger" --ignore-scripts --no-audit --no-fund swagger-ui-dist@5.36.0

swagger:
	$(PYTHON) -m scripts.swagger

.PHONY: install run test simulate check
install:
	uv sync --locked

run:
	$(PYTHON) main.py

test:
	$(PYTHON) -m unittest -v

simulate: simulation

check: check-imports check-docstrings test simulation

.PHONY: check-imports sort-imports
check-imports:
	$(PYTHON) scripts/check_imports.py

sort-imports:
	$(PYTHON) scripts/check_imports.py --fix

.PHONY: coverage
coverage:
	$(PYTHON) -m coverage erase
	$(PYTHON) -m coverage run -m unittest
	$(PYTHON) -m coverage run -m unittest scripts.stress
	$(PYTHON) -m coverage report --show-missing --skip-covered

.PHONY: check-docstrings
check-docstrings:
	$(PYTHON) -m scripts.check_docstrings

.PHONY: wrk
wrk:
	$(PYTHON) -m utilities.wrk $(WRK_ARGS)

.PHONY: wrk-stress
wrk-stress:
	$(PYTHON) -m utilities.wrk --mode overload -c 1 32 64 65 100 256 512 1024 2048 -t 8 -d 30 $(WRK_ARGS)

WRK_ENCODINGS ?= identity gzip br zstd
.PHONY: wrk-compression wrk-sustained wrk-spike wrk-soak
wrk-compression:
	$(PYTHON) -m utilities.wrk --mode normal --encoding $(WRK_ENCODINGS) -c 8 -t 4 -d 5 $(WRK_ARGS)

wrk-sustained:
	$(PYTHON) -m utilities.wrk --mode normal -c 16 -t 4 -d 60 $(WRK_ARGS)

wrk-spike:
	$(PYTHON) -m utilities.wrk --mode spike -c 4 256 4 -t 4 -d 5 $(WRK_ARGS)

wrk-soak:
	$(PYTHON) -m utilities.wrk --mode normal --reuse-worker -c 12 12 12 12 12 -t 4 -d 120 $(WRK_ARGS)
