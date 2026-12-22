"""Checks uploaded images and makes the copies the app works with."""

import io
import warnings
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 120_000_000
MIN_SIDE = 50
# Bigger canvases fail on some phones. The editor stretches the copy to the full size.
DISPLAY_SIDE = 4000
THUMBNAIL_SIDE = 480

Image.MAX_IMAGE_PIXELS = MAX_PIXELS

EXTENSIONS = {"JPEG": "jpg", "PNG": "png"}


class ImageError(ValueError):
    """The upload can't be used. The message is shown to the user."""


@dataclass
class LoadedImage:
    image: Image.Image  # upright, RGB
    extension: str


def load_image(data: bytes) -> LoadedImage:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImageError("The image is larger than 25 MB.")
    try:
        with warnings.catch_warnings():
            # Our own pixel limit below replaces Pillow's warning.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data), formats=list(EXTENSIONS))
            extension = EXTENSIONS[image.format or ""]
            if image.width * image.height > MAX_PIXELS:
                raise ImageError("The image has too many pixels. Use one below 120 megapixels.")
            if min(image.size) < MIN_SIDE:
                raise ImageError("The image is too small.")
            image.load()
            image = ImageOps.exif_transpose(image)
    except ImageError:
        raise
    except Image.DecompressionBombError as error:
        raise ImageError("The image has too many pixels. Use one below 120 megapixels.") from error
    except UnidentifiedImageError as error:
        raise ImageError("Only JPEG and PNG images can be used.") from error
    except Exception as error:
        raise ImageError("The image is damaged and can't be read.") from error
    return LoadedImage(_to_rgb(image), extension)


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode.startswith("I"):  # 16-bit greyscale, which Pillow would clip
        image = Image.fromarray((np.asarray(image).astype(np.uint32) >> 8).astype(np.uint8))
    if image.has_transparency_data:
        image = image.convert("RGBA")
        paper = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(paper, image)
    return image.convert("RGB")


def as_jpeg(image: Image.Image, max_side: int, quality: int = 90) -> bytes:
    copy = image.copy()
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    copy.save(buffer, "JPEG", quality=quality)
    return buffer.getvalue()
