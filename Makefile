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
