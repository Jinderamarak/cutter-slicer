# Cutter geometry

One valid outline, or several that touch, plus a scale and parameters gives one watertight solid. A closed outline gives a cutter around the shape, an open one gives a knife that cuts along the line, and [lines that touch](#lines-that-touch) are combined. [Connectors](#connectors) combine lines that don't touch.

## Closed outline

```text
      cross-section of one wall, as printed

      inside │██│            ─┬─
  (cut piece)│██│ blade       │
             │██│             │ total height
             │██│             │
             │████████│ ─┬─   │
             │████████│  │ flange height
    ─────────┴────────┴──┴────┴─── print bed
             ├──┤ blade thickness
             ├────────┤ flange width
             ▲
             drawn line = inner face
```

- **The drawn line is the inner face of the blade**, so the cut piece has the size of the drawing. Blade and flange grow outward from it.
- Outward corners of the blade and flange are rounded, so the wall has the same thickness everywhere. The inner face keeps its sharp corners.
- The centre stays open, so the material can be seen and the cut piece pushed out.

## Open outline

```text
      cross-section, as printed

             │██│          ─┬─
             │██│ blade     │
             │██│           │ total height
             │██│           │
        │████████████│ ─┬─  │
        │████████████│  │ flange height
    ────┴────────────┴──┴───┴─── print bed
             ├──┤ blade thickness
        ├────────────┤ flange width
              ▲
              drawn line = middle of the blade
```

- **The drawn line is the middle of the blade**, and the flange is centred on it, since neither side is the inside.
- The ends are rounded, so the cut is half a blade thickness longer than the line at each end.
- The line may cross or touch itself. The walls join there.

## Lines that touch

Outlines that touch become one cutter, such as a wheel made of two circles and some spokes.

- Everything the lines enclose together is one piece. **Its outer edge is cut like a closed outline**, with the blade outside of the line, so the piece has the size of the drawing.
- **All other lines are cut like open outlines**, with the blade and flange centred on them. That goes for lines inside the piece, closed ones too, and for lines that stick out of it. Parts next to an inner line are therefore half a blade thickness smaller there.
- If the lines enclose nothing, all of them are centred.

Two outlines touch if they cross, or if an end of an open one is within 0.5% of the image diagonal of the other, about 1.8 mm on a scanned A4 page. Such an end is extended to the other line, and the cutter keeps the extended line.

## Connectors

Outlines that don't touch become separate cutters, even when one lies inside another. A connector makes one cutter of them: it is a line in the drawing that becomes a **strip as wide and as high as the flange, without a blade**. It holds the shapes together above the material and doesn't cut.

- Each group of lines that touch keeps its own blade, made as if it were a cutter of its own. **The blade of an inner shape is therefore outside of its line too.** The inner piece has the size of the drawing, and the hole in the piece around it is one blade thickness larger on every side.
- An end within the join distance of a line is extended to it. Other lines are never extended to a connector.
- The strip ends at the lines it connects, so it doesn't stick out into the openings behind them.
- Connectors don't count towards the size of the cut.

The app suggests connectors, and the user can move, delete or add some:

- A shape inside another gets up to three to the smallest shape around it, spread around it and as short as possible.
- Shapes side by side are linked along the shortest distances, each pair by two connectors if there is room.
- They avoid crossing other lines, unless there is no other way.
- Shapes that are already connected get no new ones.

## Printing position

All kinds print with the flange on the bed and the blade pointing up, without supports.

## Mirroring

The cutter is turned over between printing and use. Without correction, an asymmetric piece would come out reversed.

The model is therefore **mirrored left to right** compared with the drawing. The 3D preview opens in the position of use, blade down and seen from above, so it matches the drawing. The STL is saved in print position.

## Parameters

| Parameter | Default | Allowed |
|---|---|---|
| Blade thickness | 1.2 mm | 0.6–3 mm |
| Total height, including flange | 15 mm | 8–40 mm |
| Flange width, including the blade | 5 mm | 2–15 mm |
| Flange height | 2 mm | 1–5 mm |

Flange width must be greater than blade thickness. Defaults are starting values for modelling clay, to be tuned with test prints. Tougher materials are not a goal for v1.

The defaults must work with both 0.4 mm and 0.6 mm nozzles: 1.2 mm is about three lines from a 0.4 mm nozzle or two from a 0.6 mm one. A thinner blade cuts more cleanly, so this is the first value to tune.

Defaults, allowed ranges and warning limits are constants in one place in the backend, and the frontend reads them from the API. Changing a default also applies to existing cutters, except where the user set that parameter. See [architecture.md](architecture.md#data-model).

## Construction

1. Convert the outline from pixels to mm and flip the image's Y axis.
2. Mirror it.
3. Closed: offset it outward by the blade thickness and subtract the original. Open: offset the line by half the blade thickness to both sides. Several lines: split them where they meet, and for each group that touches treat the union of the areas it encloses as closed and the remaining lines as open. Join the results. This is the blade.
4. Do the same with the flange width, and add the connectors: the flange.
5. Extrude both from the bed, to total height and flange height, and join them.
6. Centre the model on the origin and place it on Z = 0.

## Checks

**Errors, no model is generated**
- A closed outline crosses itself, or an open one has no length.
- The drawing has no scale.
- A parameter is out of range.
- The result isn't a single watertight solid, for example because the lines neither touch nor are connected.
- Only connectors are chosen.

**Warnings, the user can continue**
- Closed: a notch is so narrow that the blade walls on its two sides merge, losing the detail.
- Closed: part of the shape is narrower than 3 mm, so the material may get stuck or tear.
- Open, or several lines: parts of them are so close that their blade walls merge, or leave a gap under 3 mm where the material may get stuck.
- The outline is smaller than 15 mm on its longest side, which often means wrong calibration.

Ordinary corners and crossings don't cause the first three warnings, but corners sharper than about 30° can, since they are just as narrow near the tip.

There is no upper size limit. Bed size depends on the profile, so it is checked when [slicing](printing.md#slicing). A cutter too big for today's printer can still be made and kept.
