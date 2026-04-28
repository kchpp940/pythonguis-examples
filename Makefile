.PHONY: help validate lint check

help:
	@echo "Available targets:"
	@echo "  validate  - Run browser_tabbed quality validation"
	@echo "  lint      - Run basic syntax checks on Python files"
	@echo "  check     - Run all validation and linting checks"

validate:
	python3 scripts/validate_browser_tabbed.py

lint:
	python3 -m py_compile pyqt6/demos/browser_tabbed/main.py
	python3 -m py_compile pyside6/demos/browser_tabbed/main.py
	python3 -m py_compile scripts/validate_browser_tabbed.py

check: lint validate
