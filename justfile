# Career Compass AI task runner for Vishal's `ldp` prototype. Run `just` to list recipes.
# The code lives in prototype/ (unchanged); these recipes wrap its Makefile targets and CLI,
# using one uv-managed .venv at the repo root.

set dotenv-load := true

py := "uv run --no-project python"

default:
    @just --list

# One-shot developer setup: Python, dependencies (prototype's dev + report extras, Streamlit), git hooks
setup:
    uv python install
    uv venv --allow-existing
    just sync
    uv run --no-project pre-commit install
    git config commit.template .gitmessage
    @test -f .env || cp .env.example .env
    @echo "Setup complete. Try: just run, just test or just app"

# Install or refresh dependencies from prototype/pyproject.toml, plus Streamlit and pre-commit
sync:
    uv pip install -r prototype/pyproject.toml --extra dev --extra report streamlit pre-commit

# Run the ldp CLI in prototype/ (default: the full DAG), e.g. `just run plan EMP1002`
run *args="run":
    cd prototype && PYTHONPATH=src {{py}} -m ldp {{args}}

# Regenerate the deterministic synthetic dataset
data:
    cd prototype && PYTHONPATH=src {{py}} tools/make_synthetic_data.py

# Run the test suite
test *args:
    cd prototype && PYTHONPATH=src {{py}} -m pytest {{args}}

# Lint and type-check (read-only; same checks as prototype's Makefile and CI)
lint:
    cd prototype && uv run --no-project ruff check src tests tools
    cd prototype && uv run --no-project ruff format --check src tests
    cd prototype && uv run --no-project mypy

# Lint plus tests
check: lint test

# Report figures (needs a completed run)
figures: run
    cd prototype && PYTHONPATH=src {{py}} tools/make_report_figures.py

# Rebuild Architecture_and_Pipeline_Report.pdf from a fresh run
report: figures
    cd prototype && PYTHONPATH=src {{py}} tools/build_report.py

# Demo walkthrough from DEMO_SCRIPT.md: full run, gate matrix, a plan, a schedule event
demo: run
    just run gates
    just run plan EMP1003
    just run event EMP1001 approved_leave 2027-01-18 2027-01-22 --hours 0

# Start the Streamlit demo app on http://localhost:8501 (works on a copy in runtime/app)
app:
    uv run --no-project streamlit run app/main.py

# Run all pre-commit hooks on every file
hooks:
    uv run --no-project pre-commit run --all-files

# Push this branch and open a PR to main with the PR template (add --web or --draft)
pr *args:
    #!/usr/bin/env bash
    set -euo pipefail
    command -v gh >/dev/null || { echo "gh CLI not found: https://cli.github.com"; exit 1; }
    branch="$(git branch --show-current)"
    if [ -z "$branch" ] || [ "$branch" = "main" ]; then
        echo "You're on '${branch:-detached HEAD}'. Create a feature branch first: git switch -c <type>/<short-name>"
        exit 1
    fi
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo "Warning: you have uncommitted changes; they won't be in the PR."
    fi
    git fetch --quiet origin main
    ahead="$(git rev-list --count origin/main..HEAD)"
    if [ "$ahead" -eq 0 ]; then
        echo "No commits ahead of origin/main. Commit something first."
        exit 1
    fi
    existing="$(gh pr list --head "$branch" --state open --json url --jq '.[0].url')"
    git push -u origin "$branch"
    if [ -n "$existing" ]; then
        echo "PR already open, pushed new commits: $existing"
        exit 0
    fi
    title="$(git log -1 --format=%s)"
    if [ "$ahead" -gt 1 ]; then
        title="$(git log --reverse --format=%s origin/main..HEAD | head -1)"
    fi
    gh pr create --base main --head "$branch" --title "$title" \
        --body-file .github/pull_request_template.md --assignee @me {{args}}

# Remove caches and the app workspace (leaves prototype/outputs alone)
clean:
    rm -rf runtime .pytest_cache .ruff_cache .mypy_cache
    cd prototype && rm -rf lakehouse outputs/logs .pytest_cache .ruff_cache .mypy_cache
    find . -type d -name __pycache__ -prune -not -path "./.venv/*" -exec rm -rf {} +
