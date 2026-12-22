# Printing

## Profiles

Profiles are tuned in desktop PrusaSlicer. The app only stores and uses them.

1. In PrusaSlicer, select the printer, filament and print settings.
2. Export with **File → Export → Export Config**.
3. Upload the `.ini` file to the app. Enter a name, the material and the nozzle size, for example "Fine", "PLA" and 0.4 mm. All three are required.

The material and the nozzle size are how the print wizard finds the profile. They are what the user entered: the app doesn't compare them with the config, and changing them doesn't change the G-code. Materials that differ only in upper and lower case are the same one.

On upload, the app:

- Checks that it is a complete config for a filament (FFF) printer, not a multi-preset config bundle.
- Rejects a config with `post_process` scripts, since PrusaSlicer would run them on the server.
- Removes print host addresses and API keys, which the app doesn't need.
- Turns off `binary_gcode`, because the app reads estimates from text G-code and OctoPrint may not accept the binary format.
- Slices a small test cutter, and shows PrusaSlicer's error if that fails.
- Reads the bed shape for the size check.

Replacing a profile creates a new revision, so past prints still show what they used. Uploading the same config again changes nothing. The name, material and nozzle size can be edited without a new revision.

### Versions

A profile from a newer desktop PrusaSlicer may not work the same on an older server version. The server's version is therefore pinned, and shown on the profiles page. The app warns when a config was exported by a different major or minor version.

## Slicing

The backend runs the PrusaSlicer command line as a subprocess, in outline:

```text
prusa-slicer --export-gcode --load profile.ini --output cutter.gcode cutter.stl
```

- The cutter must fit the bed of the chosen profile, and is centred on it. If it doesn't fit, slicing fails with an error giving both sizes. The cutter stays in the library and can be sliced later with a profile for a bigger printer.
- Slicing succeeded only if the exit code is 0 **and** a new, non-empty G-code file exists. PrusaSlicer can exit with 0 without writing anything; its output is then shown as the error. See the [test results](prusaslicer-docker.md#what-the-app-must-handle).
- One slicing job runs at a time, with a 5 minute limit.
- Arguments are passed as a list, never through a shell.
- G-code is reused when the same model, profile revision and PrusaSlicer version have been sliced before.
- A slice interrupted by a restart becomes failed and isn't started again by itself, in case slicing caused the restart.
- The estimated print time and filament use are read from the G-code and shown in the wizard.
- If the cutter or profile changes while the wizard is open, the print must be calculated again, so that the user prints what they have checked.
- The G-code that was calculated last can be downloaded under **More options**, as long as it isn't outdated.

## OctoPrint

Configured on the server with a URL and an API key. The key is never sent to the browser.

| Purpose | Call |
|---|---|
| Upload and start | `POST /api/files/local` with `print=true` |
| Start an uploaded file | `POST /api/files/local/{path}` with the `select` command and `print: true` |
| Printer state | `GET /api/printer` |
| Progress | `GET /api/job` |
| Outcome | `GET /api/files/local/{path}`, where `prints.last` tells whether the last print of the file succeeded |
| Cancel | `POST /api/job` with the `cancel` command |

Tested with OctoPrint 2.0.3 and its virtual printer. It still offers the 1.x API, which the app uses. `completion` is 0–100, and is empty again after a cancelled print.

Files are uploaded to the folder `cutter-slicer` and stay there after the print. The API key needs permission to upload files, print, and see the state.

If the upload response shows that printing didn't start (`effectivePrint` is false), the print fails with a clear message, unless the printer was off. See below.

### Starting

The user must confirm that the bed is clear for every print. The app can't see the bed, and starting on top of an old print can damage the printer.

The app checks that OctoPrint answers and the printer isn't busy before slicing, and again before uploading. There is no queue: if the printer is busy, the app says so. The sliced G-code stays available for the next attempt.

### Turning the printer on

A print can be sent while the printer is off. The app doesn't control the power itself: the [PSU Control](https://github.com/kantlivelong/OctoPrint-PSUControl) plugin of OctoPrint turns the printer on when it sees an upload with `print=true`. In the plugin's settings, turn on:

- Turning on for an API upload and print (`turnOnWhenApiUploadPrint`).
- Connecting when powered on (`connectOnPowerOn`), unless OctoPrint connects by itself.

The plugin doesn't wait until the printer is connected, so OctoPrint may store the file without printing it. The app then waits up to a minute for the connection and starts the file. The print stays in `uploading` meanwhile, and can be cancelled. If the printer doesn't connect, for example because the plugin isn't installed, the print fails with a message that says so.

## Print states

```mermaid
stateDiagram-v2
    [*] --> slicing
    slicing --> uploading
    uploading --> printing
    printing --> done
    slicing --> failed
    uploading --> failed
    printing --> failed
    slicing --> cancelled
    uploading --> cancelled
    printing --> cancelled
```

| State | Shown to the user |
|---|---|
| `slicing` | Activity indicator |
| `uploading` | Activity indicator |
| `printing` | Percentage, elapsed and remaining time; also "paused" if paused in OctoPrint |
| `done` | Finished, with total time |
| `failed` | Reason in plain words, with technical details to expand |
| `cancelled` | Cancelled |

## Progress

While a print is active, the backend polls OctoPrint every 2 seconds and pushes changes to all open browsers. Browsers never contact OctoPrint.

- **OctoPrint unreachable:** the print stays in `printing`, and progress shows as unknown with the time of the last update. It isn't marked as failed, because the printer is probably still working.
- **Interrupted upload:** if the connection breaks while sending, the app looks for the print in OctoPrint before calling it `failed`.
- **Cancelling while OctoPrint is unreachable:** the app keeps trying, and shows the print as being cancelled until OctoPrint confirms it.
- **Backend restart:** a print in `printing` resumes polling. One in `slicing` or `uploading` becomes `failed`, unless OctoPrint is already printing its file.
- **Changed in OctoPrint:** each upload has a unique file name, so the app can tell its own job from others, and never cancels another one. OctoPrint's record for the file tells how the print ended, even if that happened while the app was off. If its job was cancelled there, the print becomes `cancelled`. If the outcome can't be determined, it becomes `failed` with the reason "outcome unknown".
