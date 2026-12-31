"""User settings persisted in DATA_DIR/settings.json."""
import json
import os
import uuid
from pathlib import Path

from . import config

DEFAULTS = {"mirror": "huggingface", "hfToken": "", "language": "zh", "modelsDir": ""}
LANGUAGES = ("zh", "en", "fr")


def _path() -> Path:
    return config.DATA_DIR / "settings.json"


def load() -> dict:
    try:
        return {**DEFAULTS, **json.loads(_path().read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def _validate_models_dir(raw) -> Path | None:
    """Validate a custom models directory; returns None to restore the default."""
    from .i18n import tr

    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if not isinstance(raw, str):
        raise ValueError(tr("模型目录路径无效"))
    expanded = Path(raw.strip()).expanduser()
    if not expanded.is_absolute():
        raise ValueError(tr("模型目录必须是绝对路径"))
    if not expanded.exists():
        raise ValueError(tr("所选目录不存在"))
    if not expanded.is_dir():
        raise ValueError(tr("所选路径不是文件夹"))
    resolved = expanded.resolve()
    probe = resolved / f".toplocal-write-test-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    try:
        probe.write_text("", encoding="utf-8")
        probe.unlink()
    except OSError:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
        raise ValueError(tr("所选目录没有写入权限"))
    return resolved


def update(values: dict) -> dict:
    from .i18n import tr

    data = load()
    has_models_dir = "modelsDir" in values
    target_models_dir: Path | None = None
    if has_models_dir:
        target_models_dir = _validate_models_dir(values["modelsDir"])
        try:
            default_resolved = config.DEFAULT_MODELS_DIR.resolve()
        except OSError:
            default_resolved = config.DEFAULT_MODELS_DIR
        if target_models_dir is not None and target_models_dir == default_resolved:
            target_models_dir = None

    if values.get("mirror") in ("huggingface", "hf-mirror"):
        data["mirror"] = values["mirror"]
    if values.get("language") in LANGUAGES:
        data["language"] = values["language"]
    if "hfToken" in values:
        data["hfToken"] = str(values["hfToken"]).strip()[:200]

    if has_models_dir:
        if target_models_dir is None:
            data["modelsDir"] = ""
        else:
            marker = target_models_dir / config.MODELS_MARKER
            try:
                marker.write_text("TopLocal Studio models directory\n", encoding="utf-8")
            except OSError:
                raise ValueError(tr("所选目录没有写入权限"))
            data["modelsDir"] = str(target_models_dir)

    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)  # holds an access token
    except OSError:
        pass
    if has_models_dir:
        config.set_models_dir(target_models_dir)
    return data


def public() -> dict:
    data = load()
    return {
        "mirror": data["mirror"],
        "hasHfToken": bool(data["hfToken"]),
        "language": data["language"],
        "modelsDir": str(config.MODELS_DIR),
        "defaultModelsDir": str(config.DEFAULT_MODELS_DIR),
        "modelsDirReady": config.models_dir_ready(),
    }
