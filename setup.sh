#!/bin/bash

set -euo pipefail

# Setup helpers for a consistent local environment

# Activate virtualenv (create if missing)
activate_venv() {
  # Create venv if it does not exist
  if [ ! -d "venv" ]; then
    python3 -m venv venv
  fi
  # shellcheck disable=SC1091
  source venv/bin/activate
  python -m pip install --upgrade pip
}

# Install project requirements (prod/dev/test)
install_requirements() {
  if [ -f requirements.txt ]; then
    python -m pip install -r requirements.txt
  fi
  if [ -f requirements-dev.txt ]; then
    python -m pip install -r requirements-dev.txt
  fi
  if [ -f requirements-test.txt ]; then
    python -m pip install -r requirements-test.txt
  fi
}

# Setup and run pre-commit hooks if available
run_precommit() {
  if command -v pre-commit >/dev/null 2>&1; then
    pre-commit install
    # Do not fail the whole script on hook errors during initial setup
    pre-commit run --all-files || true
  fi
}

# Run tests if pytest is available
run_tests() {
  if command -v pytest >/dev/null 2>&1; then
    pytest -q
  else
    echo "pytest not installed; skipping tests."
  fi
}

case "${1:-all}" in
  all)
    activate_venv
    install_requirements
    run_precommit
    run_tests
    ;;
  deps)
    activate_venv
    install_requirements
    ;;
  test)
    activate_venv
    run_tests
    ;;
  *)
    echo "Usage: $0 [all|deps|test]"
    exit 1
    ;;
esac
