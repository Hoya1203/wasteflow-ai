.PHONY: install test parity serve api build demo screenshots check zip

install:
	python3 -m pip install -r backend/requirements.txt

test:
	cd backend && python3 -m pytest -q

parity:
	python3 scripts/export_web_data.py
	python3 scripts/check_web_parity.py

serve:
	cd web && python3 -m http.server 8000

api:
	cd backend && python3 -m uvicorn app.main:app --reload --port 8001

build:
	python3 scripts/export_web_data.py
	python3 scripts/build_single_file.py
	python3 scripts/publish_web.py

screenshots:
	python3 scripts/capture_screens.py --out demo_assets

demo:
	python3 scripts/make_demo_video.py --out demo.mp4

check: test parity build
