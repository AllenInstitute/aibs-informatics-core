.DEFAULT_GOAL := help

PACKAGE_DIR := $(shell dirname $(realpath $(firstword $(MAKEFILE_LIST))))
VENV := .venv
VENV_BIN := $(VENV)/bin
PYTHON := $(VENV_BIN)/python3
PIP := $(VENV_BIN)/pip
INSTALL_STAMP := $(VENV)/.install.stamp
UPDATE_STAMP := $(VENV)/.update.stamp
DEVELOPER_MODE := 1
COVERAGE_SERVER_PORT := 8000
COVERAGE_DIR := $(PACKAGE_DIR)/build/documentation/coverage/

# Versioned documentation (mike). DOCS_PUSH=true pushes $(DOCS_BRANCH) to $(DOCS_REMOTE);
# leave it unset to build the commit locally so you can inspect it before publishing.
DOCS_BRANCH := gh-pages
DOCS_REMOTE := origin
DOCS_PUSH ?= false
DOCS_VERSION ?=
# DOCS_LATEST=false deploys a release's docs without moving `latest` (an older-line patch).
DOCS_LATEST ?= true
MIKE_FLAGS := --branch $(DOCS_BRANCH) --remote $(DOCS_REMOTE)
MIKE_PUSH_FLAG := $(if $(filter true,$(DOCS_PUSH)),--push)
# `copy` aliases are plain directories, so they do not depend on the host resolving
# git symlinks (mike's default). Git de-duplicates the identical blobs, so the
# duplicated files cost almost nothing on the $(DOCS_BRANCH) branch.
MIKE_DEPLOY_FLAGS := $(MIKE_FLAGS) $(MIKE_PUSH_FLAG) --update-aliases --alias-type=copy

DEP_FILES := $(wildcard setup.*) $(wildcard requirements*.txt) $(wildcard pyproject.toml)


####################
##@ Helper Commands
####################

help:  ## Display this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m\033[0m\n"} /^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2 } /^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } ' $(MAKEFILE_LIST)

.PHONY: help

######################
##@ Cleaning Commands
######################


clean-venv:  ## Clean virtualenv
	rm -rf $(VENV)/

clean-install-stamp:
	rm -rf $(INSTALL_STAMP)

clean-build:  ## Clean build artifacts (egg/dist/build etc.) 
	rm -rf build/
	rm -rf dist/
	rm -rf .eggs/
	find . -name '*.egg-info' -exec rm -rf {} +
	find . -name '*.egg' -exec rm -f {} +

clean-pyc:  ## remove pyc/pyo files 
	find . -name '*.pyc' -exec rm -f {} +
	find . -name '*.pyo' -exec rm -f {} +
	find . -name '*~' -exec rm -f {} +
	find . -name '__pycache__' -exec rm -rf {} +

clean-test:  ## Remove test artifacts 
	rm -rf build/.tox/
	rm -rf build/.pytest_cache/

clean-docs:  ## Remove documentation artifacts
	rm -rf build/documentation/
	rm -rf .coverage

clean: clean-install-stamp clean-build clean-pyc clean-test clean-docs ## alias to clean-{build,pyc,test,docs}
obliterate: clean-venv clean  ## alias to clean, clean-venv

.PHONY: clean-venv clean-install-stamp clean-build clean-pyc clean-test clean obliterate


#########################
##@ Installation Commands
#########################

.uv: ## Check that uv is installed
	@uv -V || echo 'Please install uv: https://docs.astral.sh/uv/getting-started/installation/'


install: .uv  ## Installs package dependencies
	uv sync --frozen --all-extras


upgrade-lockfile: .uv  ## Upgrade lockfile to latest compatible versions (uv lock --upgrade)
	uv lock --upgrade


make install-release: .uv  ## Installs package dependencies
	uv sync --frozen --group release


link-packages: ## Link local packages to virtualenv  
	@parent_dir=$$(dirname $$(pwd)); \
	local_packages=$$(ls $$parent_dir); \
	dependencies=$$(uv pip list --format freeze --exclude-editable | awk -F '==' '{print $$1}');\
	for local_package in $$local_packages; do \
		for dependency in $$dependencies; do \
			if [ $$local_package == $$dependency ]; then \
				echo "Reinstalling $$local_package dependency to local override"; \
				uv pip install -e $$parent_dir/$$local_package; \
			fi \
		done; \
	done


unlink-packages: ## Unlink local packages from virtualenv
	@parent_dir=$$(dirname $$(pwd)); \
	this_package=$$(basename $$(pwd)); \
	local_packages=$$(ls $$parent_dir); \
	dependencies=$$(uv pip list --format freeze --editable | awk -F '==' '{print $$1}');\
	is_found=0; \
	for local_package in $$local_packages; do \
		for dependency in $$dependencies; do \
			if [ $$local_package == $$dependency ] && [ $$local_package != $$this_package ]; then \
				is_found=1; \
			fi; \
		done \
	done; \
	if [ $$is_found == 1 ]; then \
		echo "Found dependencies installed locally, reinstalling..."; \
		make install; \
	fi

.PHONY: .uv install install-release upgrade-lockfile link-packages unlink-packages

#######################
##@ Formatting Commands
#######################

lint-ruff: .uv ## Run ruff checker
	uv run ruff check

lint-mypy: .uv ## Run mypy
	uv run mypy ./ .github/scripts --config pyproject.toml

lint: lint-ruff lint-mypy  ## Run all lint targets (ruff, mypy)


format-ruff: .uv ## Run ruff formatter 
	uv run ruff check --fix
	uv run ruff format

format: format-ruff  ## Run all formatters (ruff) 

.PHONY: lint-ruff lint-mypy lint format-ruff format-mypy format

#####################
##@ Testing Commands
#####################

pytest: install  ## Run test (pytest)
	uv run pytest -vv --durations=10

test: pytest  ## Run Standard Tests

.PHONY: pytest test

#####################
##@ Inspect Commands
#####################

coverage-server: .uv ## Run coverage server
	$(PYTHON) -m http.server $(COVERAGE_SERVER_PORT) -d $(COVERAGE_DIR)

.PHONY: coverage-server

########################
##@ Documentation Commands
########################

docs-serve: .uv ## Serve MkDocs site locally (single version, from the working tree)
	uv run mkdocs serve --watch-theme

docs-build: .uv ## Build MkDocs site into build/documentation/site
	uv run mkdocs build --clean

docs-versions: .uv ## List the doc versions published on the $(DOCS_BRANCH) branch
	uv run mike list $(MIKE_FLAGS)

docs-serve-versions: .uv ## Serve all published doc versions locally, with the version selector
	uv run mike serve $(MIKE_FLAGS)

docs-deploy-dev: .uv ## Deploy working-tree docs as the `dev` version (DOCS_PUSH=true to push)
	uv run mike deploy $(MIKE_DEPLOY_FLAGS) dev

docs-deploy-release: .uv ## Deploy docs as DOCS_VERSION + `latest` alias (DOCS_LATEST=false skips the alias; DOCS_PUSH=true to push)
	@test -n "$(DOCS_VERSION)" || { echo "DOCS_VERSION is required, e.g. make docs-deploy-release DOCS_VERSION=1.1"; exit 1; }
ifeq ($(DOCS_LATEST),true)
	uv run mike deploy $(MIKE_DEPLOY_FLAGS) --title "$(DOCS_VERSION)" $(DOCS_VERSION) latest
	uv run mike set-default $(MIKE_FLAGS) $(MIKE_PUSH_FLAG) latest
else
	uv run mike deploy $(MIKE_DEPLOY_FLAGS) --title "$(DOCS_VERSION)" $(DOCS_VERSION)
endif

.PHONY: docs-serve docs-build docs-versions docs-serve-versions docs-deploy-dev docs-deploy-release

#####################
##@ Docker Commands
#####################

docker-build: ## Build docker image
	@docker build 									\
		--ssh default 								\
		--platform linux/amd64  					\
		--tag aibs-informatics-core:latest			\
		--file $(PACKAGE_DIR)/docker/Dockerfile		\
		$(PACKAGE_DIR)

.PHONY: docker-build

#####################
##@ Release Commands
#####################

dist: install-release ## Build source and wheel package
	uv build

reinstall: obliterate install ## Recreate environment and install

pre-build: obliterate ## Removes existing build environment
build: install ## Runs installation
post-build: lint test  ## Run linters and tests   
release: pre-build build post-build  ## Runs pre-build, build, post-build
run: release

.PHONY: dist reinstall pre-build build post-build release run

