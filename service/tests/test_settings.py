"""Tests for custom model directory config, settings validation, and system info."""
import importlib
import json
import os
import shutil
import subprocess
from collections import namedtuple
from pathlib import Path

import pytest

from localai_service import config, settings, system

DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])


@pytest.fixture
def env(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    library_dir = data_dir / "library"
    default_models = tmp_path / "default_models"
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "LIBRARY_DIR", library_dir)
    monkeypatch.setattr(config, "DEFAULT_MODELS_DIR", default_models)
    monkeypatch.setattr(config, "MODELS_DIR", default_models)
    system._windows_vram_gb.cache_clear()
    return tmp_path, data_dir, default_models


def test_default_models_dir_is_ready_even_before_creation(env):
    _, _, default_models = env
    assert not default_models.exists()
    assert config.models_dir_ready() is True
    pub = settings.public()
    assert pub["modelsDir"] == str(default_models)
    assert pub["defaultModelsDir"] == str(default_models)
    assert pub["modelsDirReady"] is True


def test_switch_custom_models_dir_and_restore_default(env):
    tmp_path, data_dir, default_models = env
    # Existing file in default dir must not be moved on switch.
    default_models.mkdir(parents=True)
    existing = default_models / "keep.bin"
    existing.write_bytes(b"ok")

    custom = tmp_path / "custom_models"
    custom.mkdir()

    settings.update({"modelsDir": str(custom)})
    assert config.MODELS_DIR == custom.resolve()
    assert config.models_dir_ready() is True
    assert (custom / config.MODELS_MARKER).is_file()
    assert existing.exists()
    assert not (custom / "keep.bin").exists()

    pub = settings.public()
    assert pub["modelsDir"] == str(custom.resolve())
    assert pub["defaultModelsDir"] == str(default_models)
    assert pub["modelsDirReady"] is True

    saved = json.loads((data_dir / "settings.json").read_text(encoding="utf-8"))
    assert saved["modelsDir"] == str(custom.resolve())

    # Empty string restores default immediately.
    settings.update({"modelsDir": ""})
    assert config.MODELS_DIR == default_models
    assert config.models_dir_ready() is True
    assert settings.public()["modelsDir"] == str(default_models)
    assert settings.load()["modelsDir"] == ""


def test_tilde_expansion(env, monkeypatch):
    tmp_path, _, _ = env
    fake_home = tmp_path / "home"
    target = fake_home / "my-models"
    target.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(fake_home))

    settings.update({"modelsDir": "~/my-models"})
    assert config.MODELS_DIR == target.resolve()
    assert (target / config.MODELS_MARKER).is_file()
    assert config.models_dir_ready() is True


def test_custom_dir_disappears_or_loses_marker_never_falls_back(env):
    tmp_path, _, default_models = env
    custom = tmp_path / "nas_models"
    custom.mkdir()
    settings.update({"modelsDir": str(custom)})
    assert config.models_dir_ready() is True

    # Removing marker file marks dir not ready without falling back.
    (custom / config.MODELS_MARKER).unlink()
    assert config.MODELS_DIR == custom.resolve()
    assert config.MODELS_DIR != default_models
    assert config.models_dir_ready() is False
    assert settings.public()["modelsDirReady"] is False
    assert settings.public()["modelsDir"] == str(custom.resolve())

    # Removing directory altogether still keeps custom path and stays not ready.
    shutil.rmtree(custom)
    assert config.MODELS_DIR == custom.resolve()
    assert config.models_dir_ready() is False
    assert settings.public()["modelsDirReady"] is False


def test_restart_reads_saved_models_dir_over_env_and_keeps_missing(tmp_path, monkeypatch):
    data_dir = tmp_path / "restart_data"
    env_models = tmp_path / "env_models"
    custom = tmp_path / "saved_custom"
    data_dir.mkdir()
    custom.mkdir()
    (custom / config.MODELS_MARKER).write_text("ok", encoding="utf-8")
    (data_dir / "settings.json").write_text(json.dumps({"modelsDir": str(custom)}), encoding="utf-8")

    orig = (config.DATA_DIR, config.LIBRARY_DIR, config.DEFAULT_MODELS_DIR, config.MODELS_DIR)
    try:
        monkeypatch.setenv("LOCALAI_DATA_DIR", str(data_dir))
        monkeypatch.setenv("LOCALAI_MODELS_DIR", str(env_models))
        importlib.reload(config)
        assert config.DEFAULT_MODELS_DIR == env_models.resolve()
        assert config.MODELS_DIR == custom.resolve()
        assert config.models_dir_ready() is True

        # Restart with custom directory gone: must stay on missing custom path, not fall back.
        shutil.rmtree(custom)
        importlib.reload(config)
        assert config.MODELS_DIR == custom.resolve()
        assert config.models_dir_ready() is False
    finally:
        config.DATA_DIR, config.LIBRARY_DIR, config.DEFAULT_MODELS_DIR, config.MODELS_DIR = orig


def test_invalid_models_dir_rejected_atomically(env):
    tmp_path, data_dir, default_models = env
    settings.update({"language": "zh"})

    # Relative path
    with pytest.raises(ValueError):
        settings.update({"language": "fr", "modelsDir": "relative/models"})
    assert settings.get("language") == "zh"
    assert config.MODELS_DIR == default_models

    # Nonexistent path
    with pytest.raises(ValueError):
        settings.update({"language": "en", "modelsDir": str(tmp_path / "does_not_exist")})
    assert settings.get("language") == "zh"

    # Regular file instead of directory
    file_path = tmp_path / "not_a_dir"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        settings.update({"language": "en", "modelsDir": str(file_path)})
    assert settings.get("language") == "zh"

    # Non-string type
    with pytest.raises(ValueError):
        settings.update({"modelsDir": 12345})

    # Read-only directory
    readonly = tmp_path / "readonly_dir"
    readonly.mkdir()
    readonly.chmod(0o555)
    try:
        if os.geteuid() != 0:
            with pytest.raises(ValueError):
                settings.update({"language": "en", "modelsDir": str(readonly)})
            assert settings.get("language") == "zh"
            assert not (readonly / config.MODELS_MARKER).exists()
            assert config.MODELS_DIR == default_models
    finally:
        readonly.chmod(0o755)

    # Confirm settings.json was never polluted with invalid modelsDir
    saved = json.loads((data_dir / "settings.json").read_text(encoding="utf-8"))
    assert saved["modelsDir"] == ""


def test_language_accepts_fr(env):
    settings.update({"language": "fr"})
    assert settings.get("language") == "fr"
    assert settings.public()["language"] == "fr"


def test_system_info_vram_non_windows(env, monkeypatch):
    monkeypatch.setattr(config, "IS_WINDOWS", False)
    monkeypatch.setattr(system, "memory_gb", lambda: 32.0)
    monkeypatch.setattr(system, "_chip", lambda: "Apple M4")
    called = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: called.append(a))
    assert system.vram_gb() is None
    assert system.info()["vramGb"] is None
    assert called == []


def test_system_info_vram_windows_multi_gpu_cached(env, monkeypatch):
    monkeypatch.setattr(config, "IS_WINDOWS", True)
    monkeypatch.setattr(system, "memory_gb", lambda: 32.0)
    monkeypatch.setattr(system, "_chip", lambda: "NVIDIA RTX 4090")
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout="8192\n24576\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert system.info()["vramGb"] == 24.0
    assert system.info()["vramGb"] == 24.0
    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd[0] == "nvidia-smi"
    assert "--query-gpu=memory.total" in cmd
    assert kwargs["timeout"] == 5
    assert kwargs["creationflags"] == 0x08000000


def test_system_info_vram_windows_failure_returns_none(env, monkeypatch):
    monkeypatch.setattr(config, "IS_WINDOWS", True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: (_ for _ in ()).throw(FileNotFoundError("no nvidia-smi")))
    assert system.vram_gb() is None

    system._windows_vram_gb.cache_clear()
    monkeypatch.setattr(
        subprocess, "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="err"),
    )
    assert system.vram_gb() is None


def test_system_info_disk_target_follows_models_dir_readiness(env, monkeypatch):
    tmp_path, data_dir, _ = env
    data_dir.mkdir(parents=True)
    custom = tmp_path / "ext_models"
    custom.mkdir()
    settings.update({"modelsDir": str(custom)})

    seen = []

    def fake_usage(path):
        seen.append(Path(path))
        if Path(path) == custom.resolve():
            return DiskUsage(total=500 * 1024**3, used=100 * 1024**3, free=400 * 1024**3)
        return DiskUsage(total=200 * 1024**3, used=150 * 1024**3, free=50 * 1024**3)

    monkeypatch.setattr(shutil, "disk_usage", fake_usage)

    # Ready: uses custom models dir volume.
    info_ready = system.info()
    assert info_ready["modelsDirReady"] is True
    assert info_ready["diskFreeGb"] == 400.0
    assert seen[-1] == custom.resolve()

    # Not ready (marker removed): falls back to DATA_DIR volume for disk stats.
    (custom / config.MODELS_MARKER).unlink()
    info_not_ready = system.info()
    assert info_not_ready["modelsDirReady"] is False
    assert info_not_ready["diskFreeGb"] == 50.0
    assert seen[-1] == data_dir


def test_audio_engine_uses_the_graphics_card():
    both = 'available_devices=3\nVulkan:0 "Intel(R) Graphics" [IGPU]\nVulkan:1 "NVIDIA GeForce RTX 5090 D" [GPU]\nCPU:0 "Intel" [CPU]\n'
    assert system.pick_audio_device(both) == "1"
    assert system.pick_audio_device('Vulkan:0 "Intel(R) Graphics" [IGPU]\nCPU:0 "x" [CPU]') == "0"
    assert system.pick_audio_device("") == "0"


def test_newer_mlx_only_on_new_macos(tmp_path):
    assert config._newer_mlx("26.3", tmp_path) is None  # not bundled
    (tmp_path / "mlx-macos26").mkdir()
    assert config._newer_mlx("26.3", tmp_path) == tmp_path / "mlx-macos26"
    assert config._newer_mlx("15.6.1", tmp_path) is None
    assert config._newer_mlx("", tmp_path) is None
