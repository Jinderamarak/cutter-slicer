# Image to outline

## Input

- **Upload:** JPEG or PNG, up to 25 MB. EXIF rotation is applied. The original file is kept.
- **Scan:** one A4 page from the configured scanner, in colour at 300 DPI. See [architecture.md](architecture.md#scanner).

Best results come from a thin dark pen on plain white paper, scanned or photographed straight from above. The upload page should say so.

## Detection

Detection finds any drawn line and turns it into **one** path along the centre of the stroke. Users are expected to use a thin pen and correct mistakes in the editor, so there are no detection options in v1.

1. Convert to greyscale and even out the lighting.
2. Separate ink from paper with an adaptive threshold.
3. Remove specks, and dark lines along the image border left by scanners.
4. Thin each stroke to a one-pixel centreline.
5. Trace the centrelines into paths. Where lines cross or branch, split the path at the junction and drop very short spurs.
6. Join path ends that are closer than the gap tolerance (starting value: 2% of the image diagonal).
7. Simplify and lightly smooth the paths, keeping sharp corners.

After joining, a path whose ends meet is **closed**. Every other path is **open**.

A shape whose outline touches another line, such as a circle with a tail, must still yield the closed loop. The tail becomes a separate open outline, though both are selected together and become one cutter by default.

If nothing is found, the user still gets the editor with the image, and can draw by hand.

Running detection again replaces detected outlines, but keeps those the user has drawn or edited. A detected line that the user already has as an edited outline isn't added again.

## Editor

The image is the background, with outlines drawn on top.

| Action | Behaviour |
|---|---|
| Pan and zoom | Mouse and touch |
| Background | Show, hide or fade the image |
| Select | An outline with all lines that touch it, only one line, or several of these |
| Edit points | Move, add and delete points |
| Close | Join the two ends of an open outline with a straight line |
| Join | Connect the ends of two open outlines |
| Draw | Freehand or point by point; finishing near the start closes the outline |
| Connect | Add [connectors](cutter-geometry.md#connectors) between the selected shapes, or draw one by dragging from shape to shape. Its ends snap to lines |
| Delete | Remove selected outlines |
| Undo / redo | For all edits in the current session |

Lines that touch [become one cutter](cutter-geometry.md#lines-that-touch), so a click selects all of them. Alt-click, or **Only this line** after a click, selects a single one, to edit its points or to make a cutter from it alone. Cutters are made from what is selected: lines that touch in the drawing, but only through one that isn't selected, become separate cutters.

When several shapes that don't touch are selected, the editor offers to make a cutter from each, or to **connect them into one cutter**. A connector touches the shapes it connects, so they are then selected together. A click on a connector selects only the connector, to move or delete it.

Closed and open outlines differ in colour **and** line style, and connectors are wide bands. Both can be made into cutters. For an open outline, the editor explains that it gives a knife along the line, and offers **Close** for cutting out a shape instead.

A closed outline that crosses itself is marked invalid at the crossing, and can't be generated until it is fixed. An open one may cross itself.

## Calibration

A drawing without a scale opens in a calibration wizard, and the rest of the editor follows once the scale is set. **Recalibrate**, under **More options**, opens it again.

1. The user marks a known length in one of two ways:
   - **Pick a line:** click a detected line, such as one drawn on the paper for this purpose. Its two farthest points become the ends, because a detected line usually has more than two points and may be slightly bent.
   - **Place two points** anywhere on the image, zooming in for precision.

   The ends can be dragged to adjust them.
2. They enter the real distance between the ends in mm. The browser remembers it for the next drawing.
3. The app stores `mm_per_px = distance_mm / distance_px`, and shows the width and height of the selected outline in mm.

- Points must be at least 20 px apart and the distance greater than zero.
- Scans get a starting scale from the scan resolution, so they skip the wizard. Calibration can override it.
- A detected line follows the middle of the pen stroke, so its ends can be about half a pen width inside the ink.
- Uploads have no scale until calibrated, even if the file contains a DPI value, because that value is often wrong.
- A cutter can't be generated without a scale.

The two points can mark anything: a ruler in the photo, or two points on the drawing itself. The second option is how a user sets the size they want to cut: to make a circle 80 mm wide, mark its left and right edges and enter 80.

The scale applies to the whole drawing, so all its outlines resize together. Cutters already made from it keep their size.

A photo taken at an angle is distorted, and calibration can't fix that.
