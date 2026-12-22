from dataclasses import dataclass
from hashlib import file_digest
from typing import BinaryIO

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.datastructures import UploadFile

MAX_FILES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 24_000_000
MEDIA_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png"}
# The zero-length end chunk has a fixed type and CRC.
PNG_END = bytes.fromhex("00000000 49454e44 ae426082")


@dataclass
class InspectionImage:
    body: BinaryIO
    media_type: str
    input_hash: str


def prepare_image(upload: UploadFile, output: BinaryIO) -> InspectionImage:
    if upload.size is None or upload.size > MAX_FILE_BYTES:
        raise HTTPException(413, "Each photograph must be 10 MiB or smaller.")
    if not upload.size:
        raise HTTPException(422, "A selected photograph is empty.")
    raw = upload.file
    digest = file_digest(raw, "sha256").hexdigest()
    raw.seek(0)
    media_type = sanitize_image(raw, output, upload.content_type)
    return InspectionImage(output, media_type, digest)


def sanitize_image(raw: BinaryIO, output: BinaryIO, content_type: str | None) -> str:
    """Decode and re-encode a size-bounded upload or stored inspection image."""
    try:
        with Image.open(raw) as image:
            fmt = image.format
            if fmt not in MEDIA_TYPES:
                raise HTTPException(415, "Select JPEG or PNG photographs.")
            media_type = MEDIA_TYPES[fmt]
            if content_type not in (
                None,
                "",
                "application/octet-stream",
                media_type,
            ):
                raise HTTPException(
                    415, "A photograph's file type does not match its contents."
                )
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(
                    413, "Each photograph must be 24 megapixels or smaller."
                )
            if getattr(image, "is_animated", False):
                raise HTTPException(415, "Select a still JPEG or PNG photograph.")
            image.verify()
            if fmt == "PNG":
                # Pillow stops verifying when it encounters the IEND header.
                raw.seek(-len(PNG_END), 2)
                if raw.read() != PNG_END:
                    raise HTTPException(422, "A photograph is damaged or incomplete.")
        raw.seek(0)
        with Image.open(raw) as image:
            image.load()
            # Apply camera orientation before dropping EXIF/GPS, ICC and PNG text.
            with ImageOps.exif_transpose(image) as clean:
                # Preserve PNG pixel modes and tRNS transparency, including
                # indexed and 16-bit grayscale images, without copying metadata.
                transparency = clean.info.get("transparency")
                clean.info.clear()
                options = {"quality": 95} if fmt == "JPEG" else {}
                if fmt == "PNG" and transparency is not None:
                    options["transparency"] = transparency
                clean.save(output, format=fmt, **options)
    except Image.DecompressionBombError:
        raise HTTPException(
            413, "Each photograph must be 24 megapixels or smaller."
        ) from None
    except UnidentifiedImageError:
        raw.seek(0)
        signature = raw.read(8)
        if signature.startswith((b"\xff\xd8", b"\x89PNG")):
            raise HTTPException(422, "A photograph is damaged or incomplete.") from None
        raise HTTPException(415, "Select JPEG or PNG photographs.") from None
    except (OSError, SyntaxError, ValueError, OverflowError):
        raise HTTPException(422, "A photograph is damaged or incomplete.") from None

    output.seek(0)
    return media_type
