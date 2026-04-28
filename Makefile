# Makefile for browser_tabbed demos testing
#
# Targets:
#   test          - Run all tests (pytest + syntax checks)
#   test-fast     - Run pytest tests only
#   syntax        - Run syntax checks only
#   lint          - Run additional linting (if available)
#   help          - Show this help

.PHONY: test test-fast syntax lint help

PROJECT_ROOT := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))

help:
	@echo "Browser Tabbed Demo Test Suite"
	@echo ""
	@echo "Targets:"
	@echo "  test          - Run all tests (pytest + syntax checks)"
	@echo "  test-fast     - Run pytest tests only"
	@echo "  syntax        - Run syntax checks only"
	@echo "  lint          - Run additional linting (if available)"
	@echo ""

test:
	@echo "Running full test suite..."
	cd $(PROJECT_ROOT) && python tests/run_tests.py

test-fast:
	@echo "Running pytest tests only..."
	cd $(PROJECT_ROOT) && python -m pytest tests/test_browser_tabbed.py -v

syntax:
	@echo "Running syntax checks only..."
	cd $(PROJECT_ROOT) && python tests/run_tests.py --syntax-only

lint:
	@echo "Running additional linting..."
	@which pycodestyle >/dev/null 2>&1 && pycodestyle pyqt6/demos/browser_tabbed/main.py pyside6/demos/browser_tabbed/main.py || echo "pycodestyle not installed, skipping"
	@which flake8 >/dev/null 2>&1 && flake8 pyqt6/demos/browser_tabbed/main.py pyside6/demos/browser_tabbed/main.py || echo "flake8 not installed, skipping"

# Quick alias for test
check: test
