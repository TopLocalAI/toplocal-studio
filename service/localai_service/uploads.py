"""User-provided inputs (images to edit or animate, audio to transcribe, voices to clone).

Inputs are referenced in job params either as {"upload": "<id>"} or as
{"library": "<job id>", "file": "<name>"} for an earlier result.
"""
import io
import re
import uuid
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

from . import config
from .i18n import tr
from .jobs import JobFailed

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif", ".bmp"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".mp4", ".mov", ".mkv", ".webm", ".amr"}
MAX_BYTES = 2 * 1024**3
UPLOAD_ID = re.compile(r"^[0-9a-f]{16}$")
JOB_ID = re.compile(r"^[0-9a-f]{12}$")
FILE_NAME = re.compile(r"^[\w.-]+$")
_HEIF_REGISTERED = False


def _register_heif() -> None:
    global _HEIF_REGISTERED
    if not _HEIF_REGISTERED:
        import pillow_heif
        pillow_heif.register_heif_opener()
        _HEIF_REGISTERED = True


def _to_srgb(im: Image.Image) -> Image.Image:
    """Convert wide-gamut photos (iPhones save Display P3) so colors stay right without the profile."""
    icc = im.info.get("icc_profile")
    if not icc or im.mode not in ("RGB", "RGBA"):
        return im
    try:
        out = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
    except (ImageCms.PyCMSError, OSError, ValueError):
        return im
    out.info.pop("icc_profile", None)
    return out


def _to_rgb(im: Image.Image) -> Image.Image:
    """Flatten transparency onto white and return an in-memory sRGB image."""
    im = _to_srgb(im)
    if im.mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(bg, rgba).convert("RGB")
    return im.copy() if im.mode == "RGB" else im.convert("RGB")


def open_image(path: Path | str) -> Image.Image:
    """Open any supported image (including HEIC), apply EXIF orientation, and flatten to RGB."""
    _register_heif()
    with Image.open(path) as raw:
        raw.load()
        return _to_rgb(ImageOps.exif_transpose(raw))


def normalize_image(path: Path | str) -> tuple[Path, int, int]:
    """Validate an uploaded image; convert HEIC to JPEG and bake non-1 EXIF orientation into pixels."""
    _register_heif()
    p = Path(path)
    with Image.open(p) as raw:
        raw.load()
        fmt = (raw.format or "").upper()
        is_heic = p.suffix.lower() in {".heic", ".heif"} or fmt in {"HEIF", "HEIC"}
        orientation = raw.getexif().get(274, 1)
        if not is_heic and orientation == 1:
            return p, raw.width, raw.height
        transposed = ImageOps.exif_transpose(raw)
        w, h = transposed.size
        if is_heic:
            dest = p.with_suffix(".jpg")
            tmp = dest.with_name(f".{dest.name}.tmp")
            try:
                _to_rgb(transposed).save(tmp, format="JPEG", quality=95)
                tmp.replace(dest)
            finally:
                tmp.unlink(missing_ok=True)
            if dest != p:
                p.unlink(missing_ok=True)
            return dest, w, h
        # Keep the original format while dropping the now-applied EXIF orientation tag.
        save_fmt = fmt or {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP"}.get(
            p.suffix.lower(), "PNG"
        )
        save_im = _to_rgb(transposed) if save_fmt == "JPEG" else transposed
        kwargs = {"quality": 95} if save_fmt in {"JPEG", "WEBP"} else {}
        tmp = p.with_name(f".{p.name}.tmp")
        try:
            save_im.save(tmp, format=save_fmt, **kwargs)
            tmp.replace(p)
        finally:
            tmp.unlink(missing_ok=True)
        return p, w, h


def kind_of(filename: str) -> str | None:
    ext = Path(filename).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in AUDIO_EXT:
        return "audio"
    return None


def new_path(filename: str) -> tuple[str, Path]:
    upload_id = uuid.uuid4().hex[:16]
    ext = Path(filename).suffix.lower()
    return upload_id, config.UPLOADS_DIR / f"{upload_id}{ext}"


def find_upload(upload_id: str) -> Path | None:
    if not UPLOAD_ID.match(upload_id or ""):
        return None
    matches = list(config.UPLOADS_DIR.glob(f"{upload_id}.*"))
    return matches[0] if matches else None


def resolve(ref) -> Path:
    """Turn a job-param reference into a file path, or fail with a user-facing message."""
    if isinstance(ref, dict):
        if ref.get("upload"):
            path = find_upload(str(ref["upload"]))
            if path:
                return path
        elif ref.get("library") and ref.get("file"):
            job_id, name = str(ref["library"]), str(ref["file"])
            if JOB_ID.match(job_id) and FILE_NAME.match(name):
                path = config.LIBRARY_DIR / job_id / name
                if path.is_file():
                    return path
    raise JobFailed(tr("找不到输入文件，请重新选择"))
