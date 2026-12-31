"""Tests for backend i18n: French coverage, placeholder parity, and fallback chain."""
import json
import string
from pathlib import Path

import pytest

from localai_service import config, i18n, settings
from localai_service.i18n_en import EN
from localai_service.i18n_fr import FR


def _placeholders(text: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(text) if field is not None}


@pytest.fixture
def env(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    default_models = tmp_path / "models"
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "LIBRARY_DIR", data_dir / "library")
    monkeypatch.setattr(config, "DEFAULT_MODELS_DIR", default_models)
    monkeypatch.setattr(config, "MODELS_DIR", default_models)
    return data_dir


def test_fr_covers_all_en_keys():
    missing = set(EN) - set(FR)
    assert not missing, f"Missing French keys: {sorted(missing)}"
    for key, value in FR.items():
        assert isinstance(value, str) and value.strip(), f"Empty French translation for: {key}"


def test_fr_placeholders_match_source_and_en():
    for key, en_val in EN.items():
        src_ph = _placeholders(key)
        en_ph = _placeholders(en_val)
        fr_ph = _placeholders(FR[key])
        assert en_ph == src_ph, f"EN placeholders mismatch for {key!r}: {en_ph} != {src_ph}"
        assert fr_ph == en_ph, f"FR placeholders mismatch for {key!r}: {fr_ph} != {en_ph}"

    for key, fr_val in FR.items():
        assert _placeholders(fr_val) == _placeholders(key), f"FR placeholders mismatch for extra key {key!r}"


def test_tr_language_lookup_and_fallback(env, monkeypatch):
    # zh returns Chinese source
    settings.update({"language": "zh"})
    assert i18n.tr("排队中") == "排队中"
    assert i18n.tr("磁盘空间不足：需要约 {size} GB", size="4.2") == "磁盘空间不足：需要约 4.2 GB"

    # en returns English
    settings.update({"language": "en"})
    assert i18n.tr("排队中") == "Queued"
    assert i18n.tr("磁盘空间不足：需要约 {size} GB", size="4.2") == "Not enough disk space: about 4.2 GB needed"
    assert i18n.tr("未收录的临时文案") == "未收录的临时文案"

    # fr returns French
    settings.update({"language": "fr"})
    assert i18n.tr("排队中") == FR["排队中"]
    assert i18n.tr("磁盘空间不足：需要约 {size} GB", size="4.2") == FR["磁盘空间不足：需要约 {size} GB"].format(size="4.2")

    # fr missing key -> falls back to en
    patched_fr = {k: v for k, v in FR.items() if k != "排队中"}
    monkeypatch.setitem(i18n.TABLES, "fr", patched_fr)
    assert i18n.tr("排队中") == "Queued"

    # missing in both fr and en -> falls back to Chinese source
    assert i18n.tr("未收录的临时文案") == "未收录的临时文案"


