# Deploy

## 1. Static dashboard on GitHub Pages

The repository must exist before the script can push. Create an **empty public** repository
named `wasteflow-ai` under `Hoya1203` (no README, no licence, no .gitignore):

<https://github.com/new?name=wasteflow-ai&owner=Hoya1203&visibility=public>

Then:

```bash
cd work/arbiter-wasteflow
./scripts/deploy_github.sh
```

The script builds `docs/`, commits, pushes `main`, force-pushes a `gh-pages` branch with the
site at its root, and tries the Pages API. If the token lacks the Pages permission, the
`gh-pages` push usually enables Pages automatically. Check:

```bash
gh api repos/Hoya1203/wasteflow-ai/pages --jq .html_url
```

If it is still 404, open **Settings → Pages** and set *Deploy from a branch → gh-pages / (root)*.
The site is then at:

```
https://hoya1203.github.io/wasteflow-ai/
```

`docs/.nojekyll` is included so the ES modules are served verbatim.

## 2. API (optional)

The backend is a normal FastAPI app; any Python host works.

```bash
cd backend
python3 -m pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

If you mount it at the site root, `main.py` already serves `web/` at `/app` (useful for
single-origin demos). Set `REPO` to deploy a differently named repository:

```bash
REPO=Hoya1203/some-other-name ./scripts/deploy_github.sh
```

## 3. Offline

`dist/wasteflow.html` is self-contained: copy it anywhere, open it with a browser. No
server, no network, no build step. Verify with:

```bash
python3 scripts/verify_build.py
```

## 4. Regenerating artefacts

```bash
python3 scripts/export_web_data.py     # data.js from Python engine
python3 scripts/check_web_parity.py    # browser == Python
python3 scripts/build_single_file.py   # dist/wasteflow.html
python3 scripts/publish_web.py         # docs/ for Pages
python3 scripts/capture_screens.py     # real 1080p screenshots
python3 scripts/make_demo_video.py     # demo.mp4 with narration
```
