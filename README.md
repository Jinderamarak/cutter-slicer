# cutter-slicer

A self-hosted web app that turns a drawing on paper into a 3D printed cutter for modelling clay. The [spec](docs/README.md) describes the whole product.

**Status:** milestone 5 of the [roadmap](docs/roadmap.md), the last one planned for v1. You can upload or scan a drawing, correct or draw its outlines, set its real size, turn outlines into cutters with a 3D preview and STL download, slice them with your own PrusaSlicer profiles, and print them through OctoPrint.

## Run it

```sh
docker compose up -d
```

Then open `http://<server>:8000`. Everything is stored in the `data` volume. There is no login, so keep it on your home network.

This downloads the published image, which is for amd64 only. To update it later:

```sh
docker compose pull
docker compose up -d
```

To build the image from source instead, use `docker compose up -d --build`. Your build is then used until the next `docker compose pull`.

To print from the app, copy `.env.example` to `.env`, fill in the address and API key of your OctoPrint, and run the command again. Without them, you can still download the G-code. If the app can't reach OctoPrint, the reason is on the **Prints** page and in `docker compose logs`.

To scan from the app, set `SCANNER_URL` in the same file to the address of a network scanner that supports eSCL (also called AirScan), such as `https://192.168.1.50`. A fixed IP address is safest, because `.local` names often don't work inside Docker. If a scan fails, the reason is on the **Drawings** page and in the logs.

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

Slicing needs PrusaSlicer. If `prusa-slicer` isn't on the path, set `PRUSA_SLICER` to the program, which on Windows is `prusa-slicer-console.exe`. Without it, the tests that slice for real are skipped. They can also run in the image, from `backend/`:

```sh
docker run --rm -v ./tests:/tests:ro ghcr.io/jinderamarak/cutter-slicer sh -c \
  "UV_NO_DEV=0 uv run --with pytest --with httpx2 pytest -p no:cacheprovider --rootdir=/tests /tests/slicing/test_prusaslicer.py"
```

Frontend, in `frontend/`, with the backend running:

```sh
fnm use
npm ci
npm run dev      # http://localhost:5173
npm test
npm run check    # types
npm run api      # after changing the API: regenerates src/api/api.gen.ts
```

### Releasing

Push a version tag:

```sh
git tag v1.2.3
git push origin v1.2.3
```

GitHub Actions then runs the tests and, if they pass, publishes `ghcr.io/jinderamarak/cutter-slicer` with the tags `1.2.3`, `1.2` and `latest`. Other pushes publish nothing.

### Translations

The app is in English and Czech. Its texts are in two places:

- The texts of the web app are in `frontend/src/i18n/locales/en.json` and `cs.json`.
- The messages of the server, such as scanner, slicing and printing errors, are in English in `backend/src/cutter_slicer/core/messages.py`. The server sends a code with each one, and the web app translates it with `frontend/src/i18n/locales/server.cs.json`. After adding a message, run `npm run api`.

`npm run check`, `npm test` and `uv run pytest` find missing texts and placeholders. Technical details, and what PrusaSlicer says itself, stay in English.

To add a language, translate both to new files next to the Czech ones, with the plural forms that the language needs, and list them in `frontend/src/i18n/i18n.ts`.

The app starts in the first language of the browser that it has, or in English. The picker in the navigation changes it, and the browser remembers the choice.
