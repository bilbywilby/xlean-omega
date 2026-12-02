.PHONY: test lint clean run ci manifest verify

test:
	pytest -q
	$(MAKE) clean

lint:
	ruff check . || flake8 .
	@if command -v shellcheck >/dev/null 2>&1; then \
		find . -maxdepth 3 -name "*.sh" -not -path "./.git/*" -exec shellcheck {} +; \
	fi

clean:
	rm -rf .coverage .pytest_cache

run:
	PYTHONPATH=. python3 -m src.main --payload '{"msg": "ready"}' --pretty

ci: lint test

manifest:
	python3 scripts/repo_verify.py manifest-write

verify:
	python3 scripts/repo_verify.py build-check
	python3 scripts/repo_verify.py manifest-check

.PHONY: verify-cui
verify-cui:
	@./scripts/verify_cui_and_manifest.sh "$(CURDIR)"
