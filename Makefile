# Copyright (c) 2026 Jonathan Yantis. MIT.
PYTHON ?= python3.11
PORT ?= 18964
SITE := sites/loracell

.PHONY: check test smoke compare simulate site serve check-site check-evidence check-capacity

check: test check-site check-evidence check-capacity
	$(PYTHON) -B firmware/pair/test_image_pack.py
	node tools/test_qk_envelope.mjs

compare:
	@$(PYTHON) -B tools/simulate.py --saved

simulate:
	@$(PYTHON) -B tools/simulate.py

test:
	$(PYTHON) -B -m unittest discover -s tools -p 'test_*.py'
	$(PYTHON) -B -m unittest discover -s tools/loracell_onboarding -p 'test_*.py'

smoke:
	@$(PYTHON) -B tools/loracell_outage.py --workers 4 --levels plus --seeds 61378 --options base hybrid

check-capacity:
	$(PYTHON) -B tools/verify_datasheet.py
	shasum -a 256 -c docs/archive/ten-second/SHA256SUMS

check-evidence:
	shasum -a 256 -c docs/qk-cell-v1.sha256 papers/loracell-1g-scaling.sha256 papers/loracell-1g-scaling-v*.sha256 papers/loracell-2g-v1.sha256
	shasum -a 256 -c docs/five-second/SHA256SUMS

site:
	$(PYTHON) -B $(SITE)/build.py

check-site:
	$(PYTHON) -B $(SITE)/build.py --check --prepare
	node $(SITE)/test_designer.mjs

serve: site
	$(PYTHON) -B -m http.server $(PORT) --bind 127.0.0.1 --directory $(SITE)/public
