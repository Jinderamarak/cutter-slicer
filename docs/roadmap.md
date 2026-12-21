# Roadmap

Each milestone is usable on its own.

| # | Milestone | Done when |
|---|---|---|
| 1 | **Drawing to outline** | A photo or scan file can be uploaded, its outlines corrected or drawn by hand, and its size calibrated. Drawings are saved and can be listed, reopened and deleted |
| 2 | **Cutter and library** | A closed outline becomes a saved cutter with 3D preview and STL download, and a test print cuts a piece of the right size and orientation |
| 3 | **Profiles and slicing** | A profile exported from desktop PrusaSlicer can be uploaded and used to produce G-code that prints correctly |
| 4 | **Printing** | A print can be started, followed and cancelled from the app, and survives a backend restart |
| 5 | **Direct scanning** | Pressing Scan produces a drawing with the right scale |

Milestone 1 includes the project skeleton and Docker setup. PrusaSlicer in Docker was the biggest technical unknown. It has been tried and works: see [prusaslicer-docker.md](prusaslicer-docker.md). Scanning over eSCL from Docker has been tried too: see [scanner.md](scanner.md).

## Verify during implementation

- **OctoPrint progress:** whether `completion` is 0–1 or 0–100. Check against the real server.
- **Scan scale:** scan a ruler and compare it with the scale from the DPI.
- **Detection values:** gap tolerance and smoothing, tuned on real drawings.
- **Blade thickness:** test prints with 0.4 mm and 0.6 mm nozzles, pressed into clay.

## Later ideas

- Drawing on a blank canvas: a drawing without an image
- Tapered or stepped blade for cleaner cuts
- Imprint lines: open or inner lines become shorter walls that mark the material
- Separate stamp part for details
- Joined nested outlines, for ring-shaped pieces
- Reading profiles from a synced PrusaSlicer folder
- Perspective correction for photos
- Several cutters in one print
- Webcam view from OctoPrint
