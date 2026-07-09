install:
	pip install -e .

demo:
	dvmk run --config configs/pipeline/minimal_end_to_end.yaml

test:
	pytest
