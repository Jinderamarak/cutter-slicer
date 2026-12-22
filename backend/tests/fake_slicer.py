"""Stands in for PrusaSlicer. The file given as the first argument says how it behaves."""

import sys
import time
from pathlib import Path

if "--help" in sys.argv:
    print("PrusaSlicer-2.9.6+dfsg based on Slic3r")
    sys.exit()

behaviour = Path(sys.argv[1]).read_text()
print("10 => Processing triangulated mesh")
while behaviour == "wait":  # until told otherwise
    time.sleep(0.05)
    behaviour = Path(sys.argv[1]).read_text()
if behaviour == "silent":
    sys.exit()
if behaviour == "message":
    print("Something is wrong with the settings")
    sys.exit()
if behaviour == "crash":
    Path("cutter.gcode").write_text("half")
    print("It crashed")
    sys.exit(1)
if behaviour == "hang":
    time.sleep(60)
Path("cutter.gcode").write_text(
    "G1 X1\n"
    "; filament used [mm] = 1000.50\n"
    "; filament used [g] = 3.10\n"
    "; estimated printing time (normal mode) = 1h 2m 3s\n"
)
