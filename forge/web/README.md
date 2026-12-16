# Archetype Forge web app

React + Vite frontend. The backend (`forge/api.py`) serves the built app at `/forge` and the API at `/forge/api`.
The workspace lives in the browser tab (`sessionStorage`); nothing is saved on the server.

## Run in development

```sh
# terminal 1, from the repo root: the API (FORGE_FAKE=1 uses the offline fake model)
FORGE_FAKE=1 uv run uvicorn forge.api:app --port 8000

# terminal 2, from forge/web
npm install
npm run dev        # open http://localhost:5173/forge/ ; /forge/api is proxied to :8000
```

## Build

```sh
npm run build      # type-checks, then writes forge/web/dist (served by the backend at /forge)
```

## Test

```sh
npm test           # vitest: spec building/validation, project files, fidelity beat links
```
