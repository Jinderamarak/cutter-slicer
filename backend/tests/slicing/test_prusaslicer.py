"""Profile checks and G-code reading, and real runs where PrusaSlicer is installed."""

import os
import shutil
import sys
from pathlib import Path

import pytest

from cutter_slicer.cutters import geometry
from cutter_slicer.cutters.geometry import Line, Parameters
from cutter_slicer.slicing.prusaslicer import (
    Estimates,
    Slicer,
    SlicerError,
    check_fits,
    read_estimates,
    read_profile,
)

PROFILE = Path(__file__).with_name("profile.ini").read_bytes()
REAL = os.environ.get("PRUSA_SLICER") or shutil.which("prusa-slicer")
real = pytest.mark.skipif(not REAL, reason="PrusaSlicer is not installed")


def changed(**settings):
    """The profile with some settings replaced, or removed if None."""
    lines = [
        line
        for line in PROFILE.decode().splitlines()
        if line.split(" = ")[0].strip(" =") not in settings
    ]
    lines += [f"{key} = {value}" for key, value in settings.items() if value is not None]
    return "\n".join(lines).encode()


def square(side):
    points = [(0, 0), (side, 0), (side, side), (0, side)]
    return geometry.generate([Line(points, closed=True)], 1, Parameters.with_overrides({})).stl


# --- Profiles ---


def test_read_profile():
    profile = read_profile(PROFILE)
    assert profile.slicer_version == "2.9.6"
    assert profile.bed == [(0, 0), (200, 0), (200, 200), (0, 200)]
    assert "layer_height = 0.3\n" in profile.config
    assert read_profile(b"\xef\xbb\xbf" + PROFILE.replace(b"\n", b"\r\n")) == profile
    assert read_profile(PROFILE.split(b"\n", 1)[1]).slicer_version is None


def test_unwanted_settings_are_removed():
    config = read_profile(
        changed(
            print_host="10.0.0.5",
            printhost_apikey="SECRET",
            printhost_password="SECRET",
            host_type="octoprint",
            binary_gcode="1",
            post_process='"";""',
        )
    ).config
    assert "host" not in config
    assert "SECRET" not in config
    assert "binary_gcode = 0\n" in config
    assert "post_process = \n" in config


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "not complete"),
        (b"\x89PNG\r\n\x1a\n\xff\xfe", "not a PrusaSlicer config"),
        (b"hello there", "not a PrusaSlicer config"),
        (b"x" * 3_000_000, "too large"),
        (b"[print:0.2 mm]\nlayer_height = 0.2\n", "bundle"),
        (changed(layer_height=None), "not complete"),
        (changed(printer_technology="SLA"), "resin"),
        (changed(post_process="/bin/sh evil.sh"), "post-processing"),
        (PROFILE + b"\npost_process = /bin/sh evil.sh\n", "not a PrusaSlicer config"),
        (changed(bed_shape="0x0"), "bed shape"),
        (changed(bed_shape="nonsense"), "bed shape"),
        (changed(bed_shape="0x0,nanx0,9x9"), "bed shape"),
    ],
)
def test_bad_profiles_are_rejected(data, message):
    with pytest.raises(SlicerError, match=message):
        read_profile(data)


def test_check_fits():
    centred = [(-90, -90), (90, -90), (90, 90), (-90, 90)]
    check_fits(square(170), centred)  # exactly 180 with the flange
    with pytest.raises(SlicerError, match=r"181\.0 × 181\.0 mm, and the bed is 180 × 180 mm"):
        check_fits(square(171), centred)
    # On a round bed the corners count, not only the width
    diamond = [(100, 0), (200, 100), (100, 200), (0, 100)]
    check_fits(square(85), diamond)
    with pytest.raises(SlicerError):
        check_fits(square(100), diamond)


# --- G-code ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "; filament used [mm] = 1.5, 2.5\n; filament used [g] = 0.00\n"
            "; estimated printing time (normal mode) = 1d 2h 3m 4s\n"
            "; estimated printing time (silent mode) = 9d\n",
            Estimates(93784, 4.0, None),
        ),
        ("G1 X1\n", Estimates(None, None, None)),
    ],
)
def test_read_estimates(tmp_path, text, expected):
    path = tmp_path / "a.gcode"
    path.write_text(text)
    assert read_estimates(path) == expected


# --- Running ---


def test_time_limit(tmp_path, settings, slicer_behaviour):
    slicer_behaviour.write_text("hang")
    with pytest.raises(SlicerError, match="longer than"):
        Slicer(settings.slicer).slice(b"", "", tmp_path / "a.gcode", seconds=0.5)
    assert not (tmp_path / "a.gcode").exists()


def test_missing_slicer(tmp_path):
    slicer = Slicer(["no-such-program"])
    assert slicer.version() is None
    with pytest.raises(SlicerError, match="isn't available"):
        slicer.slice(b"", "", tmp_path / "a.gcode")
    # A program that isn't PrusaSlicer
    assert Slicer([sys.executable]).version() is None


@real
def test_real_slicing(tmp_path):
    slicer = Slicer([REAL])
    assert slicer.version().startswith("2.")
    output = tmp_path / "a.gcode"
    slicer.slice(square(40), read_profile(changed(binary_gcode="1")).config, output)
    text = output.read_text()
    assert "\nG1 " in text
    estimates = read_estimates(output)
    assert 300 < estimates.print_seconds < 10_000
    assert estimates.filament_mm > 100

    # The part is centred on the 200 × 200 bed and has its full size
    extruding = [line.split() for line in text.splitlines() if line.startswith("G1 X")]
    moves = [w for w in extruding if len(w) > 2 and w[2][0] == "Y" and w[-1][0] == "E"]
    xs, ys = ([float(words[i][1:]) for words in moves] for i in (1, 2))
    skirt = 14  # at most this far around the part
    for values in (xs, ys):
        assert (min(values) + max(values)) / 2 == pytest.approx(100, abs=0.5)
        assert 49 < max(values) - min(values) < 50 + 2 * skirt


@real
@pytest.mark.parametrize(
    ("settings", "side", "message"),
    [
        ({"layer_height": "3"}, 40, "Layer height can't be greater"),
        ({"layer_height": "x"}, 40, "layer_height"),
        ({"bed_shape": "0x0,30x0,30x30,0x30"}, 40, "outside of the print volume"),
    ],
)
def test_real_errors_are_shown(tmp_path, settings, side, message):
    config = read_profile(changed(**settings)).config
    with pytest.raises(SlicerError, match=message):
        Slicer([REAL]).slice(square(side), config, tmp_path / "a.gcode")
    assert list(tmp_path.iterdir()) == []
