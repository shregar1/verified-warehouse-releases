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

check: check-imports test simulation

.PHONY: check-imports sort-imports
check-imports:
	$(PYTHON) scripts/check_imports.py

sort-imports:
	$(PYTHON) scripts/check_imports.py --fix
