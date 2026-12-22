# Product

For one household on its own network, with one printer. Users can draw and use a web browser; they don't need to know CAD or slicing. One of them tunes the printer profiles in desktop PrusaSlicer.

## User flows

**Make a cutter**

1. Upload an image, or press **Scan** if a scanner is configured.
2. The app shows the image with the detected outlines on top.
3. Correct the outlines, or draw new ones over the image.
4. Mark two points and enter the real distance between them.
5. Select one or more shapes and generate. Each becomes its own cutter, and lines that touch are one shape. Shapes that don't touch can be connected into one cutter.
6. Check the 3D preview, adjust parameters if needed, name it and save it to the library.
7. Print it now, or leave it in the library.

**Print from the library**

1. Pick a cutter and press **Start Printing**. A wizard opens.
2. Choose the material and the nozzle size. If several profiles match, choose one of them. Press **Calculate Print**.
3. Check the estimated time and the filament weight and length, and continue.
4. Confirm that the printer's bed is empty. The print starts.
5. Follow the upload and print progress in the app. Cancel if needed.

**Update a profile**

1. Tune the settings in desktop PrusaSlicer and export the config.
2. Upload the file as a new profile and enter its material and nozzle size, or replace an existing one.

## Requirements (v1)

### Input
- **IN-1** Upload an image of a drawing.
- **IN-2** Scan directly from a network scanner, when one is configured.
- **IN-3** Everything except IN-2 works without a scanner.

### Outlines
- **OUT-1** Detect drawn lines automatically. Each line becomes one outline.
- **OUT-2** Mark every outline as closed or open.
- **OUT-3** Edit, close and delete outlines.
- **OUT-4** Draw new outlines with the image as a background.
- **OUT-5** Set the scale from a drawn line of known length, or from two points and their real distance. A drawing without a scale asks for it first.
- **OUT-6** Save drawings with their vector outlines; browse, rename, reopen and delete them.

### Cutters
- **CUT-1** Generate a 3D model from an outline: a cutter around a closed one, or a knife along an open one. Outlines that touch become one cutter.
- **CUT-7** Connect outlines that don't touch into one cutter, with connectors that don't cut. The app suggests them and the user can change them.
- **CUT-2** Show the model in an interactive 3D preview.
- **CUT-3** Adjust the cutter's parameters and regenerate it.
- **CUT-4** Save cutters to a library; browse, rename, reopen and delete them.
- **CUT-5** Download the model as STL.
- **CUT-6** Regenerate models from the saved vector outlines when parameters or defaults change.

### Printing
- **PRT-1** Upload, edit, replace and delete PrusaSlicer profiles. Each has a name, a material and a nozzle size.
- **PRT-2** Slice a cutter on the server with a profile chosen by material and nozzle size, and show the estimates before printing. The app calls this "calculating the print".
- **PRT-3** Send the G-code to OctoPrint and start the print.
- **PRT-4** Show live print progress from OctoPrint.
- **PRT-5** Cancel a print from the app.
- **PRT-6** Without OctoPrint configured, slicing and G-code download still work.

## Not in v1

- Drawing without an image
- Imprint lines, stamps and tapered blades
- Correcting the perspective of photos
- Editing slicer settings in the app
- Print queue, or more than one printer
- User accounts, or access from the internet

See [roadmap.md](roadmap.md) for which of these may come later.
