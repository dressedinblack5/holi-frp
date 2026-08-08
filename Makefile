# holi-frp — quality gates & dev helpers
# -----------------------------------------------------------------------------
#   make test       lint + format-check + full pytest suite (default)
#   make lint       ruff check
#   make format     ruff format (in place)
#   make format-check
#   make smoke      headless GUI import/smoke + CLI --help
#   make all        test + smoke
#   make clean      remove __pycache__ and .pytest_cache
#   make module-zip build selinux-permissive.zip (Magisk module)
# -----------------------------------------------------------------------------

.PHONY: test lint format format-check smoke all clean module-zip

# Colors
ifneq (,$(filter $(TERM),dumb linux))
  RED     :=
  GREEN   :=
  YELLOW  :=
  BLUE    :=
  BOLD    :=
  RESET   :=
else
  RED     := \033[31m
  GREEN   := \033[32m
  YELLOW  := \033[33m
  BLUE    := \033[34m
  BOLD    := \033[1m
  RESET   := \033[0m
endif

# Configurable paths
PKG      := holifrp
TESTDIR  := tests
PY       := python
PYTEST   := pytest
RUFF     := ruff

# Default target
test: lint format-check
	@printf "$(BLUE)$(BOLD)▶$(RESET) Running pytest...\n"
	$(PYTEST) $(TESTDIR) -q

lint:
	@printf "$(BLUE)$(BOLD)▶$(RESET) Linting with ruff...\n"
	$(RUFF) check $(PKG)/ $(TESTDIR)/

format:
	@printf "$(BLUE)$(BOLD)▶$(RESET) Formatting with ruff...\n"
	$(RUFF) format $(PKG)/ $(TESTDIR)/

format-check:
	@printf "$(BLUE)$(BOLD)▶$(RESET) Checking format...\n"
	$(RUFF) format --check $(PKG)/ $(TESTDIR)/

smoke:
	@printf "$(BLUE)$(BOLD)▶$(RESET) Import check...\n"
	$(PY) -c "from $(PKG) import gui, cli, wizard, device, firmware, portal, registry"
	@printf "$(BLUE)$(BOLD)▶$(RESET) Headless GUI build...\n"
	QT_QPA_PLATFORM=offscreen $(PY) -c "from $(PKG) import gui as g; app=g.build_app(); w=g.MainWindow(); w.close()"
	@printf "$(BLUE)$(BOLD)▶$(RESET) CLI help...\n"
	$(PY) -m $(PKG).cli start --help >/dev/null
	@printf "$(GREEN)$(BOLD)✓$(RESET) Smoke test passed\n"

all: test smoke

clean:
	@printf "$(YELLOW)$(BOLD)▶$(RESET) Cleaning caches...\n"
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf .coverage htmlcov 2>/dev/null || true
	@printf "$(GREEN)$(BOLD)✓$(RESET) Clean done\n"

# Magisk SELinux-permissive module zip (module.prop at zip root)
MODULE_DIR := selinux-permissive
MODULE_ZIP := selinux-permissive.zip

module-zip:
	@printf "$(BLUE)$(BOLD)▶$(RESET) Building $(MODULE_ZIP)...\n"
	command -v zip >/dev/null 2>&1 || { printf "$(RED)zip not found$(RESET)\n"; exit 1; }
	cd "$(MODULE_DIR)" && zip -q -r "../$(MODULE_ZIP)" . -x README.md -x '.*'
	@printf "$(GREEN)$(BOLD)✓$(RESET) $(MODULE_ZIP) ready (module.prop at zip root)\n"

# Help target
help:
	@printf "$(BOLD)holi-frp Makefile$(RESET)\n\n"
	@printf "  $(GREEN)test$(RESET)        lint + format-check + pytest (default)\n"
	@printf "  $(GREEN)lint$(RESET)        ruff check\n"
	@printf "  $(GREEN)format$(RESET)      ruff format (in place)\n"
	@printf "  $(GREEN)format-check$(RESET)  ruff format --check\n"
	@printf "  $(GREEN)smoke$(RESET)       headless GUI + CLI smoke test\n"
	@printf "  $(GREEN)all$(RESET)         test + smoke\n"
	@printf "  $(GREEN)clean$(RESET)       remove __pycache__ / .pytest_cache\n"
	@printf "  $(GREEN)module-zip$(RESET)  build selinux-permissive.zip (Magisk module)\n"
	@printf "  $(GREEN)help$(RESET)        this message\n"
