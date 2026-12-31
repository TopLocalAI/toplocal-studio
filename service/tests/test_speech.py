"""Unit tests for engines/speech.py (French voices, TTS/ASR languages, t2s fix, SRT wrapping)."""
import asyncio
import json
import math
import struct
import wave
from pathlib import Path

import pytest

from localai_service import config
from localai_service.engines import media, speech
from localai_service.jobs import Job, JobFailed

EXPECTED_FRENCH_VOICE_IDS = [
    "fr_homme_grave",
    "fr_homme_jeune",
    "fr_femme_douce",
    "fr_femme_pro",
    "fr_documentaire",
    "fr_presentatrice",
]
EXPECTED_FRENCH_REF_TEXT = (
    "À dix-sept heures, la réalisatrice retrouve son équipe devant le cinéma. "
    "Le tournage n'est pas terminé : il reste vingt-trois scènes et un budget de 4 500 euros."
)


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


def _write_mono_wav(path: Path, *, seconds: float = 1.0, rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(rate * seconds)
    frames = b"".join(struct.pack("<h", int(8000 * math.sin(2.0 * math.pi * 300.0 * i / rate))) for i in range(n))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)


def test_voices_list_and_bundled_french_assets():
    vs = speech.voices()
    zh = [v for v in vs if v["language"] == "zh"]
    fr = [v for v in vs if v["language"] == "fr"]
    assert len(zh) == len(speech.KOKORO_VOICES)
    assert [v["id"] for v in fr] == EXPECTED_FRENCH_VOICE_IDS
    for vid in EXPECTED_FRENCH_VOICE_IDS:
        name, ref_text = speech.FRENCH_VOICES[vid]
        assert name and "法语" in name
        assert ref_text == EXPECTED_FRENCH_REF_TEXT
        assert (config.ASSETS_DIR / "voices" / f"{vid}.wav").is_file()


def test_synthesize_french_voice_uses_qwen3_tts_and_bundled_ref(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    # Only speech.tts installed; Kokoro (speech.tts-fast) is NOT installed.
    _install_fake_model("audio/Qwen3-TTS-12Hz-0.6B-Base-GGUF/qwen3-tts-12hz-0.6b-base-q8_0.gguf")

    commands = []

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        Path(cmd_str[cmd_str.index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 3.2

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    job = Job(
        module="speech",
        task="synthesize",
        params={
            "text": "Bonjour tout le monde, bienvenue à Paris.",
            "voice": {"preset": "fr_femme_douce"},
            "model": "speech.tts-fast",  # Even if fast model was requested, French preset must use Qwen3-TTS.
        },
    )
    res = asyncio.run(speech.synthesize(job))
    assert len(commands) == 1
    cmd = commands[0]
    assert cmd[cmd.index("--family") + 1] == "qwen3_tts"
    assert cmd[cmd.index("--voice-ref") + 1] == str(config.ASSETS_DIR / "voices" / "fr_femme_douce.wav")
    assert cmd[cmd.index("--reference-text") + 1] == EXPECTED_FRENCH_REF_TEXT
    assert cmd[cmd.index("--language") + 1] == "French"
    assert res["engine"] == "qwen3_tts"
    assert res["language"] == "fr"


def test_synthesize_rejects_chinese_voice_for_french(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-TTS-12Hz-0.6B-Base-GGUF/qwen3-tts-12hz-0.6b-base-q8_0.gguf")
    _install_fake_model("audio/Kokoro-82M-GGUF/kokoro-82m-q8_0.gguf")

    job = Job(
        module="speech",
        task="synthesize",
        params={"text": "Bonjour Paris", "voice": {"preset": "zf_xiaoxiao"}, "language": "fr"},
    )
    with pytest.raises(JobFailed) as exc_info:
        asyncio.run(speech.synthesize(job))
    assert "法语音色" in str(exc_info.value)


def test_synthesize_chinese_mixed_and_clone_language(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-TTS-12Hz-0.6B-Base-GGUF/qwen3-tts-12hz-0.6b-base-q8_0.gguf")
    _install_fake_model("audio/Kokoro-82M-GGUF/kokoro-82m-q8_0.gguf")

    commands = []

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        if "--out" in cmd_str:
            Path(cmd_str[cmd_str.index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 2.5

    async def fake_to_wav16k(job, src, dest):
        _write_mono_wav(dest, seconds=5.0)
        return 5.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)
    monkeypatch.setattr(speech, "to_wav16k", fake_to_wav16k)

    # 1. Chinese preset + mixed zh/en + empty language -> Qwen3-TTS without --language.
    job_mixed = Job(
        module="speech",
        task="synthesize",
        params={"text": "今天我们测试 TopLocal Studio 的配音", "voice": {"preset": "zf_xiaoxiao"}},
    )
    res_mixed = asyncio.run(speech.synthesize(job_mixed))
    tts_cmd = [c for c in commands if "qwen3_tts" in c][-1]
    assert "--language" not in tts_cmd
    assert res_mixed["engine"] == "qwen3_tts"
    assert res_mixed["language"] == ""

    # 2. Cloned voice with empty language -> no --language flag.
    upload_id = "1122334455667788"
    _write_mono_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=5.0)
    commands.clear()
    job_clone_auto = Job(
        module="speech",
        task="synthesize",
        params={"text": "Hello world", "voice": {"clone": {"upload": upload_id}}},
    )
    res_clone_auto = asyncio.run(speech.synthesize(job_clone_auto))
    tts_cmd = [c for c in commands if "qwen3_tts" in c][-1]
    assert "--language" not in tts_cmd
    assert res_clone_auto["language"] == ""

    # 3. Cloned voice with explicit language="fr" -> passes --language French.
    commands.clear()
    job_clone_fr = Job(
        module="speech",
        task="synthesize",
        params={"text": "Bonjour à tous", "voice": {"clone": {"upload": upload_id}}, "language": "fr"},
    )
    res_clone_fr = asyncio.run(speech.synthesize(job_clone_fr))
    tts_cmd = [c for c in commands if "qwen3_tts" in c][-1]
    assert tts_cmd[tts_cmd.index("--language") + 1] == "French"
    assert res_clone_fr["language"] == "fr"


def _run_transcribe_with_fake_asr(monkeypatch, tmp_path, *, params: dict, asr_output: str):
    upload_id = "aabbccddeeff0011"
    _write_mono_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=4.0)

    commands = []

    async def fake_to_wav16k(job, src, dest):
        _write_mono_wav(dest, seconds=4.0)
        return 4.0

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        if "--vad-chunks-out" in cmd_str:
            vad_path = Path(cmd_str[cmd_str.index("--vad-chunks-out") + 1])
            vad_path.write_text(json.dumps([{"index": 0, "start_sample": 0, "end_sample": 64000}]), encoding="utf-8")
            return ""
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "asr":
            if on_line:
                on_line("request_id=00000")
                on_line(f"text_output={asr_output}")
            return ""
        return ""

    monkeypatch.setattr(speech, "to_wav16k", fake_to_wav16k)
    monkeypatch.setattr(Job, "run", fake_run)

    job = Job(module="speech", task="transcribe", params={"source": {"upload": upload_id}, **params})
    res = asyncio.run(speech.transcribe(job))
    asr_cmd = [c for c in commands if "--task" in c and c[c.index("--task") + 1] == "asr"][-1]
    return job, res, asr_cmd


def test_transcribe_qwen3_language_and_sensevoice_fallback(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/sensevoice-small/sensevoice-small-q8-audiocpp-v1.gguf")

    # 1. SenseVoice with zh keeps --request-option language=zh.
    _, res_sv, cmd_sv = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path,
        params={"model": "speech.asr-fast", "language": "zh"},
        asr_output="歡迎光臨",
    )
    assert cmd_sv[cmd_sv.index("--family") + 1] == "sense_asr"
    assert "--request-option" in cmd_sv
    assert cmd_sv[cmd_sv.index("--request-option") + 1] == "language=zh"
    assert res_sv["model"] == "speech.asr-fast"

    # 2. SenseVoice with unsupported language ("fr") fails when no Qwen3-ASR is installed.
    with pytest.raises(JobFailed):
        _run_transcribe_with_fake_asr(
            monkeypatch, tmp_path,
            params={"model": "speech.asr-fast", "language": "fr"},
            asr_output="Bonjour",
        )

    # 3. SenseVoice falls back to speech.asr-hq when only hq is installed.
    _install_fake_model("audio/Qwen3-ASR-1.7B-GGUF/qwen3-asr-1.7b-q8_0.gguf")
    _, res_hq, cmd_hq = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path,
        params={"model": "speech.asr-fast", "language": "es"},
        asr_output="Hola mundo",
    )
    assert res_hq["model"] == "speech.asr-hq"
    assert cmd_hq[cmd_hq.index("--family") + 1] == "qwen3_asr"
    assert cmd_hq[cmd_hq.index("--language") + 1] == "Spanish"

    # 4. SenseVoice prefers speech.asr when both are installed; Qwen3-ASR uses --language French.
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")
    _, res_std, cmd_std = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path,
        params={"model": "speech.asr-fast", "language": "fr"},
        asr_output="Bonjour Paris",
    )
    assert res_std["model"] == "speech.asr"
    assert cmd_std[cmd_std.index("--family") + 1] == "qwen3_asr"
    assert cmd_std[cmd_std.index("--language") + 1] == "French"
    assert "--request-option" not in cmd_std


def test_transcribe_t2s_preserves_japanese_and_simplifies_chinese(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")

    # 1. Auto-detect with Japanese (has kana) must NOT alter Japanese kanji.
    jp_text = "東京と廣島で日本語を學びます"
    _, res_jp_auto, _ = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path, params={"language": ""}, asr_output=jp_text,
    )
    assert res_jp_auto["preview"] == jp_text

    # 2. Explicit ja even with kanji-only must NOT convert.
    _, res_jp_explicit, cmd_jp = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path, params={"language": "ja"}, asr_output="廣島大學",
    )
    assert cmd_jp[cmd_jp.index("--language") + 1] == "Japanese"
    assert res_jp_explicit["preview"] == "廣島大學"

    # 3. Explicit zh converts Traditional to Simplified.
    _, res_zh, cmd_zh = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path, params={"language": "zh"}, asr_output="歡迎光臨，繁體中文測試",
    )
    assert cmd_zh[cmd_zh.index("--language") + 1] == "Chinese"
    assert res_zh["preview"] == "欢迎光临，繁体中文测试"

    # 4. Auto-detect with Traditional Chinese (Hanzi, no kana) converts to Simplified.
    _, res_zh_auto, _ = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path, params={"language": ""}, asr_output="歡迎光臨，這是繁體中文",
    )
    assert res_zh_auto["preview"] == "欢迎光临，这是繁体中文"

    # 5. Explicit Cantonese does NOT convert.
    _, res_yue, cmd_yue = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path, params={"language": "yue"}, asr_output="歡迎光臨",
    )
    assert cmd_yue[cmd_yue.index("--language") + 1] == "Cantonese"
    assert res_yue["preview"] == "歡迎光臨"


def test_srt_french_line_splitting_and_chinese_unchanged(monkeypatch, tmp_path):
    # 1. Short French clauses preserve spaces after commas and question marks.
    short_fr = "Bonjour, comment allez-vous ? Très bien, merci."
    short_lines = speech._split_line(short_fr, 0.0, 4.0, 60)
    assert len(short_lines) == 1
    assert short_lines[0][2] == short_fr

    # 2. Multi-sentence French text wraps cleanly within limit without breaking words or losing spaces.
    fr_lines = speech._split_line(EXPECTED_FRENCH_REF_TEXT, 0.0, 10.0, 60)
    assert len(fr_lines) >= 3
    for _, _, line in fr_lines:
        assert len(line) <= 60
        assert not line.startswith((":", ",", ".", "?", "!"))
    rejoined = " ".join(line for _, _, line in fr_lines)
    assert rejoined == EXPECTED_FRENCH_REF_TEXT
    assert fr_lines[0][0] == pytest.approx(0.0)
    assert fr_lines[-1][1] == pytest.approx(10.0)

    # 3. Long unpunctuated French sentence exceeding limit splits at word boundaries only.
    long_fr = "La réalisatrice retrouve son équipe devant le grand cinéma du quartier pour préparer la dernière scène"
    wrapped = speech._split_line(long_fr, 0.0, 6.0, 40)
    assert len(wrapped) >= 3
    for _, _, line in wrapped:
        assert len(line) <= 40
    assert " ".join(line for _, _, line in wrapped) == long_fr

    # 4. Chinese splitting behavior remains intact.
    zh_text = "今天天气很好，我们一起去公园散步吧。路上看到很多人在跑步，大家都很开心。"
    zh_lines = speech._split_line(zh_text, 0.0, 8.0, 24)
    assert [line for _, _, line in zh_lines] == [
        "今天天气很好，我们一起去公园散步吧。",
        "路上看到很多人在跑步，大家都很开心。",
    ]

    # 5. End-to-end SRT output for French transcription.
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")
    job, _, _ = _run_transcribe_with_fake_asr(
        monkeypatch, tmp_path, params={"language": "fr"}, asr_output=EXPECTED_FRENCH_REF_TEXT,
    )
    srt_content = (job.dir / "subtitles.srt").read_text(encoding="utf-8")
    assert "À dix-sept heures," in srt_content
    assert "cinéma." in srt_content
    assert "heures,la" not in srt_content


@pytest.mark.parametrize("n, words", [
    (1000, "mille"), (1750, "mille sept cent cinquante"), (2026, "deux mille vingt-six"), (12500, "douze mille cinq cents"),
    (80000, "quatre-vingt mille"), (200000, "deux cent mille"), (200080, "deux cent mille quatre-vingts"),
    (8200000, "huit millions deux cent mille"), (1000001, "un million un"), (71071, "soixante et onze mille soixante et onze"),
    (91381, "quatre-vingt-onze mille trois cent quatre-vingt-un"), (200000000, "deux cents millions"), (21, "vingt et un"),
    (3000000000, "trois milliards"),
])
def test_french_number_words(n, words):
    assert speech._french_number(n) == words


def test_french_numbers_in_text():
    f = lambda t: speech._speakable(t, "fr")
    assert f("2 500 francs, 1 234 euros.") == "deux mille cinq cents francs, mille deux cent trente-quatre euros."
    assert f("12\u202f500,50 euros") == "douze mille cinq cents virgule cinquante euros"
    assert f("en 2026, le 14 juillet") == "en deux mille vingt-six, le 14 juillet"
    for same in ("06 12 34 56 78", "à 20h30", "A3200", "1.2.3000", "0612345678", "12,5 %"):
        assert f(same) == same
    assert speech._speakable("2 500", "en") == "2 500"


# ---- Helpers for clean / precise / retime tests ----

def _write_stereo_wav(path: Path, *, seconds: float = 1.0, rate: int = 44100, freq: float = 300.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(rate * seconds)
    frames = b"".join(
        struct.pack("<hh", int(6000 * math.sin(2.0 * math.pi * freq * i / rate)),
                    int(6000 * math.sin(2.0 * math.pi * freq * i / rate)))
        for i in range(n)
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)


def _assert_cues_valid(srt_text: str) -> list[tuple[float, float, str]]:
    cues = speech._parse_srt(srt_text)
    assert len(cues) > 0
    prev_end = 0.0
    for s, e, body in cues:
        assert body.strip()
        assert s >= prev_end - 1e-6, f"overlap: prev_end={prev_end}, start={s}"
        assert e > s, f"non-positive cue duration: {s} -> {e}"
        prev_end = e
    return cues


def _assert_words_monotonic(words: list[dict]) -> None:
    prev = 0.0
    for w in words:
        assert "w" in w and "s" in w and "e" in w
        assert w["s"] >= prev - 1e-6
        assert w["e"] >= w["s"] - 1e-6
        prev = w["e"]


def _make_library_transcript(
    job_id: str,
    *,
    title: str = "demo · 文字稿",
    title_template: list | None = None,
    words: list[dict] | None = None,
    srt: str = "",
    duration: float = 10.0,
    precise: bool = True,
) -> Path:
    item_dir = config.LIBRARY_DIR / job_id
    item_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": job_id,
        "module": "speech",
        "task": "transcribe",
        "title": title,
        "titleTemplate": title_template,
        "status": "done",
        "result": {"text": "transcript.txt", "srt": "subtitles.srt", "duration": duration, "model": "speech.asr", "precise": precise},
    }
    (item_dir / "job.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    if words is not None:
        (item_dir / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    if srt:
        (item_dir / "subtitles.srt").write_text(srt, encoding="utf-8")
    return item_dir


# ---- Precise alignment tests ----

def test_transcribe_precise_invokes_aligner_and_builds_word_srt(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")
    _install_fake_model("audio/Qwen3-ForcedAligner-0.6B-GGUF/qwen3-forced-aligner-0.6b-q8_0.gguf")

    upload_id = "1234567890abcdef"
    _write_mono_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=6.0)

    commands = []
    seq_payloads = []

    async def fake_to_wav16k(job, src, dest):
        _write_mono_wav(dest, seconds=6.0)
        return 6.0

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        if "--vad-chunks-out" in cmd_str:
            vad_path = Path(cmd_str[cmd_str.index("--vad-chunks-out") + 1])
            vad_path.write_text(json.dumps([
                {"index": 0, "start_sample": 0, "end_sample": 96000},
            ]), encoding="utf-8")
            return ""
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "asr":
            if on_line:
                on_line("request_id=00000")
                on_line("text_output=À dix-sept heures, on part. Très bien !")
            return ""
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "align":
            seq_file = Path(cmd_str[cmd_str.index("--request-sequence") + 1])
            seq_data = json.loads(seq_file.read_text(encoding="utf-8"))
            seq_payloads.append(seq_data)
            words_base = Path(cmd_str[cmd_str.index("--words-out") + 1])
            for req in seq_data:
                cid = req["id"]
                if on_line:
                    on_line(f"request_id={cid}")
                # Pause of 1.0 s between "part" (end 2.2s) and "Très" (start 3.2s) -> must break line.
                aligned = [
                    {"start_sample": 0, "end_sample": 3200, "word": "À"},
                    {"start_sample": 3200, "end_sample": 12800, "word": "dixsept"},
                    {"start_sample": 12800, "end_sample": 20800, "word": "heures"},
                    {"start_sample": 20800, "end_sample": 25600, "word": "on"},
                    {"start_sample": 25600, "end_sample": 35200, "word": "part"},
                    {"start_sample": 51200, "end_sample": 60800, "word": "Très"},
                    {"start_sample": 60800, "end_sample": 76800, "word": "bien"},
                ]
                out_file = words_base.parent / f"{words_base.stem}_{cid}{words_base.suffix}"
                out_file.write_text(json.dumps(aligned, ensure_ascii=False), encoding="utf-8")
            return ""
        return ""

    monkeypatch.setattr(speech, "to_wav16k", fake_to_wav16k)
    monkeypatch.setattr(Job, "run", fake_run)

    job = Job(
        module="speech",
        task="transcribe",
        params={"source": {"upload": upload_id}, "language": "fr", "precise": True},
    )
    res = asyncio.run(speech.transcribe(job))

    assert res["precise"] is True
    align_cmds = [c for c in commands if "--task" in c and c[c.index("--task") + 1] == "align"]
    assert len(align_cmds) == 1
    assert align_cmds[0][align_cmds[0].index("--family") + 1] == "qwen3_forced_aligner"
    assert seq_payloads[0][0]["language"] == "French"

    words = json.loads((job.dir / "words.json").read_text(encoding="utf-8"))
    _assert_words_monotonic(words)
    # Hyphenated and punctuated display forms are preserved while inheriting aligner timestamps.
    assert [w["w"] for w in words] == ["À", "dix-sept", "heures,", "on", "part.", "Très", "bien !"]
    assert words[1]["s"] == pytest.approx(0.2, abs=0.01)
    assert words[1]["e"] == pytest.approx(0.8, abs=0.01)
    assert words[5]["s"] == pytest.approx(3.2, abs=0.01)

    cues = _assert_cues_valid((job.dir / "subtitles.srt").read_text(encoding="utf-8"))
    assert len(cues) == 2
    assert cues[0][2] == "À dix-sept heures, on part."
    assert cues[1][2] == "Très bien !"
    assert cues[1][0] == pytest.approx(3.2, abs=0.01)
    assert not (job.dir / "align").exists()
    assert not (job.dir / "chunks").exists()


def test_transcribe_precise_fallback_and_non_precise_writes_words(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")
    _install_fake_model("audio/Qwen3-ForcedAligner-0.6B-GGUF/qwen3-forced-aligner-0.6b-q8_0.gguf")
    _install_fake_model("audio/sensevoice-small/sensevoice-small-q8-audiocpp-v1.gguf")

    upload_id = "fedcba0987654321"
    _write_mono_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=4.0)

    async def fake_to_wav16k(job, src, dest):
        _write_mono_wav(dest, seconds=4.0)
        return 4.0

    # 1. Aligner failure falls back cleanly to estimated timings with precise=False.
    async def fake_run_fail_align(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if "--vad-chunks-out" in cmd_str:
            Path(cmd_str[cmd_str.index("--vad-chunks-out") + 1]).write_text(
                json.dumps([{"index": 0, "start_sample": 0, "end_sample": 64000}]), encoding="utf-8",
            )
            return ""
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "asr":
            if on_line:
                on_line("request_id=00000")
                on_line("text_output=今天天气很好，我们出发吧。")
            return ""
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "align":
            raise RuntimeError("aligner crashed")
        return ""

    monkeypatch.setattr(speech, "to_wav16k", fake_to_wav16k)
    monkeypatch.setattr(Job, "run", fake_run_fail_align)

    job_fb = Job(module="speech", task="transcribe", params={"source": {"upload": upload_id}, "language": "zh", "precise": True})
    res_fb = asyncio.run(speech.transcribe(job_fb))
    assert res_fb["precise"] is False
    words_fb = json.loads((job_fb.dir / "words.json").read_text(encoding="utf-8"))
    _assert_words_monotonic(words_fb)
    assert "".join(w["w"] for w in words_fb) == "今天天气很好，我们出发吧。"
    _assert_cues_valid((job_fb.dir / "subtitles.srt").read_text(encoding="utf-8"))

    # 2. SenseVoice ignores precise=True and still writes words.json.
    align_called = []

    async def fake_run_track(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "align":
            align_called.append(cmd_str)
        return await fake_run_fail_align(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fake_run_track)
    job_sv = Job(
        module="speech", task="transcribe",
        params={"source": {"upload": upload_id}, "model": "speech.asr-fast", "language": "zh", "precise": True},
    )
    res_sv = asyncio.run(speech.transcribe(job_sv))
    assert res_sv["precise"] is False
    assert not align_called
    assert (job_sv.dir / "words.json").is_file()

    # 3. precise=False (default) skips aligner and writes words.json.
    job_std = Job(module="speech", task="transcribe", params={"source": {"upload": upload_id}, "language": "zh"})
    res_std = asyncio.run(speech.transcribe(job_std))
    assert res_std["precise"] is False
    assert not align_called
    assert (job_std.dir / "words.json").is_file()


# ---- Retime tests ----

def test_retime_chinese_edit_delete_add_and_forced_breaks(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    src_text = "今天天气很好，我们一起去公园散步吧。明天还要上班。"
    orig_words = speech._estimate_word_timings(speech._tokenize_display(src_text), 0.0, 12.0)
    src_id = "aa11bb22cc33"
    _make_library_transcript(
        src_id,
        title="散步 · 文字稿",
        title_template=["{name} · 文字稿", {"name": "散步"}],
        words=orig_words,
        duration=12.0,
    )

    # 1. Word replacement + forced newline.
    edited = "今天天气极好，\n我们一起去河边散步吧。明天还要上班。"
    job_edit = Job(module="speech", task="retime", params={"source": src_id, "text": edited})
    res_edit = asyncio.run(speech.retime(job_edit))
    assert job_edit.title == "散步 · 文字稿"
    assert job_edit.title_template == ["{name} · 文字稿", {"name": "散步"}]
    assert res_edit["text"] == "transcript.txt"
    assert res_edit["srt"] == "subtitles.srt"
    new_words = json.loads((job_edit.dir / "words.json").read_text(encoding="utf-8"))
    _assert_words_monotonic(new_words)
    cues = _assert_cues_valid((job_edit.dir / "subtitles.srt").read_text(encoding="utf-8"))
    assert cues[0][2] == "今天天气极好，"
    assert cues[1][2].startswith("我们一起去河边散步吧。")
    # Unchanged tail words keep their original timestamps.
    assert new_words[-1]["e"] == pytest.approx(orig_words[-1]["e"], abs=0.01)

    # 2. Delete a whole sentence.
    job_del = Job(module="speech", task="retime", params={"source": src_id, "text": "明天还要上班。"})
    asyncio.run(speech.retime(job_del))
    del_words = json.loads((job_del.dir / "words.json").read_text(encoding="utf-8"))
    _assert_words_monotonic(del_words)
    assert del_words[0]["s"] == pytest.approx(orig_words[-6]["s"], abs=0.01)
    _assert_cues_valid((job_del.dir / "subtitles.srt").read_text(encoding="utf-8"))

    # 3. Insert a brand new sentence in the middle (even at a zero-gap boundary).
    added = "今天天气很好，\n突然下起了小雨，我们赶紧躲雨。\n我们一起去公园散步吧。明天还要上班。"
    job_add = Job(module="speech", task="retime", params={"source": src_id, "text": added})
    asyncio.run(speech.retime(job_add))
    add_words = json.loads((job_add.dir / "words.json").read_text(encoding="utf-8"))
    _assert_words_monotonic(add_words)
    add_cues = _assert_cues_valid((job_add.dir / "subtitles.srt").read_text(encoding="utf-8"))
    assert any("突然下起了小雨" in c[2] for c in add_cues)


def test_retime_french_long_sentence_and_srt_fallback_and_empty(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    # 1. French long sentence with spaced punctuation and hyphens.
    fr_long = (
        "À dix-sept heures, la réalisatrice retrouve toute son équipe devant le grand cinéma "
        "du quartier pour préparer la dernière scène du tournage : tout le monde est prêt ? Oui !"
    )
    fr_words = speech._estimate_word_timings(speech._tokenize_display(fr_long), 0.0, 16.0)
    src_fr = "bb22cc33dd44"
    _make_library_transcript(src_fr, title="cinema · 文字稿", words=fr_words, duration=16.0)

    edited_fr = fr_long.replace("dernière", "nouvelle")
    job_fr = Job(module="speech", task="retime", params={"source": src_fr, "text": edited_fr})
    asyncio.run(speech.retime(job_fr))
    cues_fr = _assert_cues_valid((job_fr.dir / "subtitles.srt").read_text(encoding="utf-8"))
    assert len(cues_fr) >= 3
    for s, e, line in cues_fr:
        assert len(line) <= 60
        assert e - s <= 7.05
        assert not line.startswith((":", "?", "!", ";"))
    assert "nouvelle" in " ".join(c[2] for c in cues_fr)

    # 2. Legacy work with subtitles.srt only (no words.json).
    src_legacy = "cc33dd44ee55"
    legacy_srt = (
        "1\n00:00:00,000 --> 00:00:03,000\nBonjour tout le monde.\n\n"
        "2\n00:00:04,000 --> 00:00:07,000\nBienvenue à Paris.\n"
    )
    _make_library_transcript(src_legacy, title="legacy · 文字稿", words=None, srt=legacy_srt, duration=7.5)
    job_leg = Job(module="speech", task="retime", params={"source": src_legacy, "text": "Bonjour à tous.\nBienvenue à Lyon."})
    asyncio.run(speech.retime(job_leg))
    leg_cues = _assert_cues_valid((job_leg.dir / "subtitles.srt").read_text(encoding="utf-8"))
    assert len(leg_cues) == 2
    assert leg_cues[1][0] >= 3.9

    # 3. Empty / whitespace-only text.
    assert speech._retime_words(fr_words, "   \n  ") == ([], set())
    job_empty = Job(module="speech", task="retime", params={"source": src_fr, "text": "   \n  "})
    with pytest.raises(JobFailed):
        asyncio.run(speech.retime(job_empty))


# ---- Clean (remove background music) tests with real ffmpeg + fake HTDemucs ----

def _make_fake_clean_runner():
    real_run = Job.run
    seen_sep_cmds = []

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "sep":
            seen_sep_cmds.append(cmd_str)
            out_dir = Path(cmd_str[cmd_str.index("--out-dir") + 1])
            out_dir.mkdir(parents=True, exist_ok=True)
            _write_stereo_wav(out_dir / "vocals.wav", seconds=1.5, freq=440.0)
            _write_stereo_wav(out_dir / "drums.wav", seconds=1.5, freq=110.0)
            _write_stereo_wav(out_dir / "bass.wav", seconds=1.5, freq=80.0)
            _write_stereo_wav(out_dir / "other.wav", seconds=1.5, freq=660.0)
            return ""
        return await real_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    return fake_run, seen_sep_cmds


def test_clean_video_audio_only_and_mp3_with_cover(monkeypatch, tmp_path):
    import subprocess

    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("music/htdemucs/htdemucs-q8_0.gguf")

    fake_run, sep_cmds = _make_fake_clean_runner()
    monkeypatch.setattr(Job, "run", fake_run)

    # 1. Video input (mp4 with h264 video + aac audio).
    vid_id = "1111222233334444"
    vid_path = config.UPLOADS_DIR / f"{vid_id}.mp4"
    subprocess.run([
        config.FFMPEG, "-y", "-v", "error",
        "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=15:d=1.5",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1.5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(vid_path),
    ], check=True)

    job_vid = Job(module="speech", task="clean", params={"source": {"upload": vid_id}, "sourceName": "interview.mp4"})
    res_vid = asyncio.run(speech.clean(job_vid))
    assert job_vid.title == "去配乐 · interview"
    assert res_vid["audio"] == "voice.m4a"
    assert res_vid["wav"] == "voice.wav"
    assert res_vid["background"] == "background.wav"
    assert res_vid["video"] == "voice.mp4"
    assert res_vid["duration"] > 1.0
    for fname in ("voice.m4a", "voice.wav", "background.wav", "voice.mp4"):
        assert (job_vid.dir / fname).is_file()
    assert not (job_vid.dir / "mix.wav").exists()
    assert not (job_vid.dir / "stems").exists()
    assert asyncio.run(speech._has_video_stream(job_vid.dir / "voice.mp4")) is True
    assert sep_cmds[-1][sep_cmds[-1].index("--family") + 1] == "htdemucs"

    # 2. Audio-only input (wav).
    aud_id = "2222333344445555"
    _write_stereo_wav(config.UPLOADS_DIR / f"{aud_id}.wav", seconds=1.5)
    job_aud = Job(module="speech", task="clean", params={"source": {"upload": aud_id}, "sourceName": "podcast.wav"})
    res_aud = asyncio.run(speech.clean(job_aud))
    assert job_aud.title == "去配乐 · podcast"
    assert res_aud["video"] is None
    assert not (job_aud.dir / "voice.mp4").exists()
    for fname in ("voice.m4a", "voice.wav", "background.wav"):
        assert (job_aud.dir / fname).is_file()
    assert not (job_aud.dir / "mix.wav").exists()
    assert not (job_aud.dir / "stems").exists()

    # 3. MP3 with embedded cover art (attached pic) must NOT be treated as a video.
    mp3_id = "3333444455556666"
    cover_png = tmp_path / "cover.png"
    mp3_path = config.UPLOADS_DIR / f"{mp3_id}.mp3"
    subprocess.run([
        config.FFMPEG, "-y", "-v", "error",
        "-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.1", "-frames:v", "1", str(cover_png),
    ], check=True)
    subprocess.run([
        config.FFMPEG, "-y", "-v", "error",
        "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=44100:duration=1.5",
        "-i", str(cover_png),
        "-map", "0:a", "-map", "1:v",
        "-c:a", "libmp3lame", "-b:a", "128k", "-c:v", "png",
        "-id3v2_version", "3", "-disposition:v:0", "attached_pic",
        str(mp3_path),
    ], check=True)
    assert asyncio.run(speech._has_video_stream(mp3_path)) is False

    job_mp3 = Job(module="speech", task="clean", params={"source": {"upload": mp3_id}, "sourceName": "song_with_cover.mp3"})
    res_mp3 = asyncio.run(speech.clean(job_mp3))
    assert res_mp3["video"] is None
    assert not (job_mp3.dir / "voice.mp4").exists()
    for fname in ("voice.m4a", "voice.wav", "background.wav"):
        assert (job_mp3.dir / fname).is_file()


def test_clean_video_copy_fallback_and_missing_model(monkeypatch, tmp_path):
    import subprocess

    _setup_dirs(monkeypatch, tmp_path)

    # 1. Missing model raises JobFailed.
    aud_id = "4444555566667777"
    _write_stereo_wav(config.UPLOADS_DIR / f"{aud_id}.wav", seconds=1.5)
    job_missing = Job(module="speech", task="clean", params={"source": {"upload": aud_id}})
    with pytest.raises(JobFailed):
        asyncio.run(speech.clean(job_missing))

    # 2. When -c:v copy fails, clean retries with libx264 and succeeds.
    _install_fake_model("music/htdemucs/htdemucs-q8_0.gguf")
    vid_id = "5555666677778888"
    vid_path = config.UPLOADS_DIR / f"{vid_id}.mp4"
    subprocess.run([
        config.FFMPEG, "-y", "-v", "error",
        "-f", "lavfi", "-i", "color=c=green:s=160x90:r=15:d=1.5",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1.5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(vid_path),
    ], check=True)

    base_fake_run, _ = _make_fake_clean_runner()
    seen_codecs = []

    async def fail_copy_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if "-c:v" in cmd_str:
            codec = cmd_str[cmd_str.index("-c:v") + 1]
            seen_codecs.append(codec)
            if codec == "copy":
                raise RuntimeError("simulated copy failure")
        return await base_fake_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fail_copy_run)
    job_fb = Job(module="speech", task="clean", params={"source": {"upload": vid_id}, "sourceName": "clip.mp4"})
    res_fb = asyncio.run(speech.clean(job_fb))
    assert seen_codecs == ["copy", "libx264"]
    assert res_fb["video"] == "voice.mp4"
    assert (job_fb.dir / "voice.mp4").is_file()


def test_no_lone_last_word_line():
    text = "Enfin, on assemble le tout avec de la colle et beaucoup de patience."
    words = speech._estimate_word_timings(speech._tokenize_display(text), 0.0, 4.0)
    cues = speech._build_srt_from_words(words, 60, total_duration=4.0)
    assert len(cues) == 2 and all(15 < len(line) <= 60 for _, _, line in cues)
    assert " ".join(line for _, _, line in cues) == text
    assert cues[0][1] <= cues[1][0]


# ---- Ming 3.0 TTS & Voice Design tests ----

MING_MODEL_REL = "audio/Ming-3.0-TTS-0.5B-GGUF/ming-3.0-tts-0.5b-q8_0.gguf"


def _req_options(cmd: list[str]) -> list[str]:
    return [cmd[i + 1] for i, tok in enumerate(cmd) if tok == "--request-option" and i + 1 < len(cmd)]


def test_ming_clon_presets_clone_languages_and_library_ref(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model(MING_MODEL_REL)
    _install_fake_model("audio/Kokoro-82M-GGUF/kokoro-82m-q8_0.gguf")
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")

    commands = []
    asr_reply = {"text": "Bonjour tout le monde."}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "asr":
            return f"text_output={asr_reply['text']}\n"
        if "--out" in cmd_str:
            Path(cmd_str[cmd_str.index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 2.4

    async def fake_to_wav16k(job, src, dest):
        _write_mono_wav(dest, seconds=5.0)
        return 5.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)
    monkeypatch.setattr(speech, "to_wav16k", fake_to_wav16k)

    # 1. French preset + Chinese text + auto language -> Ming clon with language=zh.
    job_fr_zh = Job(
        module="speech", task="synthesize",
        params={"text": "今天我们在巴黎测试多语言配音。", "voice": {"preset": "fr_femme_douce"}, "model": "speech.ming"},
    )
    res_fr_zh = asyncio.run(speech.synthesize(job_fr_zh))
    cmd = commands[-1]
    assert cmd[cmd.index("--family") + 1] == "ming3_tts"
    assert cmd[cmd.index("--task") + 1] == "clon"
    assert cmd[cmd.index("--voice-ref") + 1] == str(config.ASSETS_DIR / "voices" / "fr_femme_douce.wav")
    opts = _req_options(cmd)
    assert f"reference_text={EXPECTED_FRENCH_REF_TEXT}" in opts
    assert "language=zh" in opts
    assert res_fr_zh["engine"] == "ming3_tts"
    assert res_fr_zh["language"] == "zh"

    # 2. French big numbers still run through _speakable on Ming.
    commands.clear()
    job_fr_num = Job(
        module="speech", task="synthesize",
        params={"text": "Le budget est de 2 500 euros.", "voice": {"preset": "fr_homme_grave"}, "model": "speech.ming", "language": "fr"},
    )
    asyncio.run(speech.synthesize(job_fr_num))
    cmd_num = commands[-1]
    assert cmd_num[cmd_num.index("--text") + 1] == "Le budget est de deux mille cinq cents euros."
    assert "language=fr" in _req_options(cmd_num)

    # 3. Chinese preset uses Kokoro _preset_reference + Ming clon for Spanish.
    commands.clear()
    job_zh_es = Job(
        module="speech", task="synthesize",
        params={"text": "Hola a todos, bienvenidos.", "voice": {"preset": "zf_xiaoxiao"}, "model": "speech.ming", "language": "es"},
    )
    res_zh_es = asyncio.run(speech.synthesize(job_zh_es))
    assert any("kokoro_tts" in c for c in commands)
    cmd_es = [c for c in commands if "ming3_tts" in c][-1]
    assert cmd_es[cmd_es.index("--task") + 1] == "clon"
    assert f"reference_text={speech.PRESET_REF_TEXT}" in _req_options(cmd_es)
    assert "language=es" in _req_options(cmd_es)
    assert res_zh_es["engine"] == "ming3_tts"
    assert res_zh_es["language"] == "es"

    # 4. Clone voice with Japanese (kana) & Korean (hangul) auto-detection, including {library, file} ref.
    lib_id = "abcdef123456"
    _write_mono_wav(config.LIBRARY_DIR / lib_id / "speech.wav", seconds=5.0)
    commands.clear()
    job_ja = Job(
        module="speech", task="synthesize",
        params={"text": "今日はいい天気ですね。", "voice": {"clone": {"library": lib_id, "file": "speech.wav"}}, "model": "speech.ming"},
    )
    res_ja = asyncio.run(speech.synthesize(job_ja))
    cmd_ja = [c for c in commands if "ming3_tts" in c][-1]
    assert "language=ja" in _req_options(cmd_ja)
    assert "reference_text=Bonjour tout le monde." in _req_options(cmd_ja)
    assert res_ja["language"] == "ja"

    commands.clear()
    job_ko = Job(
        module="speech", task="synthesize",
        params={"text": "안녕하세요, 만나서 반갑습니다.", "voice": {"clone": {"library": lib_id, "file": "speech.wav"}}, "model": "speech.ming"},
    )
    res_ko = asyncio.run(speech.synthesize(job_ko))
    cmd_ko = [c for c in commands if "ming3_tts" in c][-1]
    assert "language=ko" in _req_options(cmd_ko)
    assert res_ko["language"] == "ko"


def test_ming_vdes_and_missing_model_and_limits(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model("audio/Qwen3-TTS-12Hz-0.6B-Base-GGUF/qwen3-tts-12hz-0.6b-base-q8_0.gguf")

    # 1. voice.design when Ming is NOT installed raises JobFailed prompting to download.
    job_no_ming = Job(
        module="speech", task="synthesize",
        params={"text": "你好世界", "voice": {"design": "沉稳的中年男声纪录片旁白"}, "model": "speech.tts"},
    )
    with pytest.raises(JobFailed) as exc_info:
        asyncio.run(speech.synthesize(job_no_ming))
    assert "Ming 3.0" in str(exc_info.value)

    # 2. Empty or >200 char design description raises JobFailed.
    _install_fake_model(MING_MODEL_REL)
    for bad in ("   ", "声" * 201):
        with pytest.raises(JobFailed):
            asyncio.run(speech.synthesize(Job(module="speech", task="synthesize", params={"text": "你好", "voice": {"design": bad}})))

    # 3. voice.design with non-ming model automatically uses Ming (--task vdes, verbatim instruct, no voice-ref).
    commands = []

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        if "--out" in cmd_str:
            Path(cmd_str[cmd_str.index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 3.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)

    instruct = "A warm, calm female storyteller with gentle pacing"
    job_vdes = Job(
        module="speech", task="synthesize",
        params={"text": "Bonjour à tous, bienvenue dans notre histoire.", "voice": {"design": instruct}, "model": "speech.tts"},
    )
    res_vdes = asyncio.run(speech.synthesize(job_vdes))
    assert len(commands) == 1
    cmd = commands[0]
    assert cmd[cmd.index("--family") + 1] == "ming3_tts"
    assert cmd[cmd.index("--task") + 1] == "vdes"
    assert "--voice-ref" not in cmd
    opts = _req_options(cmd)
    assert f"instruct={instruct}" in opts
    assert "language=fr" in opts
    assert not any(o.startswith("reference_text=") for o in opts)
    assert res_vdes["engine"] == "ming3_tts"
    assert res_vdes["language"] == "fr"


@pytest.mark.parametrize("lang", ["pt", "it", "ru"])
def test_ming_rejects_unsupported_languages(monkeypatch, tmp_path, lang):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model(MING_MODEL_REL)

    for voice in ({"preset": "fr_femme_pro"}, {"design": "沉稳男声"}):
        job = Job(
            module="speech", task="synthesize",
            params={"text": "Test sentence", "voice": voice, "model": "speech.ming", "language": lang},
        )
        with pytest.raises(JobFailed) as exc_info:
            asyncio.run(speech.synthesize(job))
        assert "Qwen3-TTS" in str(exc_info.value)


def test_ming_auto_selection_and_zh_french_override(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model(MING_MODEL_REL)
    _install_fake_model("audio/Qwen3-TTS-12Hz-0.6B-Base-GGUF/qwen3-tts-12hz-0.6b-base-q8_0.gguf")
    _install_fake_model("audio/Kokoro-82M-GGUF/kokoro-82m-q8_0.gguf")
    _install_fake_model("audio/Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf")

    commands = []
    asr_reply = {"text": "Bonjour à tous."}

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        commands.append(cmd_str)
        if "--task" in cmd_str and cmd_str[cmd_str.index("--task") + 1] == "asr":
            return f"text_output={asr_reply['text']}\n"
        if "--out" in cmd_str:
            Path(cmd_str[cmd_str.index("--out") + 1]).write_bytes(b"RIFF")
        return ""

    async def fake_finish(job, wav, m4a):
        m4a.write_bytes(b"m4a")

    async def fake_probe(path):
        return 2.0

    async def fake_to_wav16k(job, src, dest):
        _write_mono_wav(dest, seconds=5.0)
        return 5.0

    monkeypatch.setattr(Job, "run", fake_run)
    monkeypatch.setattr(media, "finish_audio", fake_finish)
    monkeypatch.setattr(media, "probe_duration", fake_probe)
    monkeypatch.setattr(speech, "to_wav16k", fake_to_wav16k)

    # 1. French preset reading Chinese / English / Spanish with no model -> auto Ming.
    for text, lang, expected_lang in [
        ("你好，很高兴认识大家。", "", "zh"),
        ("Hello everyone, welcome to the show.", "", "en"),
        ("Hola mundo, bienvenidos.", "es", "es"),
    ]:
        res = asyncio.run(speech.synthesize(Job(
            module="speech", task="synthesize",
            params={"text": text, "voice": {"preset": "fr_femme_douce"}, "language": lang},
        )))
        assert res["engine"] == "ming3_tts"
        assert res["language"] == expected_lang

    # 2. French preset reading French with no model -> stays on Qwen3-TTS.
    res_same = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "Bonjour tout le monde, bienvenue à Paris.", "voice": {"preset": "fr_femme_douce"}},
    )))
    assert res_same["engine"] == "qwen3_tts"

    # 3. French preset reading Chinese: Qwen3-TTS garbles it, so Ming takes over even when Qwen was picked.
    res_explicit = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "你好世界", "voice": {"preset": "fr_femme_douce"}, "model": "speech.tts"},
    )))
    assert res_explicit["engine"] == "ming3_tts"

    # 4. French preset reading Portuguese (unsupported by Ming) with no model -> stays on Qwen3-TTS.
    res_pt = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "Olá mundo", "voice": {"preset": "fr_femme_douce"}, "language": "pt"},
    )))
    assert res_pt["engine"] == "qwen3_tts"

    # 5. Chinese preset reading French when Ming IS installed -> uses Ming instead of erroring.
    res_zh_fr = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "Bonjour Paris, il y a 2 500 invités.", "voice": {"preset": "zf_xiaoxiao"}, "language": "fr"},
    )))
    assert res_zh_fr["engine"] == "ming3_tts"
    assert res_zh_fr["language"] == "fr"

    # 6. Chinese preset reading pure Chinese / mixed zh+en -> preserves Kokoro / Qwen3-TTS.
    res_zh_pure = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "今天天气真好，我们出去走走吧。", "voice": {"preset": "zf_xiaoxiao"}},
    )))
    assert res_zh_pure["engine"] == "kokoro"

    res_zh_mixed = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "今天我们测试 TopLocal Studio 的配音", "voice": {"preset": "zf_xiaoxiao"}},
    )))
    assert res_zh_mixed["engine"] == "qwen3_tts"

    # 7. Cloned French voice reading Chinese (no model) -> auto Ming; reading French -> Qwen3-TTS.
    upload_id = "9988776655443322"
    _write_mono_wav(config.UPLOADS_DIR / f"{upload_id}.wav", seconds=5.0)
    res_clone_cross = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "你好，这是跨语言声音克隆测试。", "voice": {"clone": {"upload": upload_id}}},
    )))
    assert res_clone_cross["engine"] == "ming3_tts"
    assert res_clone_cross["language"] == "zh"

    res_clone_same = asyncio.run(speech.synthesize(Job(
        module="speech", task="synthesize",
        params={"text": "Bonjour à tous, bienvenue à Paris.", "voice": {"clone": {"upload": upload_id}}},
    )))
    assert res_clone_same["engine"] == "qwen3_tts"


def test_ming_long_text_chunking_and_real_ffmpeg_concat(monkeypatch, tmp_path):
    _setup_dirs(monkeypatch, tmp_path)
    _install_fake_model(MING_MODEL_REL)

    real_run = Job.run
    ming_cmds = []

    async def fake_run(self, cmd, *, cwd=None, log_name="engine.log", on_line=None, env=None):
        cmd_str = [str(c) for c in cmd]
        if "--family" in cmd_str and cmd_str[cmd_str.index("--family") + 1] == "ming3_tts":
            ming_cmds.append(cmd_str)
            out_path = Path(cmd_str[cmd_str.index("--out") + 1])
            _write_mono_wav(out_path, seconds=0.8, rate=24000)
            return ""
        # Let real ffmpeg run for concatenation and m4a encoding.
        return await real_run(self, cmd, cwd=cwd, log_name=log_name, on_line=on_line, env=env)

    monkeypatch.setattr(Job, "run", fake_run)

    # 1. Long Chinese text in design mode: chunk 0 uses vdes, chunks 1..N-1 clone chunk 0 with its text.
    zh_sentence = "清晨的阳光洒在安静的街道上，行人们开始了一天的忙碌生活。"  # 28 chars
    long_zh = zh_sentence * 25  # 700 chars
    job_design = Job(
        module="speech", task="synthesize",
        params={"text": long_zh, "voice": {"design": "沉稳的中年男声纪录片旁白"}},
    )
    res_design = asyncio.run(speech.synthesize(job_design))
    assert res_design["engine"] == "ming3_tts"
    assert len(ming_cmds) > 2
    first_cmd = ming_cmds[0]
    first_text = first_cmd[first_cmd.index("--text") + 1]
    first_out = first_cmd[first_cmd.index("--out") + 1]
    assert first_cmd[first_cmd.index("--task") + 1] == "vdes"
    assert "instruct=沉稳的中年男声纪录片旁白" in _req_options(first_cmd)
    assert len(first_text) <= speech.MING_FIRST_CHUNK_CJK
    for later_cmd in ming_cmds[1:]:
        assert later_cmd[later_cmd.index("--task") + 1] == "clon"
        assert later_cmd[later_cmd.index("--voice-ref") + 1] == first_out
        assert f"reference_text={first_text}" in _req_options(later_cmd)
        assert len(later_cmd[later_cmd.index("--text") + 1]) <= speech.MING_CHUNK_LIMIT_CJK
    assert "".join(c[c.index("--text") + 1] for c in ming_cmds) == long_zh
    # 0.8 s per chunk and 0.2 s between them
    assert res_design["duration"] == pytest.approx(len(ming_cmds) - 0.2, abs=0.15)
    assert (job_design.dir / "speech.wav").is_file()
    assert (job_design.dir / "speech.m4a").is_file()
    assert not (job_design.dir / "ming_chunks").exists()

    # 2. Long Latin text in clon mode: chunks within the limit, all use clon with the preset ref.
    ming_cmds.clear()
    en_sentence = "The morning train crosses the valley while the mist lifts above the hills."
    long_en = " ".join([en_sentence] * 18)  # ~1313 chars
    job_latin = Job(
        module="speech", task="synthesize",
        params={"text": long_en, "voice": {"preset": "fr_documentaire"}, "model": "speech.ming", "language": "en"},
    )
    res_latin = asyncio.run(speech.synthesize(job_latin))
    assert res_latin["engine"] == "ming3_tts"
    assert len(ming_cmds) > 2
    for cmd in ming_cmds:
        assert cmd[cmd.index("--task") + 1] == "clon"
        assert cmd[cmd.index("--voice-ref") + 1] == str(config.ASSETS_DIR / "voices" / "fr_documentaire.wav")
        assert len(cmd[cmd.index("--text") + 1]) <= speech.MING_CHUNK_LIMIT_LATIN
    assert " ".join(c[c.index("--text") + 1] for c in ming_cmds) == long_en
    assert res_latin["duration"] == pytest.approx(len(ming_cmds) - 0.2, abs=0.15)
    assert not (job_latin.dir / "ming_chunks").exists()


@pytest.mark.parametrize("text, lang", [
    ("Señoras y señores, el equipo presentará el tráiler.", "es"), ("El equipo no viene con los niños por la noche", "es"),
    ("Wir gehen heute mit der Gruppe und das ist schön.", "de"), ("Bonjour à tous, bienvenue à Abidjan.", "fr"),
    ("Ladies and gentlemen, welcome to the show.", "en"), ("各位来宾", "zh"), ("こんにちは世界", "ja"), ("안녕하세요", "ko"),
])
def test_detect_tts_language(text, lang):
    assert speech._detect_tts_language(text) == lang


@pytest.mark.parametrize("text,expected", [
    ("票价 2500 法郎", "票价 两千五百 法郎"),
    ("12,500元", "一万二千五百元"),
    ("共120000人", "共十二万人"),
    ("100200和1005", "十万零二百和一千零五"),
    ("20000500", "两千万零五百"),
    ("300001000", "三亿零一千"),
    ("2026年上映", "二零二六年上映"),
    ("1500.5米", "一千五百点五米"),
    ("电话13800138000，型号A3200，25岁", "电话13800138000，型号A3200，25岁"),
    ("010-88886666", "010-88886666"),
])
def test_chinese_numbers_are_spelled_out(text, expected):
    assert speech._speakable(text, "zh") == expected


def test_designed_voice_starts_with_a_short_reference_chunk():
    text = "Mesdames et messieurs, bienvenue au festival. " + "Le tournage a duré quatre mois dans la lagune et la ville. " * 20
    chunks = speech._split_ming_chunks(text, "fr", designed=True)
    assert len(chunks[0]) <= speech.MING_FIRST_CHUNK_LATIN
    assert all(len(c) <= speech.MING_CHUNK_LIMIT_LATIN for c in chunks)
    assert " ".join(chunks).split() == text.split()


def test_long_ming_reference_is_cut_in_a_pause_and_transcribed_again(tmp_path, monkeypatch):
    rate, ref = 16000, tmp_path / "ref.wav"
    loud = struct.pack("<h", 9000) * (rate // 10)
    with wave.open(str(ref), "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(b"".join(bytes(rate // 10 * 2) if i in (80, 81) else loud for i in range(200)))

    async def fake_text(job, path):
        return f"cut {path.name}"

    monkeypatch.setattr(speech, "_reference_text", fake_text)
    job = type("J", (), {"dir": tmp_path})()
    short, text = asyncio.run(speech._shorten_ming_reference(job, ref, "full text"))
    with wave.open(str(short)) as w:
        assert 8.0 <= w.getnframes() / rate <= 8.2
    assert text == "cut voice-ref-short.wav"
    with wave.open(str(ref), "rb") as w:
        frames = w.readframes(9 * rate)
    with wave.open(str(ref), "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(frames)
    assert asyncio.run(speech._shorten_ming_reference(job, ref, "full text")) == (ref, "full text")
