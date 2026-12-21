# cutter-slicer: spec

cutter-slicer is a self-hosted web app that turns a drawing on paper into a 3D printed cutter: a shaped blade that is pressed by hand into rolled-out modelling clay to cut out the drawn shape. The user uploads or scans the drawing, corrects the detected outline, sets its real size, and gets a 3D model saved to a library. Any model in the library can be printed: the server slices it with PrusaSlicer, using profiles tuned in the desktop app, and sends it to OctoPrint.

## Flow

```mermaid
flowchart LR
    A[Upload or scan] --> B[Detect lines]
    B --> C[Edit outlines]
    C --> D[Calibrate size]
    D --> E[Generate 3D model]
    E --> F[(Library)]
    F --> G[Slice with PrusaSlicer]
    G --> H[Print with OctoPrint]
    H --> I[Live progress]
```

## Documents

| Document | Covers |
|---|---|
| [product.md](product.md) | User flows, requirements, scope |
| [image-to-outline.md](image-to-outline.md) | Image input, line detection, editor, calibration |
| [cutter-geometry.md](cutter-geometry.md) | How an outline becomes a 3D model |
| [printing.md](printing.md) | Profiles, slicing, OctoPrint, print states |
| [architecture.md](architecture.md) | Stack, data model, API, deployment |
| [prusaslicer-docker.md](prusaslicer-docker.md) | Test results: running PrusaSlicer in Docker |
| [roadmap.md](roadmap.md) | Milestones, later ideas, open questions |

## Glossary

| Term | Meaning |
|---|---|
| **Drawing** | An uploaded or scanned image, with its outlines and scale |
| **Outline** | One vector path on a drawing, either detected or drawn by the user |
| **Closed / open** | Whether an outline's ends meet. Only closed outlines can become cutters |
| **Calibration** | Setting the drawing's scale in mm per pixel |
| **Material** | The sheet being cut: rolled-out modelling clay |
| **Cutter** | A library item: one closed outline, its parameters and its 3D model |
| **Blade** | The thin wall that cuts the material |
| **Flange** | The wide rim the user presses on |
| **Profile** | A complete PrusaSlicer config: printer, filament and print settings |
| **Print** | One attempt to slice and print a cutter with a profile |
