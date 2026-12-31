"""Tests for model downloads: readiness guard, peak disk space, empty file list, remove."""
import asyncio
import json
import shutil
from collections import namedtuple
from pathlib import Path

import pytest

from localai_service import catalog, config, downloads

DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])
GB = 1024**3


@pytest.fixture
def env(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    library_dir = data_dir / "library"
    default_models = tmp_path / "models"
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "LIBRARY_DIR", library_dir)
    monkeypatch.setattr(config, "DEFAULT_MODELS_DIR", default_models)
    monkeypatch.setattr(config, "MODELS_DIR", default_models)
    return tmp_path, default_models


def _fake_model(sources=None):
    return {
        "id": "test.model",
        "sources": sources if sources is not None else [{"repo": "org/repo", "dest": "test"}],
    }


def test_download_not_ready_fails_without_mkdir(env, monkeypatch):
    tmp_path, _ = env
    missing_custom = tmp_path / "unmounted_nas" / "models"
    config.set_models_dir(missing_custom)
    assert config.models_dir_ready() is False

    list_called = False

    async def fail_list(session, source):
        nonlocal list_called
        list_called = True
        return []

    monkeypatch.setattr(downloads, "_list_files", fail_list)

    mgr = downloads.DownloadManager()
    dl = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl))

    assert dl.state == "error"
    assert "模型目录不可用" in dl.error
    assert not list_called
    assert not missing_custom.exists()
    assert not missing_custom.parent.exists()


def test_remove_not_ready_raises_download_error(env, monkeypatch):
    tmp_path, _ = env
    custom_no_marker = tmp_path / "no_marker"
    custom_no_marker.mkdir()
    config.set_models_dir(custom_no_marker)
    assert config.models_dir_ready() is False

    with pytest.raises(downloads.DownloadError, match="模型目录不可用"):
        downloads.remove("llm.writer")


def test_remove_unknown_model_raises_key_error(env):
    with pytest.raises(KeyError):
        downloads.remove("nonexistent.model")


def test_peak_disk_space_boundary_and_resume_deduction(env, monkeypatch):
    _, models_dir = env
    models_dir.mkdir(parents=True)
    file_a = models_dir / "test" / "a.gguf"
    file_b = models_dir / "test" / "b.gguf"
    size_a = 4000
    size_b = 1000

    async def fake_list(session, source):
        return [
            {"path": "a.gguf", "size": size_a, "sha256": None, "dest": file_a},
            {"path": "b.gguf", "size": size_b, "sha256": None, "dest": file_b},
        ]

    fetched = []

    async def fake_fetch(session, source, f, dl):
        fetched.append(f["path"])
        f["dest"].parent.mkdir(parents=True, exist_ok=True)
        f["dest"].write_bytes(b"x")

    monkeypatch.setattr(downloads, "_list_files", fake_list)
    monkeypatch.setattr(downloads, "_fetch_file", fake_fetch)

    # Without existing segments: remaining = 5000, largest = 4000, buffer = 2 GB.
    peak_fresh = (size_a + size_b) + size_a + 2 * GB

    # 1 byte below peak -> fails before fetching.
    monkeypatch.setattr(shutil, "disk_usage", lambda p: DiskUsage(100 * GB, 0, peak_fresh - 1))
    mgr = downloads.DownloadManager()
    dl_fail = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl_fail))
    assert dl_fail.state == "error"
    assert "磁盘空间不足" in dl_fail.error
    assert fetched == []

    # Exact peak -> succeeds.
    monkeypatch.setattr(shutil, "disk_usage", lambda p: DiskUsage(100 * GB, 0, peak_fresh))
    dl_ok = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl_ok))
    assert dl_ok.state == "done"
    assert fetched == ["a.gguf", "b.gguf"]

    # Clean finished files and test segment resume deduction: 1500 bytes already in .part0.
    file_a.unlink()
    file_b.unlink()
    fetched.clear()
    (file_a.parent / "a.gguf.part0").write_bytes(b"0" * 1500)
    # Stale merged .part must NOT be counted as resumed segment bytes.
    (file_a.parent / "a.gguf.part").write_bytes(b"1" * 1000)

    peak_resumed = (size_a + size_b - 1500) + size_a + 2 * GB

    monkeypatch.setattr(shutil, "disk_usage", lambda p: DiskUsage(100 * GB, 0, peak_resumed - 1))
    dl_res_fail = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl_res_fail))
    assert dl_res_fail.state == "error"
    assert dl_res_fail.done_bytes == 1500
    assert fetched == []

    monkeypatch.setattr(shutil, "disk_usage", lambda p: DiskUsage(100 * GB, 0, peak_resumed))
    dl_res_ok = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl_res_ok))
    assert dl_res_ok.state == "done"
    assert fetched == ["a.gguf", "b.gguf"]


def test_disk_usage_walks_up_to_nearest_existing_ancestor_for_default_dir(env, monkeypatch):
    tmp_path, _ = env
    deep_default = tmp_path / "not_created_1" / "not_created_2" / "models"
    monkeypatch.setattr(config, "DEFAULT_MODELS_DIR", deep_default)
    monkeypatch.setattr(config, "MODELS_DIR", deep_default)
    assert config.models_dir_ready() is True

    async def fake_list(session, source):
        return [{"path": "m.gguf", "size": 100, "sha256": None, "dest": deep_default / "test" / "m.gguf"}]

    async def fake_fetch(session, source, f, dl):
        f["dest"].parent.mkdir(parents=True, exist_ok=True)
        f["dest"].write_bytes(b"x")

    checked_paths = []

    def fake_usage(p):
        checked_paths.append(Path(p))
        return DiskUsage(100 * GB, 0, 50 * GB)

    monkeypatch.setattr(downloads, "_list_files", fake_list)
    monkeypatch.setattr(downloads, "_fetch_file", fake_fetch)
    monkeypatch.setattr(shutil, "disk_usage", fake_usage)

    mgr = downloads.DownloadManager()
    dl = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl))
    assert dl.state == "done"
    assert checked_paths == [tmp_path]


def test_empty_file_list_errors_and_never_marks_done(env, monkeypatch):
    _, models_dir = env
    models_dir.mkdir(parents=True)

    async def empty_list(session, source):
        return []

    monkeypatch.setattr(downloads, "_list_files", empty_list)
    mgr = downloads.DownloadManager()
    dl = downloads.Download("test.model")
    asyncio.run(mgr._run(_fake_model(), dl))
    assert dl.state == "error"
    assert dl.error
    assert not (models_dir / ".manifests" / "test.model.json").exists()

    # Multi-source where second source returns empty must also fail.
    async def partial_empty(session, source):
        if source["repo"] == "org/a":
            return [{"path": "a.gguf", "size": 10, "sha256": None, "dest": models_dir / "a.gguf"}]
        return []

    monkeypatch.setattr(downloads, "_list_files", partial_empty)
    dl2 = downloads.Download("test.model")
    model = _fake_model(sources=[{"repo": "org/a", "dest": "a"}, {"repo": "org/b", "dest": "b"}])
    asyncio.run(mgr._run(model, dl2))
    assert dl2.state == "error"
    assert not (models_dir / ".manifests" / "test.model.json").exists()


def test_download_manager_active_and_remove_ready(env):
    _, models_dir = env
    mgr = downloads.DownloadManager()
    assert mgr.active() is False

    dl = downloads.Download("llm.writer")
    mgr.downloads["llm.writer"] = dl
    assert mgr.active() is True
    dl.state = "verifying"
    assert mgr.active() is True
    dl.state = "done"
    assert mgr.active() is False

    # Create manifest and model file, then remove cleanly.
    target = models_dir / "llm" / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"weights")
    manifest = models_dir / ".manifests" / "llm.writer.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(["llm/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"]), encoding="utf-8")

    downloads.remove("llm.writer")
    assert not target.exists()
    assert not manifest.exists()
