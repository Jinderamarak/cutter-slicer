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
| [scanner.md](scanner.md) | Test results: scanning over the network from Docker |
| [roadmap.md](roadmap.md) | Milestones, things to verify, later ideas |

## Glossary

| Term | Meaning |
|---|---|
| **Drawing** | A saved set of vector outlines with a scale, and the uploaded or scanned image they came from |
| **Outline** | One vector path on a drawing, either detected or drawn by the user |
| **Closed / open** | Whether an outline's ends meet. A closed outline becomes a cutter around the shape, an open one a knife along the line |
| **Shape** | An outline with all others that touch it. It becomes one cutter |
| **Connector** | A line that holds shapes together as one cutter without cutting. It becomes a strip as high as the flange |
| **Calibration** | Setting the drawing's scale in mm per pixel |
| **Material** | The sheet being cut: rolled-out modelling clay |
| **Cutter** | A library item: one or more vector outlines that touch or are connected, their scale and the parameters. The 3D model is generated from these |
| **Blade** | The thin wall that cuts the material |
| **Flange** | The wide rim the user presses on |
| **Profile** | A complete PrusaSlicer config (printer, filament and print settings), with the material and nozzle size it is for |
| **Slice** | The G-code made from one 3D model with one profile |
| **Print** | One attempt to print a cutter with a profile, slicing it first if needed |
