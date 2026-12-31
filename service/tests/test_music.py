"""Unit tests for engines/music.py (styles, arrangement, language, stems, repaint, accompany)."""
import asyncio
import json
import math
import struct
import wave
from pathlib import Path

import pytest

from localai_service import config
from localai_service.engines import llm, media, music
from localai_service.jobs import Job, JobFailed

GENRES_17 = [
    "Afrobeat", "Amapiano", "Afro Rap", "Afro Pop", "Coupé-Décalé", "Zouglou",
    "Kompa", "Zouk", "Dancehall", "Reggae", "R&B", "African Gospel",
    "Hip-hop", "French Rap", "非洲传统音乐", "电影配乐", "交响管弦",
]

LEGACY_AND_EXTRA_KEYS = [
    "华语流行", "流行", "摇滚", "民谣", "电子", "说唱", "爵士", "古风",
    "温柔", "欢快", "伤感", "热血", "治愈", "电影感",
    "女声", "男声", "合唱",
    "钢琴", "吉他", "合成器", "弦乐", "非洲打击乐", "贝斯",
    "城市夜色",
]


def _setup_dirs(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "LIBRARY_DIR", tmp_path / "library")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
    monkeypatch.setattr(config, "UPLOADS_DIR", tmp_path / "uploads")
    config.ensure_dirs()


def _install_fake_model(rel_path: str) -> Path:
    path = config.MODELS_DIR / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"gguf")
    return path


def _write_tone_wav(path: Path, *, seconds: float = 1.0, freq: float = 440.0,
                    rate: int = 44100, channels: int = 2, amp: float = 0.25) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(rate * seconds)
    frames = bytearray()
    for i in range(n):
        sample = int(32767 * amp * math.sin(2.0 * math.pi * freq * i / rate))
        packed = struct.pack("<h", sample)
        frames.extend(packed * channels)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def test_style_captions_complete_distinct_and_with_bpm():
    captions = [music.STYLE_CAPTIONS[k] for k in GENRES_17]
    assert len(set(captions)) == 17, "All 17 genre captions must be pairwise distinct"
    for key in GENRES_17:
        desc = music.STYLE_CAPTIONS[key]
        words = desc.split()
        assert 15 <= len(words) <= 30, f"{key} has {len(words)} words (expected 15-30)"
        assert "BPM" in desc, f"{key} caption must contain BPM"
    for key in LEGACY_AND_EXTRA_KEYS:
        assert key in music.STYLE_CAPTIONS, f"Missing key: {key}"


def test_caption_arrangement_vocal_filter_and_default_pop():
    # Lyrics mode without styles or arrangement keeps default pop.
    default_cap = music._caption([], "", False)
    assert default_cap.startswith("polished contemporary pop.")
    assert "Clear lead vocal" in default_cap

    # Lyrics mode with arrangement does not force pop and truncates to 300 chars.
    long_arr = "A" * 350
    arr_cap = music._caption([], "", False, long_arr)
    assert "polished contemporary pop" not in arr_cap
    assert ("A" * 300) in arr_cap
    assert ("A" * 301) not in arr_cap

    # Prompt mode with description and no styles does not force pop.
    desc_cap = music._caption([], "midnight rain in Paris", False)
    assert "polished contemporary pop" not in desc_cap
    assert "midnight rain in Paris" in desc_cap

    # Instrumental mode drops vocal keys so they do not conflict with "Instrumental only".
    inst_cap = music._caption(["女声", "男声", "合唱", "钢琴", "非洲打击乐"], "dawn over Dakar", True)
    assert "female lead vocal" not in inst_cap
    assert "male lead vocal" not in inst_cap
    assert "choir" not in inst_cap
    assert "piano" in inst_cap
    assert "African percussion" in inst_cap
    assert "Instrumental only, no vocals." in inst_cap


def test_generate_french_lyrics_passes_language_fr_and_arrangement(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")

    detected_inputs = []
    monkeypatch.setattr(llm, "detect_language", lambda text, **_: detected_inputs.append(text) or "fr", raising=False)

    captured = {}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        captured["cmd"] = [str(c) for c in cmd]
        captured["cwd"] = cwd
        out_idx = captured["cmd"].index("--out") + 1
        Path(captured["cmd"][out_idx]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 45.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    styles = ["Afrobeat", "Kompa", "Zouk", "钢琴", "贝斯", "合唱", "古风"]  # 7 styles -> capped to 6
    job = Job(
        module="music",
        task="generate",
        params={
            "mode": "lyrics",
            "text": "[Verse]\nSous le ciel d'Abidjan, la nuit s'illumine\n[Chorus]\nOn danse ensemble jusqu'au matin",
            "styles": styles,
            "arrangement": "Warm kora intro leading into bright horn stabs",
            "duration": 60,
            "seed": 42,
        },
    )
    res = asyncio.run(music.generate(job))
    cmd = captured["cmd"]
    assert detected_inputs and "Sous le ciel" in detected_inputs[0]
    assert cmd[cmd.index("--family") + 1] == "ace_step"
    assert cmd[cmd.index("--language") + 1] == "fr"
    assert "--lyrics" in cmd
    caption = cmd[cmd.index("--text") + 1]
    assert "Warm kora intro leading into bright horn stabs" in caption
    assert "guofeng" not in caption  # 7th style dropped by the 6-style cap
    assert res["language"] == "fr"
    assert res["engine"] == "standard"


def test_generate_prompt_mode_calls_write_lyrics_with_language(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")

    write_calls = []

    async def fake_write_lyrics(job, description, styles, seed, language):
        write_calls.append((description, styles, seed, language))
        return "[Verse]\nBonjour Paris sous la pluie\n[Chorus]\nChante avec moi ce soir"

    monkeypatch.setattr(llm, "write_lyrics", fake_write_lyrics, raising=False)
    monkeypatch.setattr(llm, "detect_language", lambda text, **_: "fr", raising=False)

    captured = {}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        captured["cmd"] = [str(c) for c in cmd]
        Path(captured["cmd"][captured["cmd"].index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 60.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    job = Job(
        module="music",
        task="generate",
        params={"mode": "prompt", "text": "Une chanson joyeuse sur l'été", "styles": ["Afro Pop"], "seed": 7},
    )
    res = asyncio.run(music.generate(job))
    assert write_calls == [("Une chanson joyeuse sur l'été", ["Afro Pop"], 7, "fr")]
    assert captured["cmd"][captured["cmd"].index("--language") + 1] == "fr"
    assert res["language"] == "fr"


def test_generate_yue2_switches_to_acestep_for_french(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")
    _install_fake_model("music/yue2-3b/yue2-3b-q8_0.gguf")

    captured = {}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        captured["cmd"] = [str(c) for c in cmd]
        Path(captured["cmd"][captured["cmd"].index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 50.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    job = Job(
        module="music",
        task="generate",
        params={
            "mode": "lyrics",
            "model": "music.yue2",
            "language": "fr",
            "text": "[Verse]\nLa lune brille sur la mer",
            "seed": 11,
        },
    )
    res = asyncio.run(music.generate(job))
    assert captured["cmd"][captured["cmd"].index("--family") + 1] == "ace_step"
    assert captured["cmd"][captured["cmd"].index("--language") + 1] == "fr"
    assert res["engine"] == "standard"
    assert res["language"] == "fr"


def test_generate_instrumental_omits_lyrics_and_drops_vocal_styles(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")

    captured = {}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        captured["cmd"] = [str(c) for c in cmd]
        Path(captured["cmd"][captured["cmd"].index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 40.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    job = Job(
        module="music",
        task="generate",
        params={
            "mode": "instrumental",
            "text": "Sunset over the ocean",
            "styles": ["女声", "合唱", "钢琴"],
            "seed": 99,
        },
    )
    asyncio.run(music.generate(job))
    cmd = captured["cmd"]
    assert "--lyrics" not in cmd
    assert "--language" not in cmd
    caption = cmd[cmd.index("--text") + 1]
    assert "Instrumental only, no vocals." in caption
    assert "female lead vocal" not in caption
    assert "choir" not in caption
    assert "piano" in caption


def test_stems_full_pipeline_with_real_ffmpeg(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    model_path = _install_fake_model("music/htdemucs/htdemucs-q8_0.gguf")

    # Create a source library item with job.json title and a real 1.0 s audio file.
    src_id = "abcdef012345"
    src_dir = config.LIBRARY_DIR / src_id
    src_dir.mkdir(parents=True, exist_ok=True)
    (src_dir / "job.json").write_text(json.dumps({"id": src_id, "title": "Nuit à Abidjan"}), encoding="utf-8")
    _write_tone_wav(src_dir / "audio.wav", seconds=1.0, freq=220.0, rate=22050, channels=1)

    orig_run = Job.run
    audiocpp_calls = []

    async def fake_or_real_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if cmd_str[0] == str(config.AUDIOCPP_CLI):
            audiocpp_calls.append((cmd_str, cwd))
            out_dir = Path(cmd_str[cmd_str.index("--out-dir") + 1])
            out_dir.mkdir(parents=True, exist_ok=True)
            # Fake HTDemucs writes 4 real 44100 Hz stereo WAV stems.
            _write_tone_wav(out_dir / "vocals.wav", seconds=1.0, freq=523.25, amp=0.2)
            _write_tone_wav(out_dir / "drums.wav", seconds=1.0, freq=110.0, amp=0.2)
            _write_tone_wav(out_dir / "bass.wav", seconds=1.0, freq=82.41, amp=0.2)
            _write_tone_wav(out_dir / "other.wav", seconds=1.0, freq=329.63, amp=0.2)
            return ""
        # Real ffmpeg runs for input resampling and accompaniment amix + alimiter.
        return await orig_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fake_or_real_run)

    job = Job(
        module="music",
        task="stems",
        params={"source": {"library": src_id, "file": "audio.wav"}},
    )
    res = asyncio.run(music.stems(job))

    assert job.title == "分轨 · Nuit à Abidjan"
    assert len(audiocpp_calls) == 1
    cmd_str, cwd = audiocpp_calls[0]
    assert cwd == config.AUDIOCPP_ROOT
    assert cmd_str[cmd_str.index("--task") + 1] == "sep"
    assert cmd_str[cmd_str.index("--family") + 1] == "htdemucs"
    assert cmd_str[cmd_str.index("--model") + 1] == str(model_path)
    assert cmd_str[cmd_str.index("--backend") + 1] == config.AUDIOCPP_BACKEND

    assert res["stems"] == {
        "vocals": "vocals.wav",
        "drums": "drums.wav",
        "bass": "bass.wav",
        "other": "other.wav",
        "accompaniment": "accompaniment.wav",
    }
    assert res["duration"] == pytest.approx(1.0, abs=0.05)

    for filename in res["stems"].values():
        stem_file = job.dir / filename
        assert stem_file.is_file(), f"Missing {filename} at job.dir root"
        with wave.open(str(stem_file)) as w:
            assert w.getnchannels() == 2
            assert w.getframerate() == 44100
            assert w.getnframes() > 40000

    # Intermediate mix.wav and stems/ directory must be cleaned up.
    assert not (job.dir / "mix.wav").exists()
    assert not (job.dir / "stems").exists()


def test_stems_errors_missing_model_and_invalid_audio(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)

    upload_id = "0123456789abcdef"
    bad_file = config.UPLOADS_DIR / f"{upload_id}.wav"
    bad_file.write_bytes(b"not a real wav file")

    # 1. Missing model raises JobFailed.
    job_missing = Job(module="music", task="stems", params={"source": {"upload": upload_id}})
    with pytest.raises(JobFailed):
        asyncio.run(music.stems(job_missing))

    # 2. Invalid audio raises JobFailed (real ffmpeg fails to decode).
    _install_fake_model("music/htdemucs/htdemucs-q8_0.gguf")
    job_bad = Job(module="music", task="stems", params={"source": {"upload": upload_id}})
    with pytest.raises(JobFailed):
        asyncio.run(music.stems(job_bad))
    assert not (job_bad.dir / "mix.wav").exists()

    # 3. Too-short audio (< 0.3s) raises JobFailed.
    short_id = "fedcba9876543210"
    _write_tone_wav(config.UPLOADS_DIR / f"{short_id}.wav", seconds=0.1)
    job_short = Job(module="music", task="stems", params={"source": {"upload": short_id}})
    with pytest.raises(JobFailed):
        asyncio.run(music.stems(job_short))
    assert not (job_short.dir / "mix.wav").exists()


def _read_pcm16_samples(path: Path) -> tuple[int, int, list[int]]:
    with wave.open(str(path), "rb") as w:
        rate = w.getframerate()
        channels = w.getnchannels()
        raw = w.readframes(w.getnframes())
    count = len(raw) // 2
    return rate, channels, list(struct.unpack(f"<{count}h", raw))


def test_splice_repaint_real_ffmpeg_preserves_outside_and_length(tmp_path):
    orig = tmp_path / "orig.wav"
    repainted = tmp_path / "repainted.wav"
    out = tmp_path / "out.wav"

    # Original: 10 s 48 kHz stereo 220 Hz tone.
    # Repainted: 10 s 48 kHz mono 880 Hz tone (mismatched rate & channels on purpose).
    _write_tone_wav(orig, seconds=10.0, freq=220.0, rate=48000, channels=2, amp=0.35)
    _write_tone_wav(repainted, seconds=10.0, freq=880.0, rate=48000, channels=1, amp=0.35)

    asyncio.run(music.splice_repaint(orig, repainted, out, 3.0, 7.0, fade=0.15))

    o_rate, o_ch, o_samples = _read_pcm16_samples(orig)
    r_rate, r_ch, r_samples = _read_pcm16_samples(out)
    assert r_rate == 48000
    assert r_ch == 2
    assert len(r_samples) == len(o_samples) == 48000 * 10 * 2

    # Strictly outside [3.0, 7.0] must match original audio.
    s_idx = int(3.0 * 48000) * 2
    e_idx = int(7.0 * 48000) * 2
    pre_max_diff = max(abs(a - b) for a, b in zip(o_samples[:s_idx], r_samples[:s_idx]))
    post_max_diff = max(abs(a - b) for a, b in zip(o_samples[e_idx:], r_samples[e_idx:]))
    assert pre_max_diff <= 1, f"Prefix deviated from original (max diff {pre_max_diff})"
    assert post_max_diff <= 1, f"Suffix deviated from original (max diff {post_max_diff})"

    # Interior [3.5, 6.5] must contain the repainted 880 Hz signal, not original 220 Hz.
    mid_lo = int(3.5 * 48000) * 2
    mid_hi = int(6.5 * 48000) * 2
    mid_diff = sum(abs(a - b) for a, b in zip(o_samples[mid_lo:mid_hi], r_samples[mid_lo:mid_hi])) / (mid_hi - mid_lo)
    assert mid_diff > 2000, "Selected interior should differ significantly from original"

    # Edge case 1: starts at 0.0 -> suffix [4.0, 10.0] matches original.
    out_start0 = tmp_path / "out_start0.wav"
    asyncio.run(music.splice_repaint(orig, repainted, out_start0, 0.0, 4.0, fade=0.15))
    _, _, s0_samples = _read_pcm16_samples(out_start0)
    assert len(s0_samples) == len(o_samples)
    e4 = int(4.0 * 48000) * 2
    assert max(abs(a - b) for a, b in zip(o_samples[e4:], s0_samples[e4:])) <= 1

    # Edge case 2: ends at duration -> prefix [0.0, 6.0] matches original.
    out_end = tmp_path / "out_end.wav"
    asyncio.run(music.splice_repaint(orig, repainted, out_end, 6.0, 10.0, fade=0.15))
    _, _, end_samples = _read_pcm16_samples(out_end)
    assert len(end_samples) == len(o_samples)
    s6 = int(6.0 * 48000) * 2
    assert max(abs(a - b) for a, b in zip(o_samples[:s6], end_samples[:s6])) <= 1


def test_repaint_command_inherits_source_yue2_and_chains(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    model_path = _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")

    # Source song created by YuE2 (engine="chinese") in library.
    src_id = "112233445566"
    src_dir = config.LIBRARY_DIR / src_id
    src_dir.mkdir(parents=True, exist_ok=True)
    orig_wav = src_dir / "audio.wav"
    _write_tone_wav(orig_wav, seconds=12.0, freq=220.0, rate=48000, channels=2, amp=0.3)
    orig_bytes = orig_wav.read_bytes()
    (src_dir / "job.json").write_text(
        json.dumps({
            "id": src_id,
            "module": "music",
            "task": "generate",
            "title": "雨夜霓虹",
            "params": {
                "mode": "prompt",
                "text": "雨夜城市的温柔流行歌",
                "styles": ["华语流行", "女声", "钢琴"],
                "arrangement": "Warm Rhodes piano and soft groove",
                "engine": "chinese",
                "model": "music.yue2",
            },
            "result": {
                "audio": "audio.m4a",
                "wav": "audio.wav",
                "duration": 12.0,
                "lyrics": "[Verse]\n雨落在霓虹街角\n[Chorus]\n我还在原地等你",
                "engine": "chinese",
                "language": "zh",
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    orig_run = Job.run
    audiocpp_calls = []

    async def fake_or_real_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if cmd_str[0] == str(config.AUDIOCPP_CLI):
            audiocpp_calls.append((cmd_str, cwd))
            # Verify --audio is a 48k stereo WAV.
            in_audio = Path(cmd_str[cmd_str.index("--audio") + 1])
            with wave.open(str(in_audio)) as w:
                assert w.getframerate() == 48000
                assert w.getnchannels() == 2
            out_wav = Path(cmd_str[cmd_str.index("--out") + 1])
            _write_tone_wav(out_wav, seconds=12.0, freq=660.0, rate=48000, channels=2, amp=0.3)
            return ""
        return await orig_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fake_or_real_run)

    job = Job(
        module="music",
        task="repaint",
        params={
            "source": {"library": src_id, "file": "audio.wav"},
            "start": 3.0,
            "end": 8.0,
            "lyrics": "[主歌]\n雨落在霓虹街角\n[副歌]\n新的一句副歌在这里",
            "strength": "strong",
            "seed": 1234,
        },
    )
    res = asyncio.run(music.repaint(job))

    assert len(audiocpp_calls) == 1
    cmd_str, cwd = audiocpp_calls[0]
    assert cwd == config.AUDIOCPP_ROOT
    assert cmd_str[cmd_str.index("--task") + 1] == "gen"
    assert cmd_str[cmd_str.index("--family") + 1] == "ace_step"
    assert cmd_str[cmd_str.index("--model") + 1] == str(model_path)
    assert cmd_str[cmd_str.index("--task-route") + 1] == "repaint"
    assert cmd_str[cmd_str.index("--repaint-start") + 1] == "3"
    assert cmd_str[cmd_str.index("--repaint-end") + 1] == "8"
    assert cmd_str[cmd_str.index("--repaint-mode") + 1] == "aggressive"
    assert cmd_str[cmd_str.index("--repaint-strength") + 1] == "1.0"
    assert cmd_str[cmd_str.index("--seed") + 1] == "1234"
    assert cmd_str[cmd_str.index("--language") + 1] == "zh"
    assert cmd_str[cmd_str.index("--backend") + 1] == config.AUDIOCPP_BACKEND
    assert Path(cmd_str[cmd_str.index("--out") + 1]).name == "audio.wav"

    caption = cmd_str[cmd_str.index("--text") + 1]
    assert "Mandopop" in caption
    assert "Warm Rhodes piano and soft groove" in caption
    assert "雨夜城市的温柔流行歌" in caption

    lyrics_arg = cmd_str[cmd_str.index("--lyrics") + 1]
    assert "[Verse]" in lyrics_arg and "[Chorus]" in lyrics_arg
    assert "新的一句副歌在这里" in lyrics_arg

    assert job.title_template == ["{name} · 重做", {"name": "雨夜霓虹"}]
    assert job.title == "雨夜霓虹 · 重做"
    assert res["audio"] == "audio.m4a"
    assert res["wav"] == "audio.wav"
    assert res["engine"] == "standard"
    assert res["language"] == "zh"
    assert res["parent"] == src_id
    assert res["range"] == [3.0, 8.0]
    assert res["duration"] == pytest.approx(12.0, abs=0.2)
    assert (job.dir / "audio.m4a").is_file()
    assert (job.dir / "audio.wav").is_file()
    assert not (job.dir / "source.wav").exists()
    assert not (job.dir / "spliced.wav").exists()

    # Original song file is completely untouched.
    assert orig_wav.read_bytes() == orig_bytes

    # Spliced audio.wav matches original outside [3.0, 8.0].
    _, _, orig_s = _read_pcm16_samples(orig_wav)
    _, _, out_s = _read_pcm16_samples(job.dir / "audio.wav")
    assert len(out_s) == len(orig_s)
    assert max(abs(a - b) for a, b in zip(orig_s[: int(3.0 * 48000) * 2], out_s[: int(3.0 * 48000) * 2])) <= 1
    assert max(abs(a - b) for a, b in zip(orig_s[int(8.0 * 48000) * 2 :], out_s[int(8.0 * 48000) * 2 :])) <= 1

    # Consecutive repaint on the first repaint keeps clean title and inherits styles.
    job.result = res
    job.save()
    job2 = Job(
        module="music",
        task="repaint",
        params={
            "source": {"library": job.id, "file": "audio.wav"},
            "start": 1.0,
            "end": 5.0,
            "strength": "light",
            "seed": 5678,
        },
    )
    res2 = asyncio.run(music.repaint(job2))
    assert job2.title == "雨夜霓虹 · 重做"
    assert res2["parent"] == job.id
    assert res2["range"] == [1.0, 5.0]
    cmd2 = audiocpp_calls[1][0]
    assert cmd2[cmd2.index("--repaint-mode") + 1] == "conservative"
    assert cmd2[cmd2.index("--repaint-strength") + 1] == "0.3"
    assert "Mandopop" in cmd2[cmd2.index("--text") + 1]


def test_repaint_instrumental_and_upload_source(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")

    upload_id = "aabbccddeeff0011"
    _write_tone_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=10.0, freq=330.0)

    captured = {}
    orig_run = Job.run

    async def fake_or_real_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if cmd_str[0] == str(config.AUDIOCPP_CLI):
            captured["cmd"] = cmd_str
            _write_tone_wav(Path(cmd_str[cmd_str.index("--out") + 1]), seconds=10.0, freq=550.0)
            return ""
        return await orig_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fake_or_real_run)

    job = Job(
        module="music",
        task="repaint",
        params={
            "source": {"upload": upload_id},
            "sourceName": "sunset-theme.wav",
            "start": 2.0,
            "end": 6.0,
            "lyrics": "[instrumental]",
            "styles": ["电影配乐", "女声", "钢琴"],
            "strength": "balanced",
            "seed": 77,
        },
    )
    res = asyncio.run(music.repaint(job))
    cmd = captured["cmd"]
    assert cmd[cmd.index("--lyrics") + 1] == "[instrumental]"
    assert "--language" not in cmd
    assert cmd[cmd.index("--repaint-mode") + 1] == "balanced"
    assert cmd[cmd.index("--repaint-strength") + 1] == "0.5"
    caption = cmd[cmd.index("--text") + 1]
    assert "Instrumental only, no vocals." in caption
    assert "female lead vocal" not in caption
    assert res["parent"] is None
    assert res["lyrics"] == "[instrumental]"
    assert res["language"] == ""
    assert job.title == "sunset-theme · 重做"


def test_repaint_validation_boundaries(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)

    upload_id = "1234567890abcdef"
    _write_tone_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=10.0, freq=440.0)
    src = {"upload": upload_id}

    # Missing model.
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src, "start": 0, "end": 5})))

    _install_fake_model("music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf")

    # Missing start/end.
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src})))

    # Negative start.
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src, "start": -0.5, "end": 4.0})))

    # end <= start.
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src, "start": 5.0, "end": 5.0})))

    # Span < 3 s.
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src, "start": 1.0, "end": 3.5})))

    # Span > 60 s.
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src, "start": 0.0, "end": 61.0})))

    # end > audio duration (10.0 s).
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": src, "start": 5.0, "end": 10.5})))

    # Audio shorter than 3 s.
    short_id = "abcdef1234567890"
    _write_tone_wav(config.UPLOADS_DIR / f"{short_id}.wav", seconds=2.0, freq=440.0)
    with pytest.raises(JobFailed):
        asyncio.run(music.repaint(Job("music", "repaint", {"source": {"upload": short_id}, "start": 0.0, "end": 3.0})))


def _write_silent_wav(path: Path, *, seconds: float, rate: int = 8000, channels: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(rate * seconds)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * channels * n)


def _request_options(cmd: list[str]) -> list[str]:
    return [cmd[i + 1] for i, tok in enumerate(cmd) if tok == "--request-option" and i + 1 < len(cmd)]


@pytest.mark.parametrize(
    ("parts_param", "expected_role", "expected_parts"),
    [
        (None, "bass+drums+other", ["bass", "drums", "other"]),
        (["drums"], "drums", ["drums"]),
        (["bass"], "bass", ["bass"]),
        (["other"], "other", ["other"]),
        (["drums", "bass"], "bass+drums", ["bass", "drums"]),
        (["other", "bass"], "bass+other", ["bass", "other"]),
        (["other", "drums"], "drums+other", ["drums", "other"]),
        (["other", "drums", "bass"], "bass+drums+other", ["bass", "drums", "other"]),
    ],
)
def test_accompany_command_all_part_combinations(monkeypatch, tmp_path, parts_param, expected_role, expected_parts):
    _setup_dirs(monkeypatch, tmp_path)
    model_path = _install_fake_model("music/magenta-rt3/magenta-rt3-base-q8_0.gguf")

    upload_id = "0123456789abcdef"
    _write_tone_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=4.0, freq=220.0, rate=48000, channels=2, amp=0.25)

    captured = {}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if cmd_str[0] == str(config.AUDIOCPP_CLI):
            captured["cmd"] = cmd_str
            captured["cwd"] = cwd
            _write_tone_wav(Path(cmd_str[cmd_str.index("--out") + 1]), seconds=4.0, freq=440.0, rate=48000, channels=2)
            return ""
        # Mock ffmpeg outputs for fast command-matrix testing.
        out_path = Path(cmd_str[-1])
        _write_tone_wav(out_path, seconds=4.0, freq=330.0, rate=48000, channels=2)
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 4.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    long_style = "warm acoustic groove " + ("x" * 250)
    params = {
        "source": {"upload": upload_id},
        "sourceName": "demo-vocal.wav",
        "styles": ["Afrobeat", "钢琴", "女声"],
        "style": long_style,
        "seed": 0,
    }
    if parts_param is not None:
        params["parts"] = parts_param

    job = Job(module="music", task="accompany", params=params)
    res = asyncio.run(music.accompany(job))

    cmd = captured["cmd"]
    assert captured["cwd"] == config.AUDIOCPP_ROOT
    assert cmd[cmd.index("--family") + 1] == "magenta_realtime_3"
    assert cmd[cmd.index("--task") + 1] == "gen"
    assert cmd[cmd.index("--model") + 1] == str(model_path)
    assert Path(cmd[cmd.index("--audio") + 1]).name == "in48.wav"
    assert Path(cmd[cmd.index("--out") + 1]).name == "acc.wav"
    assert cmd[cmd.index("--backend") + 1] == config.AUDIOCPP_BACKEND

    req_opts = _request_options(cmd)
    assert f"target_role={expected_role}" in req_opts
    assert "seed=0" in req_opts

    text_arg = cmd[cmd.index("--text") + 1]
    assert "Afro-fusion syncopated groove" in text_arg
    assert "piano" in text_arg
    assert "female lead vocal" not in text_arg
    assert "x" * 201 not in text_arg

    assert res == {
        "audio": "audio.m4a",
        "wav": "audio.wav",
        "accompaniment": "accompaniment.wav",
        "duration": 4.0,
        "engine": "magenta",
        "parts": expected_parts,
    }
    assert job.title == "demo-vocal · 配伴奏"
    assert not (job.dir / "in48.wav").exists()
    assert not (job.dir / "acc.wav").exists()


@pytest.mark.parametrize("acc_seconds", [5.2, 3.4])
def test_accompany_real_ffmpeg_mix_length_and_non_silent(monkeypatch, tmp_path, acc_seconds):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/magenta-rt3/magenta-rt3-base-q8_0.gguf")

    # Source is 22050 Hz mono 4.5 s to verify 48 kHz stereo conversion and exact length matching.
    upload_id = "fedcba0123456789"
    _write_tone_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=4.5, freq=220.0, rate=22050, channels=1, amp=0.35)

    orig_run = Job.run
    seen_in48_meta = {}

    async def fake_or_real_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if cmd_str[0] == str(config.AUDIOCPP_CLI):
            in_audio = Path(cmd_str[cmd_str.index("--audio") + 1])
            with wave.open(str(in_audio)) as w:
                seen_in48_meta["rate"] = w.getframerate()
                seen_in48_meta["channels"] = w.getnchannels()
                seen_in48_meta["frames"] = w.getnframes()
            out_wav = Path(cmd_str[cmd_str.index("--out") + 1])
            _write_tone_wav(out_wav, seconds=acc_seconds, freq=660.0, rate=48000, channels=2, amp=0.35)
            return ""
        return await orig_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fake_or_real_run)

    job = Job(
        module="music",
        task="accompany",
        params={
            "source": {"upload": upload_id},
            "sourceName": "my-guitar.wav",
            "styles": ["爵士", "吉他"],
            "style": "laid-back brushed groove",
            "parts": ["drums", "bass"],
            "seed": 42,
        },
    )
    res = asyncio.run(music.accompany(job))

    assert seen_in48_meta["rate"] == 48000
    assert seen_in48_meta["channels"] == 2
    expected_frames = seen_in48_meta["frames"]
    assert expected_frames == pytest.approx(4.5 * 48000, abs=100)

    acc_path = job.dir / "accompaniment.wav"
    mix_path = job.dir / "audio.wav"
    m4a_path = job.dir / "audio.m4a"
    assert acc_path.is_file()
    assert mix_path.is_file()
    assert m4a_path.is_file() and m4a_path.stat().st_size > 0

    acc_rate, acc_ch, acc_samples = _read_pcm16_samples(acc_path)
    mix_rate, mix_ch, mix_samples = _read_pcm16_samples(mix_path)
    assert acc_rate == 48000 and acc_ch == 2
    assert mix_rate == 48000 and mix_ch == 2
    assert len(acc_samples) == expected_frames * 2
    assert len(mix_samples) == expected_frames * 2

    # Both accompaniment and final mix must be non-silent, and mix must combine original + accompaniment.
    acc_rms = math.sqrt(sum(s * s for s in acc_samples[: 48000 * 2]) / (48000 * 2))
    mix_rms = math.sqrt(sum(s * s for s in mix_samples[: 48000 * 2]) / (48000 * 2))
    diff_rms = math.sqrt(
        sum((a - b) * (a - b) for a, b in zip(mix_samples[: 48000 * 2], acc_samples[: 48000 * 2])) / (48000 * 2)
    )
    assert acc_rms > 1000
    assert mix_rms > 1500
    assert diff_rms > 1000

    assert res["audio"] == "audio.m4a"
    assert res["wav"] == "audio.wav"
    assert res["accompaniment"] == "accompaniment.wav"
    assert res["engine"] == "magenta"
    assert res["parts"] == ["bass", "drums"]
    assert res["duration"] == pytest.approx(4.5, abs=0.2)
    assert job.title == "my-guitar · 配伴奏"
    assert not (job.dir / "in48.wav").exists()
    assert not (job.dir / "acc.wav").exists()


def test_accompany_validation_boundaries(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)

    ok_id = "1111222233334444"
    _write_tone_wav(config.UPLOADS_DIR / f"{ok_id}.wav", seconds=4.0, freq=440.0)
    src = {"upload": ok_id}

    # Missing model.
    with pytest.raises(JobFailed):
        asyncio.run(music.accompany(Job("music", "accompany", {"source": src})))

    _install_fake_model("music/magenta-rt3/magenta-rt3-base-q8_0.gguf")

    # Empty or invalid parts.
    with pytest.raises(JobFailed):
        asyncio.run(music.accompany(Job("music", "accompany", {"source": src, "parts": []})))
    with pytest.raises(JobFailed):
        asyncio.run(music.accompany(Job("music", "accompany", {"source": src, "parts": ["vocals"]})))

    # Corrupt audio file.
    bad_id = "aaaa1111bbbb2222"
    (config.UPLOADS_DIR / f"{bad_id}.wav").write_bytes(b"not audio")
    bad_job = Job("music", "accompany", {"source": {"upload": bad_id}})
    with pytest.raises(JobFailed):
        asyncio.run(music.accompany(bad_job))
    assert not (bad_job.dir / "in48.wav").exists()

    # Shorter than 3 seconds.
    short_id = "cccc3333dddd4444"
    _write_tone_wav(config.UPLOADS_DIR / f"{short_id}.wav", seconds=2.5, freq=440.0)
    short_job = Job("music", "accompany", {"source": {"upload": short_id}})
    with pytest.raises(JobFailed):
        asyncio.run(music.accompany(short_job))
    assert not (short_job.dir / "in48.wav").exists()

    # Longer than 5 minutes (300 s).
    long_id = "eeee5555ffff6666"
    _write_silent_wav(config.UPLOADS_DIR / f"{long_id}.wav", seconds=301.0)
    long_job = Job("music", "accompany", {"source": {"upload": long_id}})
    with pytest.raises(JobFailed):
        asyncio.run(music.accompany(long_job))
    assert not (long_job.dir / "in48.wav").exists()


def test_exported_waveform_keeps_its_colors(monkeypatch, tmp_path):
    """Without draw=full ffmpeg blends the samples of a column and the waveform turns olive."""
    from localai_service.engines import media

    commands = []

    class FakeJob:
        async def run(self, cmd, **_):
            commands.append([str(c) for c in cmd])

    async def duration(_):
        return 10.0

    monkeypatch.setattr(media, "probe_duration", duration)
    for visual in media.VISUALS:
        asyncio.run(media.export_visual_video(FakeJob(), tmp_path / "a.m4a", visual, tmp_path / "v.mp4"))
        graph = commands[-1][commands[-1].index("-filter_complex") + 1]
        assert f"draw=full:colors={media.WAVE_COLORS[visual]}" in graph
