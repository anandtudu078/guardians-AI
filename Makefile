# Optional convenience wrapper. `make` is not installed by default on Windows,
# so the source of truth is `python scripts/dev.py <task>`.

PYTHON ?= python
TASKS := doctor dev test test-pg lint format typecheck build check

.PHONY: help $(TASKS)

help:
	@echo "Guardians AI — run 'python scripts/dev.py help' for all tasks"
	@echo "  make doctor | dev | test | test-pg | lint | format | check | build"

$(TASKS):
	$(PYTHON) scripts/dev.py $@
