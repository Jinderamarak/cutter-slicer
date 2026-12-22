"""Everything the server says to the user.

The web app translates a message by its code, and shows the English text from here if it has no
translation. Technical details that go with a message aren't translated.
"""

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

# The translations are in frontend/src/i18n/locales/server.*.json, by the same codes and values.
# Saved messages keep their code, so don't use an old one for something else.
TEXTS = {
    "notFound": "Not found. It may have been deleted.",
    # Images
    "imageTooLarge": "The image is larger than 25 MB.",
    "imageTooManyPixels": "The image has too many pixels. Use one below 120 megapixels.",
    "imageTooSmall": "The image is too small.",
    "imageWrongFormat": "Only JPEG and PNG images can be used.",
    "imageDamaged": "The image is damaged and can't be read.",
    # Drawings
    "drawingHasCutters": "These cutters were made from this drawing: {names}. Delete them first.",
    "calibrationTooClose": "The two points are too close together. Place them further apart.",
    "detectionRunning": "Lines are being detected. Wait until that is finished.",
    "detectionAlreadyRunning": "Lines are already being detected.",
    "detectionFailed": "Lines could not be detected. You can still draw by hand.",
    "outlinesChanged": "The outlines were changed somewhere else.",
    # Cutters
    "bladeThickness": "Blade thickness",
    "totalHeight": "Total height",
    "flangeWidth": "Flange width",
    "flangeHeight": "Flange height",
    "parameterRange": "{name} must be between {min:g} and {max:g} mm.",
    "flangeTooNarrow": "The flange must be wider than the blade is thick.",
    "drawingWithoutSize": "The drawing has no size yet. Set it in the drawing first.",
    "outlineTooFewPoints": "The outline needs at least 3 points.",
    "outlineCrosses": "The outline crosses or touches itself. Correct it in the drawing.",
    "outlineTooThin": "Part of the outline is too thin. Correct it in the drawing.",
    "lineTooShort": "The line has no length. Draw a longer one.",
    "onlyConnectors": "Connectors don't cut anything. Select a shape as well.",
    "noSolidModel": "No solid model can be made from this outline. Try to simplify it.",
    "modelDamaged": "The model's file is damaged. Change and save a parameter to renew it.",
    "pieceSmall": "The cut is smaller than {size:g} mm. Check the size set in the drawing.",
    "notchNarrow": (
        "The outline has a notch so narrow that the blade walls on its two sides merge."
    ),
    "partNarrow": (
        "Part of the shape is narrower than {width:g} mm, so the material may get stuck or tear"
        " there."
    ),
    "lineClose": (
        "Parts of the line are less than {width:g} mm apart, so the blade walls may merge or the"
        " material may get stuck between them."
    ),
    # Profiles
    "configTooLarge": "The file is too large to be a PrusaSlicer config.",
    "configWrongFile": "This is not a PrusaSlicer config file.",
    "configBundle": (
        "This is a bundle of several presets. In PrusaSlicer, use File → Export → Export Config"
        " instead."
    ),
    "configResin": "This config is for a resin printer. Only filament printers work.",
    "configIncomplete": (
        "The config is not complete. In PrusaSlicer, select the printer, filament and print"
        " settings, then use File → Export → Export Config."
    ),
    "configScripts": (
        "The config runs post-processing scripts, which is not allowed on the server. Remove them"
        " in PrusaSlicer under Print Settings → Output options, and export again."
    ),
    "configNoBed": "The config has no usable bed shape.",
    "configTestFailed": "Calculating a small test print failed. {reason}",
    "configVersionUnknown": "The file doesn't say which PrusaSlicer version exported it.",
    "configVersionDiffers": (
        "Exported by PrusaSlicer {exported}, but the server uses {server}. Some settings may work"
        " differently."
    ),
    # Slicing
    "cutterTooLarge": (
        "The cutter doesn't fit the printer's bed. With its flange it is {width:.1f} ×"
        " {depth:.1f} mm, and the bed is {bedWidth:.0f} × {bedDepth:.0f} mm."
    ),
    "slicerMissing": "PrusaSlicer isn't available on the server.",
    "slicerTimeout": "Calculating the print took longer than {seconds:g} seconds.",
    "slicerReported": "PrusaSlicer reported: {output}",
    "slicerSilent": "PrusaSlicer stopped without an explanation.",
    "slicingStopped": "The server was stopped while calculating the print. Try again.",
    "slicingRestarted": "The server was restarted while calculating the print. Try again.",
    "slicingFailed": "The print couldn't be calculated because of a problem on the server.",
    # Printing
    "printerBusy": "The printer is busy with another print.",
    "printerOff": "The printer is off or disconnected. OctoPrint will try to turn it on.",
    "printerDidNotConnect": (
        "The printer didn't connect to OctoPrint. Check that it has power, and that PSU Control"
        " turns it on for uploads."
    ),
    "octoprintNoKey": "OCTOPRINT_API_KEY isn't set on the server.",
    "octoprintUnreachable": "OctoPrint can't be reached.",
    "octoprintCertificate": "The HTTPS certificate of OctoPrint isn't trusted.",
    "octoprintConnection": "The connection to OctoPrint failed.",
    "octoprintRefused": "OctoPrint refused the API key, or it lacks permissions.",
    "octoprintProblem": "OctoPrint reported a problem.",
    "octoprintWrongAnswer": "The answer didn't come from OctoPrint. Check OCTOPRINT_URL.",
    "octoprintNotSetUp": "OctoPrint isn't set up on the server.",
    "octoprintRemoved": "OctoPrint isn't set up any more. Outcome unknown.",
    "printRunning": "Another print is still running.",
    "printEnded": "This print has already ended.",
    "printRestarted": "The server was restarted while calculating the print.",
    "printNotStarted": (
        "OctoPrint received the file but didn't start the print. The printer may have become busy"
        " or disconnected, or the API key may not be allowed to print."
    ),
    "printUnclear": (
        "Sending the print to OctoPrint was interrupted, and it doesn't seem to have started."
        " Check the printer."
    ),
    "printInterrupted": "A problem on the server interrupted this. Check the printer.",
    "printUnknown": "Outcome unknown. Check the printer.",
    "printStopped": "The print stopped because of a problem with the printer or its connection.",
    # Scanning
    "scannerNotSetUp": "No scanner is set up on this server.",
    "scanRunning": "A scan is already running.",
    "scanNotSaved": "The scan couldn't be saved.",
    "scanStopped": "The scan was stopped.",
    "scanNoPage": "The scan was cancelled at the scanner, or it returned no page.",
    "scannerNoFlatbed": "The scanner has no flatbed that the app can use.",
    "scannerSettings": "The scanner doesn't offer the settings that the app needs.",
    "scannerRefused": "The scanner refused the scan settings.",
    "scannerCheck": "The scanner reports a problem. Check the scanner itself.",
    "scannerBusy": "The scanner is busy. Try again in a moment.",
    "scannerNotUnderstood": "The scanner's answer wasn't understood.",
    "scannerSlow": "The scanner took too long.",
    "scannerWrongAnswer": "The answer didn't come from an eSCL scanner. Check SCANNER_URL.",
    "scannerUnreachable": "The scanner can't be reached. Check that it's turned on.",
    "scannerInsecure": "The scanner answered, but a secure connection couldn't be made.",
    "scannerConnection": "The connection to the scanner failed.",
    "scannerUnsupported": "The scanner doesn't support eSCL, or SCANNER_URL is wrong.",
    "scannerProblem": "The scanner reported a problem.",
    "scannerBadImage": "The scanner sent an image that can't be read.",
}
Code = Literal[tuple(TEXTS)]


class Message(BaseModel):
    # None for old messages that were saved as text only
    code: Code | None
    # The values in the text, which can be messages too
    params: dict[str, Annotated["str | float | Message", Field(union_mode="left_to_right")]]
    text: Annotated[str, Field(description="In English, for when there is no translation")]

    def __str__(self) -> str:
        return self.text

    @model_validator(mode="before")
    @classmethod
    def read_saved(cls, value: Any) -> Any:
        """Accepts what the database has: JSON, or only the text if it's from an older version."""
        if not isinstance(value, str):
            return value
        if value.startswith("{"):
            saved = json.loads(value)
            return saved if saved["code"] in TEXTS else saved | {"code": None}
        code = next((code for code, text in TEXTS.items() if text == value), None)
        return {"code": code, "params": {}, "text": value}


def message(code: str, /, **params: "str | float | Message") -> Message:
    return Message(code=code, params=params, text=TEXTS[code].format(**params))


class UserError(Exception):
    """Something the user should know about, with technical details to expand if there are any."""

    def __init__(
        self,
        problem: str | Message,
        /,
        details: str | None = None,
        **params: "str | float | Message",
    ):
        self.message = problem if isinstance(problem, Message) else message(problem, **params)
        self.details = details
        super().__init__(self.message.text)
