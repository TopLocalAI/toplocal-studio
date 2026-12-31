"""Paths and runtime settings.

Every location can be overridden with an environment variable so the packaged app
(Tauri sidecar) and the development checkout share the same code. The defaults point
at the development checkout.
"""
import json
import os
import platform
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_DIR = PACKAGE_DIR.parent.parent
MODELS_MARKER = ".toplocal-models"


def _path(env: str, default: Path) -> Path:
    value = os.environ.get(env)
    return Path(value).expanduser().resolve() if value else default


def _load_saved_models_dir(data_dir: Path) -> Path | None:
    # Read settings.json directly so config does not import settings (circular import).
    try:
        data = json.loads((data_dir / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    raw = data.get("modelsDir") if isinstance(data, dict) else None
    if not isinstance(raw, str) or not raw.strip():
        return None
    path = Path(raw.strip()).expanduser()
    try:
        return path.resolve()
    except OSError:
        return path


DATA_DIR = _path("LOCALAI_DATA_DIR", REPO_DIR / "runtime" / "app-data")
LIBRARY_DIR = DATA_DIR / "library"
DEFAULT_MODELS_DIR = _path("LOCALAI_MODELS_DIR", REPO_DIR / "models")
MODELS_DIR = _load_saved_models_dir(DATA_DIR) or DEFAULT_MODELS_DIR
ASSETS_DIR = PACKAGE_DIR / "assets"


def set_models_dir(path: Path | str | None) -> Path:
    """Switch MODELS_DIR at runtime; None or empty restores DEFAULT_MODELS_DIR."""
    global MODELS_DIR
    if path is None or (isinstance(path, str) and not path.strip()):
        MODELS_DIR = DEFAULT_MODELS_DIR
    else:
        resolved = Path(path).expanduser()
        try:
            resolved = resolved.resolve()
        except OSError:
            pass
        MODELS_DIR = resolved
    return MODELS_DIR


def _is_default_models_dir() -> bool:
    if MODELS_DIR == DEFAULT_MODELS_DIR:
        return True
    try:
        return MODELS_DIR.resolve() == DEFAULT_MODELS_DIR.resolve()
    except OSError:
        return False


def models_dir_ready() -> bool:
    """Default dir is always ready; a custom dir must exist and carry its marker file."""
    if _is_default_models_dir():
        return True
    try:
        return MODELS_DIR.is_dir() and (MODELS_DIR / MODELS_MARKER).is_file()
    except OSError:
        return False


def existing_ancestor(path: Path) -> Path:
    """Nearest existing directory at or above `path`, for disk_usage before first mkdir."""
    cur = path
    while not cur.is_dir():
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    return cur

# Native engines. audio.cpp resolves its bundled VAD assets relative to its checkout,
# so it runs with that directory as the working directory.
IS_MAC = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"

AUDIOCPP_ROOT = _path("LOCALAI_AUDIOCPP_ROOT", REPO_DIR / "music" / "audio.cpp-latest")
AUDIOCPP_CLI = _path("LOCALAI_AUDIOCPP_CLI", AUDIOCPP_ROOT / "build" / "macos-metal-release" / "bin" / "audiocpp_cli")
LLAMA_COMPLETION = _path("LOCALAI_LLAMA_COMPLETION", REPO_DIR / "engines" / "llama.cpp" / "build" / "bin" / "llama-completion")
MFLUX_BIN = _path("LOCALAI_MFLUX_BIN", REPO_DIR / "image" / "mflux-venv" / "bin")
LTX_BIN = _path("LOCALAI_LTX_BIN", REPO_DIR / "video" / "ltx-2-mlx" / ".venv" / "bin" / "ltx-2-mlx")
SDCPP_CLI = _path("LOCALAI_SDCPP_CLI", REPO_DIR / "image" / "stable-diffusion.cpp" / "build" / "bin" / "sd-cli")
# Image and video engine family: MLX (mflux, ltx-2-mlx) on Apple Silicon, stable-diffusion.cpp
# (Vulkan/CUDA) everywhere else. LOCALAI_DIFFUSION_ENGINE=sdcpp exercises the Windows path on a Mac.
DIFFUSION_ENGINE = os.environ.get("LOCALAI_DIFFUSION_ENGINE") or ("mlx" if IS_MAC else "sdcpp")
# Packaged app: mflux and ltx-2-mlx live in the same runtime as this service and are
# started through localai_service.entry instead of per-venv bin/ wrappers.
BUNDLED = os.environ.get("LOCALAI_BUNDLED") == "1"


def _newer_mlx(version: str, runtime: Path) -> Path | None:
    """The mlx build for macOS 26 and later, if this system can use it (see packaging/build_runtime.sh)."""
    major = version.split(".")[0]
    path = runtime / "mlx-macos26"
    return path if major.isdigit() and int(major) >= 26 and path.is_dir() else None


if BUNDLED and IS_MAC:
    # sys.prefix is <app>/Contents/Resources/runtime/python; only the engine subprocesses read PYTHONPATH.
    if _mlx := _newer_mlx(platform.mac_ver()[0], Path(sys.prefix).parent):
        os.environ["PYTHONPATH"] = str(_mlx)


def engine_cmd(script: str) -> list:
    """Command prefix for a Python engine CLI (mflux-*, ltx-2-mlx)."""
    if BUNDLED:
        return [sys.executable, "-m", "localai_service.entry", script]
    if script == "ltx-2-mlx":
        return [LTX_BIN]
    return [MFLUX_BIN / script]
UPLOADS_DIR = DATA_DIR / "uploads"
FFMPEG = os.environ.get("LOCALAI_FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("LOCALAI_FFPROBE", "ffprobe")

HOST = "127.0.0.1"
PORT = int(os.environ.get("LOCALAI_PORT", "4318"))
# Shared secret between the desktop shell and this service. Empty disables the check
# (development only; the Tauri shell always sets it).
TOKEN = os.environ.get("LOCALAI_TOKEN", "")
ALLOWED_ORIGINS = {
    o.strip()
    for o in os.environ.get(
        "LOCALAI_ALLOWED_ORIGINS",
        "tauri://localhost,http://tauri.localhost,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if o.strip()
}

# GPU backend passed to audio.cpp; the Windows build ships the Vulkan binaries.
AUDIOCPP_BACKEND = os.environ.get("LOCALAI_GPU_BACKEND") or ("metal" if IS_MAC else "vulkan")


def ensure_dirs() -> None:
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
