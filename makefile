# Define the package name, module name, environment name, and Python version
PACKAGE_NAME = JET3
MODULE_NAME = $(subst -,_,$(PACKAGE_NAME))
ENVIRONMENT_NAME = $(PACKAGE_NAME)
DOCKER_IMAGE_NAME = $(shell echo $(PACKAGE_NAME) | tr '[:upper:]' '[:lower:]')
PYTHON_VERSION = $(if $(PYTHON),$(PYTHON),3.13)

# Allow passing extra flags via command line: make <target> ARGS="-k test_name"
ARGS ?=
DOCKER_BUILD_FLAGS ?= --platform linux/amd64 $(ARGS)
DOCKER_RUN_FLAGS ?= --platform linux/amd64

# Include a Makefile.local to override things, if found
-include Makefile.local

.DEFAULT_GOAL := help

.PHONY: help clean test verify smoke-test smoke-test-cli docker-smoke-test \
        build wheel sdist twine-upload dist \
        install uninstall reinstall environment remove-environment \
        generate-input-dataset generate-output-dataset generate-GEOS5FP-inputs \
        colima-start colima-reset \
        docker-build docker-build-toolchain docker-build-environment docker-build-installation docker-build-runtime \
        docker-rebuild-toolchain docker-rebuild-installation docker-rebuild-runtime docker-rebuild-all \
        docker-interactive docker-remove docker-clean \
        compile-documentation generate-figures copy-notebooks pack-notebooks render-notebooks \
        repomix generate-history show-issues show-version-history open-github

help: ## Show available targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-28s\033[0m %s\n", $$1, $$2}'

##@ Cleanup & Environment
clean: ## Remove build artifacts, caches, coverage files, and logs
	rm -rf *.o *.out *.log *.patch
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info
	rm -rf .pytest_cache
	rm -rf htmlcov/ .coverage
	rm -rf $(PACKAGE_NAME)-repomix.xml repomix-output.xml repomix-notebooks.xml
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.py[co]" -delete

environment: ## Create a new Conda/Mamba environment (override with PYTHON=3.12)
	mamba create -y -n $(ENVIRONMENT_NAME) -c conda-forge python=$(PYTHON_VERSION)

remove-environment: ## Remove the Conda/Mamba environment
	mamba env remove -y -n $(ENVIRONMENT_NAME)

install: ## Install the package in editable mode with development dependencies
	pip install -e .[dev]

uninstall: ## Uninstall the package
	pip uninstall -y $(PACKAGE_NAME)

reinstall: ## Reinstall the package (uninstall and then install)
	$(MAKE) uninstall
	$(MAKE) install

##@ Testing & Verification
test: ## Run Python unit tests using pytest
	pytest -vv -p no:warnings $(ARGS)

verify: ## Run model verification against reference outputs
	python -c "from $(MODULE_NAME).verify import verify; exit(0 if verify() else 1)"

smoke-test: ## Run verification smoke test via Python API
	python -c "import $(MODULE_NAME); exit(0 if $(MODULE_NAME).verify() else 1)"

smoke-test-cli: ## Run verification smoke test via CLI invocation
	python -m pytest tests/test_verify.py tests/test_import_dependencies.py -vv -p no:warnings

##@ Packaging & Release
wheel: ## Build the Python wheel
	python -m build --wheel

sdist: ## Build the Python source distribution
	python -m build --sdist

build: wheel sdist ## Build the Python wheel and source distribution

twine-upload: ## Upload the built package to PyPI using Twine
	twine upload dist/*

dist: ## Clean, build, and upload the package to PyPI
	$(MAKE) clean
	$(MAKE) build
	$(MAKE) twine-upload

##@ Data Generation
generate-input-dataset: ## Generate ECOv002 cal/val input dataset
	python -c "from $(MODULE_NAME).generate_input_dataset import generate_input_dataset; generate_input_dataset()"

generate-output-dataset: ## Generate ECOv002 cal/val output dataset
	python -c "from $(MODULE_NAME).generate_output_dataset import main; main()"

generate-GEOS5FP-inputs: ## Generate GEOS-5 FP input table
	python -c "from $(MODULE_NAME).generate_GEOS5FP_inputs import generate_GEOS5FP_inputs; generate_GEOS5FP_inputs()"

##@ Docker & Colima
colima-start: ## Start Colima with Rosetta 2 enabled
	colima start --vm-type=vz --vz-rosetta=true --cpu 6 --memory 16 --disk 100

colima-reset: ## Reset and restart the Colima VM
	colima delete -f
	colima start --vm-type=vz --vz-rosetta=true --cpu 6 --memory 16 --disk 100

docker-build: docker-build-runtime ## Build the Docker image (final runtime stage)

docker-build-toolchain: ## Build the Docker image up to the 'toolchain' target stage
	DOCKER_BUILDKIT=1 docker build --target toolchain $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):toolchain .

docker-build-environment: ## Build the Docker image up to the 'environment' target stage
	DOCKER_BUILDKIT=1 docker build --target environment $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):environment .

docker-build-installation: ## Build the Docker image up to the 'build' target stage
	DOCKER_BUILDKIT=1 docker build --target build $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):build .

docker-build-runtime: ## Build the Docker image up to the 'runtime' target stage
	DOCKER_BUILDKIT=1 docker build --target runtime $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):latest .

docker-smoke-test: docker-build-runtime ## Build runtime image and run container smoke tests
	@echo "=== Running Container Smoke Tests ==="
	docker run --rm $(DOCKER_RUN_FLAGS) $(DOCKER_IMAGE_NAME):latest python -c "import $(MODULE_NAME); raise SystemExit(0 if $(MODULE_NAME).verify() else 1)"
	docker run --rm $(DOCKER_RUN_FLAGS) -v "$(PWD)/tests:/tests:ro" $(DOCKER_IMAGE_NAME):latest pytest /tests/test_verify.py /tests/test_import_dependencies.py -p no:cacheprovider -p no:warnings -vv

docker-rebuild-toolchain: ## Cache-busting rebuild of 'toolchain' stage
	DOCKER_BUILDKIT=1 docker build --no-cache-filter toolchain --target toolchain $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):toolchain .

docker-rebuild-installation: ## Cache-busting rebuild of 'build' stage
	DOCKER_BUILDKIT=1 docker build --no-cache-filter build --target build $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):build .

docker-rebuild-runtime: ## Cache-busting rebuild of 'runtime' stage
	DOCKER_BUILDKIT=1 docker build --no-cache-filter runtime --target runtime $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):latest .

docker-rebuild-all: ## Full no-cache rebuild of runtime image
	DOCKER_BUILDKIT=1 docker build --no-cache --target runtime $(DOCKER_BUILD_FLAGS) -t $(DOCKER_IMAGE_NAME):latest .

docker-interactive: ## Run the Docker container interactively with the Fish shell
	docker run -it --rm $(DOCKER_RUN_FLAGS) $(DOCKER_IMAGE_NAME):latest /usr/bin/fish

docker-remove: ## Remove the Docker image and stage tags
	-docker rmi -f $(DOCKER_IMAGE_NAME):latest $(DOCKER_IMAGE_NAME):build $(DOCKER_IMAGE_NAME):environment $(DOCKER_IMAGE_NAME):toolchain 2>/dev/null || true

docker-clean: docker-remove ## Remove project images and prune dangling layers
	docker image prune -f

##@ Documentation & Notebooks
compile-documentation: ## Compile the ATBD and User Guide from Markdown to PDF
	bash documentation/ECOv003_L3_L4_JET_ATBD.sh
	bash documentation/ECOv003_L3_L4_JET_User_Guide.sh

generate-figures: ## Execute validation & sensitivity proof notebook and generate README figures
	jupyter nbconvert --to notebook --execute --inplace "notebooks/2026-12-05 JET3 Accuracy vs Sensitivity.ipynb"
	mkdir -p figures
	mv -f notebooks/figures/*.png figures/
	rmdir notebooks/figures 2>/dev/null || true

render-notebooks: ## Execute active notebooks in an isolated temp dir and render PDFs
	python notebooks/render_notebooks.py

copy-notebooks: ## Pack stripped notebooks and copy to clipboard
	rm -rf /tmp/jet_nb
	mkdir -p /tmp/jet_nb
	python -c 'import glob, json, os; trim = lambda x: ("".join(x) if isinstance(x, list) else x)[:1500]; [json.dump({**nb, "cells": [{**c, "outputs": [{**o, **({"data": {"text/plain": trim(o["data"]["text/plain"])}} if "data" in o and "text/plain" in o["data"] else {"data": {}} if "data" in o else {}), **({"text": trim(o["text"])} if "text" in o else {})} for o in c.get("outputs", [])]} for c in nb.get("cells", [])]}, open(os.path.join("/tmp/jet_nb", os.path.basename(p)), "w")) for p in glob.glob("notebooks/*.ipynb") if not p.endswith("copy.ipynb") for nb in [json.load(open(p))]]'
	npx repomix /tmp/jet_nb --copy
	rm -rf /tmp/jet_nb repomix-output.xml

pack-notebooks: ## Pack stripped notebooks into repomix-notebooks.xml
	rm -rf /tmp/jet_nb
	mkdir -p /tmp/jet_nb
	python -c 'import glob, json, os; trim = lambda x: ("".join(x) if isinstance(x, list) else x)[:1500]; [json.dump({**nb, "cells": [{**c, "outputs": [{**o, **({"data": {"text/plain": trim(o["data"]["text/plain"])}} if "data" in o and "text/plain" in o["data"] else {"data": {}} if "data" in o else {}), **({"text": trim(o["text"])} if "text" in o else {})} for o in c.get("outputs", [])]} for c in nb.get("cells", [])]}, open(os.path.join("/tmp/jet_nb", os.path.basename(p)), "w")) for p in glob.glob("notebooks/*.ipynb") if not p.endswith("copy.ipynb") for nb in [json.load(open(p))]]'
	npx repomix /tmp/jet_nb -o repomix-notebooks.xml
	rm -rf /tmp/jet_nb

##@ Utilities
repomix: ## Pack repository context for LLM review
	npx repomix -o $(PACKAGE_NAME)-repomix.xml --ignore "**/*.csv,**/*.tsv,**/*.svg,**/*.egg-info/**,**/*.ipynb,*-repomix*.xml,repomix-output.xml,repomix-notebooks.xml,release_diffs.patch,LICENSE" --copy

generate-history: ## Generate release commit history patch
	fish -c ' \
		git fetch --tags --quiet; \
		set first_commit (git rev-list --max-parents=0 HEAD | head -n 1); \
		set releases (gh release list --limit 1000 --json tagName,createdAt --jq "sort_by(.createdAt) | .[].tagName"); \
		begin; \
			echo "========================================"; \
			echo "REPOSITORY RELEASE TIMELINE"; \
			echo "========================================"; \
			gh release list --limit 1000; \
			echo ""; \
			if test (count $$releases) -ge 1; \
				set first_rel $$releases[1]; \
				echo "========================================"; \
				echo "INITIAL COMMIT ($$first_commit) -> FIRST RELEASE ($$first_rel)"; \
				echo "========================================"; \
				git log --reverse --stat -p $$first_rel -- "*.py" "pyproject.toml"; \
				echo ""; \
			end; \
			if test (count $$releases) -ge 2; \
				for i in (seq 2 (count $$releases)); \
					set prev_idx (math $$i - 1); \
					set prev $$releases[$$prev_idx]; \
					set curr $$releases[$$i]; \
					echo "========================================"; \
					echo "RELEASE COMMIT HISTORY: $$prev -> $$curr"; \
					echo "========================================"; \
					git log --reverse --stat -p $$prev..$$curr -- "*.py" "pyproject.toml"; \
					echo ""; \
				end; \
			end; \
			if test (count $$releases) -ge 1; \
				set latest_rel $$releases[-1]; \
				echo "========================================"; \
				echo "LATEST RELEASE ($$latest_rel) -> CURRENT WORKING TREE (HEAD + UNCOMMITTED)"; \
				echo "========================================"; \
				git log --reverse --stat -p $$latest_rel..HEAD -- "*.py" "pyproject.toml"; \
				echo ""; \
				git status -s -- "*.py" "pyproject.toml"; \
				echo ""; \
				git diff HEAD -- "*.py" "pyproject.toml"; \
			else; \
				echo "========================================"; \
				echo "INITIAL COMMIT ($$first_commit) -> CURRENT WORKING TREE"; \
				echo "========================================"; \
				git log --reverse --stat -p -- "*.py" "pyproject.toml"; \
				echo ""; \
				git status -s -- "*.py" "pyproject.toml"; \
				echo ""; \
				git diff HEAD -- "*.py" "pyproject.toml"; \
			end; \
		end > release_diffs.patch; \
	'

show-issues: ## List open GitHub issues
	gh issue list --state open --json number,title,body --template '{{range .}}## #{{.number}}: {{.title}}{{"\n\n"}}{{.body}}{{"\n\n---\n\n"}}{{end}}'

define VERSION_HISTORY_SCRIPT
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json, os, re, subprocess, tomllib, urllib.request

UPSTREAM_PACKAGES = [
    "GEOS5FP",
    "BESS-JPL",
    "PM-JPL",
    "PTJPLSM",
    "PTJPL",
    "STIC-JPL",
    "AquaSEBS",
    "FLiESANN",
    "verma-net-radiation",
    "SEBAL-soil-heat-flux",
    "gedi-canopy-height",
    "MODISCI",
    "NASADEM",
    "rasters",
    "check-distribution",
    "ECOv002-calval-tables",
]

def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

def fetch_pypi_history(pkg):
    req = urllib.request.Request(
        f"https://pypi.org/simple/{pkg}/",
        headers={"Accept": "application/vnd.pypi.simple.v1+json"},
    )
    version_times = {}
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
        prefix = re.sub(r"[-_.]+", "_", pkg).lower() + "-"
        for f in data.get("files", []):
            ut, fn = f.get("upload-time"), f.get("filename", "")
            if not ut or not fn.lower().startswith(prefix):
                continue
            rest = fn[len(prefix):]
            ver = rest.split("-")[0] if fn.endswith(".whl") else rest.removesuffix(".tar.gz").removesuffix(".zip")
            ts = parse_ts(ut)
            if ver not in version_times or ts < version_times[ver]:
                version_times[ver] = ts
    except Exception:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/json", timeout=15) as resp:
            data = json.load(resp)
        for ver, files in data.get("releases", {}).items():
            times = [parse_ts(f["upload_time_iso_8601"]) for f in files if f.get("upload_time_iso_8601")]
            if times:
                version_times[ver] = min(times)
    return pkg, sorted((ts, ver) for ver, ts in version_times.items())

def get_git_releases():
    tags = subprocess.check_output(
        ["git", "for-each-ref", "--sort=creatordate", "--format=%(refname:short)|%(creatordate:iso-strict)", "refs/tags"],
        text=True,
    ).strip().splitlines()
    rels = [(line.split("|")[0], parse_ts(line.split("|")[1])) for line in tags if line]
    head_ts = subprocess.check_output(["git", "show", "-s", "--format=%cI", "HEAD"], text=True).strip()
    rels.append(("HEAD", parse_ts(head_ts)))
    rel_filter = os.environ.get("RELEASE", "").strip()
    return [r for r in rels if not rel_filter or r[0] == rel_filter]

def get_declared_pins(rev):
    try:
        raw = subprocess.check_output(["git", "show", f"{rev}:pyproject.toml"], text=True, stderr=subprocess.DEVNULL)
        parsed = tomllib.loads(raw)
        deps = parsed.get("project", {}).get("dependencies", []) + parsed.get("project", {}).get("optional-dependencies", {}).get("dev", [])
    except Exception:
        return {}
    pins = {}
    for d in deps:
        s = d.strip()
        idx = 0
        while idx < len(s) and (s[idx].isalnum() or s[idx] in "_.-"):
            idx += 1
        if idx > 0:
            pins[s[:idx].lower().replace("_", "-")] = s[idx:].strip() or "*"
    return pins

releases = get_git_releases()
with ThreadPoolExecutor(max_workers=8) as pool:
    histories = dict(pool.map(fetch_pypi_history, UPSTREAM_PACKAGES))

print("| JET3 Release | JET3 Release Date (UTC) | Upstream Package | Latest Version at Release | Package Release Date (UTC) | Declared Pin |")
print("| :--- | :--- | :--- | :--- | :--- | :--- |")
for rev, jet_ts in releases:
    pins = get_declared_pins(rev)
    jet_date = jet_ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    for pkg in UPSTREAM_PACKAGES:
        latest_ver, latest_date = "—", "—"
        for rel_ts, rel_ver in histories.get(pkg, []):
            if rel_ts <= jet_ts:
                latest_ver = rel_ver
                latest_date = rel_ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
            else:
                break
        declared = pins.get(pkg.lower().replace("_", "-"), "—")
        print(f"| **{rev}** | {jet_date} | `{pkg}` | `{latest_ver}` | {latest_date} | `{declared}` |")
endef
export VERSION_HISTORY_SCRIPT

show-version-history: ## Print PyPI upstream dependency versions at each JET3 release
	@python -c "$$VERSION_HISTORY_SCRIPT"

open-github: ## Open the current GitHub branch in the browser
	gh browse -b $$(git branch --show-current)