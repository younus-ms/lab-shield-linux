# Convenience targets. The real work is in base/tools/.
PYTHON ?= python3

.PHONY: help verify lint test build-lab build-shield check-ui clean

help:
	@echo "make verify       check every package name against the live Debian archive"
	@echo "make lint         python/shell/yaml syntax over the whole tree"
	@echo "make test         run the app tests (no root, no network)"
	@echo "make check-ui     screenshot both Arabic UIs into /downloads"
	@echo "make build-lab    build the «معمل» ISO (needs root: sudo make build-lab)"
	@echo "make build-shield build the «درع» ISO (needs root)"

verify:
	$(PYTHON) base/tools/verify-packages.py --suite bookworm \
		$(shell for f in base/live-build/config/package-lists/*.list.chroot \
			editions/*/live-build/config/package-lists/*.list.chroot; do echo --list $$f; done)

lint:
	$(PYTHON) -m compileall -q apps base/tools tests
	bash -n base/tools/build.sh
	bash -n base/tools/acceptance-qemu.sh
	for f in base/live-build/config/hooks/normal/*.hook.chroot base/live-build/config/hooks/live/*.hook.live; do bash -n $$f; done
	$(PYTHON) tests/check_yaml.py

test:
	$(PYTHON) -m unittest discover -s tests -v

build-lab:
	base/tools/build.sh --edition lab --out dist --acceptance

build-shield:
	base/tools/build.sh --edition shield --out dist --acceptance

clean:
	rm -rf build dist
