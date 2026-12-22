# cutter-slicer

A self-hosted web app that turns a drawing on paper into a 3D printed cutter for modelling clay. The [spec](docs/README.md) describes the whole product.

**Status:** milestone 2 of the [roadmap](docs/roadmap.md). You can upload a drawing, correct or draw its outlines, set its real size, and turn outlines into cutters with a 3D preview and STL download. Slicing, printing and scanning in the app come next.

## Run it

```sh
docker compose up -d --build
```

Then open `http://<server>:8000`. Everything is stored in the `data` volume. There is no login, so keep it on your home network.

## Development

Needs [uv](https://docs.astral.sh/uv/) and [fnm](https://github.com/Schniz/fnm). The Node version is in `.node-version`.

Backend, in `backend/`:

```sh
uv sync
DATA_DIR=../data uv run uvicorn cutter_slicer.app:create_app --factory --reload
uv run pytest
uv run ruff check && uv run ruff format --check
```

In PowerShell, set the folder first with `$env:DATA_DIR = "../data"`.

Frontend, in `frontend/`, with the backend running:

```sh
fnm use
npm ci
npm run dev      # http://localhost:5173
npm test
npm run check    # types
npm run api      # after changing the API: regenerates src/api.gen.ts
```
