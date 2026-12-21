# Roadmap

Each milestone is usable on its own.

| # | Milestone | Done when |
|---|---|---|
| 1 | **Drawing to outline** | A photo or scan file can be uploaded, its outlines corrected or drawn by hand, and its size calibrated |
| 2 | **Cutter and library** | A closed outline becomes a saved cutter with 3D preview and STL download, and a test print cuts a piece of the right size and orientation |
| 3 | **Profiles and slicing** | A profile exported from desktop PrusaSlicer can be uploaded and used to produce G-code that prints correctly |
| 4 | **Printing** | A print can be started, followed and cancelled from the app, and survives a backend restart |
| 5 | **Direct scanning** | Pressing Scan produces a drawing with the right scale |

Milestone 1 includes the project skeleton and Docker setup. PrusaSlicer in Docker is the biggest technical unknown, so try it early, before milestone 3.

## Verify during implementation

- **PrusaSlicer in Docker:** how to install a recent version that runs without a display. Upstream Linux builds are reportedly Flatpak-only, and the Debian package may be older than the desktop version.
- **Model placement:** how the command line centres a model on the profile's bed.
- **OctoPrint progress:** whether `completion` is 0–1 or 0–100. Check against the real server.
- **Scanner:** whether it supports eSCL, and at which address.
- **Detection values:** gap tolerance and smoothing, tuned on real drawings.

## Later ideas

- Tapered or stepped blade for cleaner cuts
- Imprint lines: open or inner lines become shorter walls that mark the material
- Separate stamp part for details
- Joined nested outlines, for ring-shaped pieces
- Reading profiles from a synced PrusaSlicer folder
- Perspective correction for photos
- Several cutters in one print
- Webcam view from OctoPrint

## Open questions

1. Should it be possible to draw a cutter from scratch, without an image?
2. Is resizing through calibration enough, or should a cutter have a "make it 80 mm wide" setting?
3. Should the app notify when a print finishes, and how?
