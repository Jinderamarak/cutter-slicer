# Architecture

```mermaid
flowchart LR
    B[Browser: React] -->|HTTP, SSE| A
    subgraph server["Docker container on home server"]
        A[FastAPI] --> W[Background jobs]
        W --> P[PrusaSlicer CLI]
        A --> D[(SQLite + files)]
        W --> D
    end
    W --> O[OctoPrint]
    A -.optional.-> S[Network scanner]
```

## Stack

| Part | Choice |
|---|---|
| Backend | Python, FastAPI, managed with uv |
| Line detection | OpenCV, scikit-image |
| Geometry | Shapely for offsets, trimesh with manifold3d for the mesh |
| Database | SQLite |
| Frontend | React, TypeScript, Vite |
| Outline editor | Konva |
| 3D preview | three.js |
| Slicer | PrusaSlicer command line |
| Deployment | Docker Compose, one image |

Detection and slicing run in background jobs inside the backend, outside the request handlers. With one household and one printer, a separate job broker isn't needed. The backend must run as a **single process**, since it owns the jobs and OctoPrint polling.

## Code layout

Both sides are organised by feature.

| Feature | Backend, `backend/src/cutter_slicer/` | Frontend, `frontend/src/features/` |
|---|---|---|
| Drawings and detecting their outlines | `drawings/` | `drawings/`, `editor/` |
| Scanner | `scanning/` | `scanning/` |
| Cutters and their geometry | `cutters/` | `cutters/` |
| Profiles and slicing | `slicing/` | `profiles/` |
| Prints and OctoPrint | `printing/` | `printing/` |

- **Backend:** each feature has its endpoints in `routes.py`, its API models in `schemas.py` and its logic beside them. `core/` holds what all of them use, such as the database, events and messages, and `app.py` puts everything together. Features depend on each other in one direction only: `drawings` ← `scanning` and `cutters`, then `cutters` ← `slicing` ← `printing`. Only the endpoints may reach further, through `dependencies.py`. Tests are in folders with the same names.
- **Frontend:** `api/`, `i18n/` and `shared/` are used by all features and never import from them. Each file has one component, and tests are next to what they test.

## Data model

| Entity | Main fields |
|---|---|
| **Drawing** | id, name, image file (optional), source (`upload` / `scan`), width and height in px, `mm_per_px` (empty until calibrated), calibration points and distance, created, updated |
| **Outline** | id, drawing, points in image px, closed, origin (`detected` / `drawn`), edited, whether it is a [connector](cutter-geometry.md#connectors) |
| **Cutter** | id, name, drawing, snapshot of its lines in px and whether each is closed or a connector, `mm_per_px` snapshot, parameter overrides, created, updated. Generated: STL file and hash, thumbnail, size of the cut, warnings, generation error |
| **Profile** | id, name, material, nozzle size, current revision |
| **Profile revision** | id, profile, number, config, PrusaSlicer version, bed shape, created |
| **Slice** | id, cutter, STL hash, profile revision, PrusaSlicer version, state (`slicing` / `done` / `failed`), G-code file, estimated time and filament, error, created, last requested |
| **Print** | id, cutter, profile revision, slice, state, OctoPrint path, cancel requested, print time, error with details, timestamps. Progress is only kept in memory |

**The vector outlines are the source; 3D models are generated from them.** An STL can be rebuilt at any time and is never edited or treated as the original.

- A cutter keeps its own copy of the vector outlines and scale, so editing the drawing later doesn't change it.
- A cutter stores only the parameters the user changed. All others follow the [defaults in code](cutter-geometry.md#parameters).
- A model is regenerated when its cutter's parameters change. After a change to the defaults or the generator, outdated models are regenerated the next time they are needed. If that fails, the cutter stays in the library and shows the error.
- Existing slices and prints keep the G-code they were made with. A regenerated model with a different STL hash is sliced again.
- Reopening a cutter allows changing its parameters. For another shape, make a new cutter from the drawing.
- Deleting a cutter or profile hides it if prints refer to it. Otherwise its slices are deleted too.
- A drawing used by a cutter that isn't deleted can't be deleted; the app lists those cutters. After deletion, any hidden cutters keep their own outline.
- The image is optional in the data model, so that drawing on a blank canvas can be added later. In v1 every drawing has one.

## API outline

All under `/api`. FastAPI's generated OpenAPI schema is the detailed reference, and the source for the frontend's types.

| Endpoint | Purpose |
|---|---|
| `GET /status` | Health check; PrusaSlicer version |
| `GET /printer` | Whether OctoPrint is configured, and whether a print can be sent now or why not. A printer that is off counts as ready |
| `GET /drawings` | List saved drawings |
| `POST /drawings` | Upload an image and start detection |
| `POST /drawings/scan` | Start a scan in the background. When it is done, it becomes a drawing and detection starts |
| `GET /scanner` | Whether a scanner is configured, and the latest scan: running with its estimated progress, done with its drawing, or why it failed |
| `GET, PATCH, DELETE /drawings/{id}` | Read with outlines and detection status, rename, delete |
| `GET /drawings/{id}/image` | Background image for the editor |
| `GET /drawings/{id}/thumbnail` | Small picture for the list |
| `POST /drawings/{id}/detect` | Run detection again |
| `PUT /drawings/{id}/outlines` | Save the full set of edited outlines. Refused if they were changed elsewhere since they were loaded, or while detection runs |
| `PUT /drawings/{id}/calibration` | Set the scale |
| `POST /drawings/{id}/connectors` | Suggest connectors that make one cutter of the given outlines, without saving them |
| `GET /cutters/defaults` | Default parameters and allowed ranges |
| `POST /cutters/preview` | Generate a model without saving it, from outlines of a drawing or an existing cutter |
| `GET, POST /cutters` | List; create one from an outline of a drawing, or from several that touch or are connected |
| `GET, PATCH, DELETE /cutters/{id}` | Read; rename, or change or reset parameters and regenerate the model; delete |
| `GET /cutters/{id}/model.stl` | Download the model, regenerated first if outdated |
| `GET /cutters/{id}/thumbnail` | Library picture: the cutter from above, as used |
| `GET, POST /profiles` | List and upload |
| `PUT, PATCH, DELETE /profiles/{id}` | Replace the config; change the name, material or nozzle size; delete |
| `GET /cutters/{id}/slices` | Slices of a cutter, the last requested first, and whether each is outdated |
| `POST /slices` | Slice a cutter with a profile, without printing. Returns a matching slice if there is one |
| `GET /slices/{id}` | Slicing status, estimates and errors |
| `GET /slices/{id}/gcode` | Download the G-code |
| `GET, POST /prints` | History; print a cutter with a profile, reusing a matching slice |
| `GET /prints/{id}` | One print |
| `POST /prints/{id}/cancel` | Cancel |
| `GET /events` | Live updates as server-sent events (SSE) |

`POST /prints` requires `bed_clear: true`.

## Scanner

The rest of the app sees a scanner only as "return one page as an image, with its DPI". The v1 adapter uses **eSCL**, the driverless protocol of many network scanners, called directly over HTTPS. It has been tested from Docker with the target scanner: see [scanner.md](scanner.md) for the sequence and the cases to handle. Other adapters, such as SANE, can be added without changing the rest.

The scanner does one job at a time and a page takes about 15 s, so a scan runs as a background job. Only the latest scan is known, and only in memory: a restart abandons a running scan and frees the scanner.

eSCL has no progress, so the app shows an estimate from how long the last scan took, labelled as such. If the scanner is still busy, the scan first waits for it.

With no scanner configured, the **Scan** button is hidden. If the configured scanner is unreachable, the user gets an error and can upload instead.

The scale comes from the scan resolution, but only if the size of the image confirms it. Otherwise the drawing has no scale and must be calibrated, because a wrong scale is worse than none.

## Deployment

- One image, built in stages: frontend build, then a Python runtime with PrusaSlicer and the built frontend.
- Pushing a version tag publishes the image to `ghcr.io/jinderamarak/cutter-slicer`, for amd64 only.
- One volume at `/data`, holding the database and all files. Backing up means copying it while the app is stopped.
- Scanner and OctoPrint are addressed by IP or host name, so no network discovery from inside Docker is needed.

| Variable | Required | Purpose |
|---|---|---|
| `OCTOPRINT_URL` | No | Enables printing |
| `OCTOPRINT_API_KEY` | With the URL | OctoPrint access |
| `SCANNER_URL` | No | Enables scanning. Base address, such as `https://scanner.local`; self-signed certificates are accepted. Prefer an IP address, since `.local` names often don't work inside Docker |
| `DATA_DIR` | No | Defaults to `/data` |
| `PRUSA_SLICER` | No | The PrusaSlicer program. Already set up in the image; useful for development |

## Security

v1 has no login, so anyone who can reach it can start the printer. Run it on a trusted home network only, and never expose it to the internet.

Uploads are still treated as untrusted: size and type are checked, stored names are generated by the server, and profiles are cleaned as described in [printing.md](printing.md#profiles).

## Testing

- **Detection:** a set of sample drawings with the expected number of closed and open outlines.
- **Geometry:** known shapes checked for size, mirroring and watertightness.
- **Slicing:** a real PrusaSlicer run in the Docker image.
- **OctoPrint and scanner:** fake servers, including unreachable and busy cases.
