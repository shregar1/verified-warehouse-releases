PYTHON ?= uv run --locked python

.PHONY: simulation
simulation:
	$(PYTHON) -m scripts.simulation

.PHONY: adversarial
adversarial:
	$(PYTHON) -m scripts.adversarial
