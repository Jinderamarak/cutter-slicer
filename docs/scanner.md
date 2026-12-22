# Network scanning: findings

Tested on 2026-12-22 with the target flatbed scanner on the local network, from a plain Debian container in Docker Desktop on Windows.

**It works with eSCL.** The scanner is reachable from Docker by IP address, and returns a full A4 page as a JPEG over plain HTTP requests. No vendor driver, SANE or network discovery is needed.

**Decision for v1:** one adapter, eSCL, called directly from the backend.

## What the scanner offers

| Setting | Supported | v1 uses |
|---|---|---|
| Source | Flatbed (`Platen`) only, one page | `Platen` |
| Resolution | 200, 300 and 600 DPI | 300 |
| Colour | `RGB24`, `Grayscale8` | `RGB24` |
| Format | JPEG, PDF, raw | JPEG |
| Area | Up to 215.9 × 297 mm | A4 |

Desktop scanning programs may offer other resolutions, such as 100 DPI. Over eSCL, the scanner refused 100 DPI with `409`.

## Scan sequence

1. `GET /eSCL/ScannerCapabilities`: check that the settings we want are supported.
2. `GET /eSCL/ScannerStatus`: the state should be `Idle`.
3. `POST /eSCL/ScanJobs` with an XML `ScanSettings` body. The answer is `201`, with the job's address in the `Location` header.
4. `GET {job}/NextDocument`: the image.
5. `DELETE {job}` if the scan is abandoned.

An A4 page at 300 DPI took 14–16 s in colour and 10 s in greyscale. The image was 2480 × 3508 px, about 0.2 MB, and its JPEG header had the right DPI.

## What the adapter must handle

- **`503` means two things.** From `ScanJobs`, the scanner is busy. From `NextDocument`, the page isn't ready yet: retry every second, with an overall time limit of about 60 s.
- **Don't ask for the page too early.** On the first job after about 3 minutes of rest, asking 0.3 s after the start ended the job in 3 of 3 tries. `NextDocument` answered `404`, and `ScannerStatus` listed the job as `Completed` with `ImagesCompleted` 0, while the scanner stayed `Processing` for another 12 s. Asking after 2 s worked in 2 of 2. It also happened once right after another scan. The adapter waits 2 s before it asks, and if a job still ends like this, it starts one new job.
- **`404` or `410` for a job that is still running.** Not seen here, but other scanners are known to do it. The adapter keeps asking while `ScannerStatus` says that the job is running, and gives up after a few tries if the scanner is idle and doesn't list it.
- **A cancelled job answers `410`,** is listed as `Canceled`, and leaves the scanner `Idle` at once.
- **Busy after each page.** The scanner stays `Processing` for about 3 s after delivering the page. The adapter waits up to 60 s for it to be `Idle`. Even then, it refuses new jobs with `503` for about half a second, so the adapter tries again for up to 10 s.
- **Fetch once.** After the image is delivered, asking again gives `503`, not `404`. Stop after the first image instead of asking for more pages.
- **Always finish or cancel a job.** An abandoned job kept the scanner busy for about 30 s or more. `DELETE` freed it at once.
- **HTTPS with a self-signed certificate.** Over HTTP, the capabilities request redirects to HTTPS, while status and scan jobs work on both. Use HTTPS throughout, and skip certificate checks for the scanner only.
- **Old encryption.** Over HTTPS, the scanner only accepts TLS 1.2 with the RSA key exchange (`AES256-GCM-SHA384`). `curl` allows it, but Python's default settings refuse it with `SSLV3_ALERT_HANDSHAKE_FAILURE`, so the adapter uses OpenSSL's own cipher list.
- **`Location` is an absolute URL.** Use only its path, with the configured host.
- **Region units** are 1/300 inch whatever the resolution, so A4 is always 2480 × 3508.

## Progress

The scanner reports none. `NextDocument` answered `503` for 15 s, and then sent the whole page within 0.5 s, without a `Content-Length`. The job in `ScannerStatus` only says `Processing` until its page is complete. NAPS2 gets progress over eSCL only from other NAPS2 servers, through an extension of its own.

So the app estimates the progress from how long the last scan took.

## Effect on detection

The test scan had a dark line along one edge of the page and several small specks. Detection must ignore lines at the image border as well as remove specks.

## SANE as an alternative

SANE's generic `airscan` backend also scanned successfully from the container, with a fixed address and discovery turned off. It uses the same protocol here, so it would only add a system dependency. It stays an option for scanners without eSCL.

## Not tested

- 600 DPI, PDF and raw output
- Accuracy of the scale, by scanning a ruler
- Running on the Linux home server itself
