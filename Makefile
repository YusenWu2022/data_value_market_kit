.PHONY: install install-dev demo distribution-demo plugin-demo test lint check clean-demo

install:
	python -m pip install -e .

install-dev:
	python -m pip install -e ".[dev]"

demo:
	dvmk run --config configs/pipeline/minimal_end_to_end.yaml

distribution-demo:
	dvmk run --config configs/pipeline/distribution_end_to_end.yaml

plugin-demo:
	dvmk evaluate --plugin-file plugins/evaluation/custom_text_metric.py --config configs/evaluation/plugin_text_count.yaml --output outputs/demo/plugin_text_count

test:
	pytest -q

lint:
	ruff check src tests plugins

check: test lint

clean-demo:
	rm -rf outputs/demo outputs/check
