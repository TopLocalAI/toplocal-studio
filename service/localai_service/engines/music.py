"""Music module: ACE-Step 1.5 Turbo, YuE2, HTDemucs (stems), and Magenta RealTime 3 (accompany) via audio.cpp."""
import asyncio
import json
import math
import random
import re
import shutil
import time
import wave
from pathlib import Path

from .. import catalog, config, system, uploads
from ..i18n import tr
from ..jobs import Job, JobFailed
from . import llm, media

STYLE_CAPTIONS = {
    # 17 international & orchestral genres (each 15-30 words: rhythm, signature instruments, BPM, vocal style)
    "Afrobeat": (
        "Afro-fusion syncopated groove with shekere, talking drum, deep rolling bass, "
        "bright highlife guitar licks, punchy horn stabs, melodic call-and-response vocals, 102-108 BPM"
    ),
    "Amapiano": (
        "South African deep house groove with resonant log drum basslines, crisp shaker patterns, "
        "lush electric piano chords, airy pads, laid-back soulful vocals, 110-115 BPM"
    ),
    "Afro Rap": (
        "Afro-trap bouncing percussion with punchy 808 sub-bass, syncopated rimshots, talking drum accents, "
        "moody synth plucks, confident rhythmic rap delivery and catchy hooks, 98-106 BPM"
    ),
    "Afro Pop": (
        "Sunlit contemporary Afropop rhythm with crisp rimshot grooves, plucked acoustic guitar, "
        "warm synth bass, bright marimba riffs, smooth melodic singing and singalong chorus, 104-112 BPM"
    ),
    "Coupé-Décalé": (
        "High-energy Ivorian dance beat with fast syncopated drum programming, vibrant atalaku hype shouts, "
        "sparkling soukous electric guitar arpeggios, driving bass, festive call-and-response vocals, 126-132 BPM"
    ),
    "Zouglou": (
        "Lively Ivorian zouglou rhythm with upbeat hand percussion, bouncy syncopated drums, "
        "melodic electric guitar riffs, warm brass accents, storytelling lead singing with spirited choir backing, 114-122 BPM"
    ),
    "Kompa": (
        "Haitian konpa dirèk dance groove with steady tanbou drums, crisp cowbell pulse, "
        "smooth clean electric guitar melodies, warm synth horns, romantic crooning vocals, 92-100 BPM"
    ),
    "Zouk": (
        "Sensual French Caribbean zouk rhythm with syncopated snare pulse, silky keyboard pads, "
        "warm round bass, bright horn stabs, intimate smooth melodic vocals, 88-98 BPM"
    ),
    "Dancehall": (
        "Driving Jamaican dancehall riddim with punchy dembow drum pattern, heavy sub-bass, "
        "sharp synth stabs, percussive hi-hats, energetic patois-inflected deejay chanting and singjay hooks, 95-105 BPM"
    ),
    "Reggae": (
        "Laid-back roots reggae one-drop rhythm with crisp offbeat electric guitar skank, "
        "warm organ bubble, deep dub bassline, brass swells, soulful conscious singing, 72-82 BPM"
    ),
    "R&B": (
        "Smooth contemporary R&B pocket with crisp snare snaps, lush Rhodes electric piano, "
        "deep warm bass, subtle guitar flourishes, expressive soulful vocals with velvety harmonies, 78-92 BPM"
    ),
    "African Gospel": (
        "Uplifting African praise and worship groove with driving live drums, bright highlife guitar, "
        "rich Hammond organ, joyful brass, soaring passionate lead vocal with full gospel choir, 112-124 BPM"
    ),
    "Hip-hop": (
        "Classic boom-bap and modern hip-hop drums with punchy kick-snare groove, warm sampled piano chops, "
        "deep 808 bass, crisp hi-hats, tight rhythmic rap flow, 86-96 BPM"
    ),
    "French Rap": (
        "Modern French rap beat with crisp trap hi-hats, melancholic minor-key piano and guitar loops, "
        "heavy sliding 808 bass, sharp rhythmic French flow and melodic auto-tuned hook, 120-132 BPM"
    ),
    "非洲传统音乐": (
        "Traditional African acoustic ensemble with polyrhythmic djembe and talking drums, "
        "resonant kora harp, balafon xylophone, earthy shakers, authentic call-and-response chanting vocals, 100-116 BPM"
    ),
    "电影配乐": (
        "Evocative cinematic film score with sweeping orchestral strings, resonant French horns, "
        "delicate piano motifs, deep taiko percussion swells, atmospheric choral textures, 70-95 BPM"
    ),
    "交响管弦": (
        "Grand symphonic orchestral arrangement with lush violins and cellos, expressive woodwinds, "
        "noble brass fanfares, resonant timpani rolls, dramatic dynamic swells and classical phrasing, 68-92 BPM"
    ),
    # Existing genres, moods, vocals, instruments
    "华语流行": "Mandopop", "流行": "pop", "摇滚": "rock", "民谣": "acoustic folk", "电子": "electronic",
    "说唱": "hip hop", "爵士": "jazz", "古风": "Chinese traditional instruments, guofeng",
    "城市夜色": "neon city night atmosphere", "温柔": "warm and tender", "欢快": "upbeat and joyful",
    "伤感": "melancholic", "热血": "energetic and anthemic", "治愈": "soothing and healing",
    "电影感": "cinematic",
    "女声": "female lead vocal", "男声": "male lead vocal", "合唱": "choir harmonies, group chorus vocals",
    "钢琴": "piano", "吉他": "guitar", "合成器": "analog synthesizers", "弦乐": "strings",
    "非洲打击乐": "African percussion, djembe, talking drum, shekere", "贝斯": "deep electric bass",
}
VOCAL_STYLES = {"女声", "男声", "合唱"}
MUSIC_LANGUAGES = {"zh", "en", "fr"}
REPAINT_MIN_SECONDS = 3.0
REPAINT_MAX_SECONDS = 60.0
REPAINT_CROSSFADE = 0.15
REPAINT_SAMPLE_RATE = 48000
ACCOMPANY_MIN_SECONDS = 3.0
ACCOMPANY_MAX_SECONDS = 300.0
ACCOMPANY_SAMPLE_RATE = 48000
ACCOMPANY_STYLE_MAX_CHARS = 200
# Magenta RealTime 3 expects target_role names joined in this fixed order.
ACCOMPANY_ROLE_ORDER = ("bass", "drums", "other")
ACCOMPANY_VALID_PARTS = set(ACCOMPANY_ROLE_ORDER)
# These only change how the edges blend. Over 24 runs "aggressive" sang the new words most accurately
# (0.71 against 0.63), and the original audio is put back outside the selection anyway.
REPAINT_STRENGTHS = {
    "light": ("conservative", "0.3"),
    "balanced": ("balanced", "0.5"),
    "strong": ("aggressive", "1.0"),
}
SECTION_TAGS = {"主歌": "Verse", "副歌": "Chorus", "前副歌": "Pre-Chorus", "预副歌": "Pre-Chorus",
                "桥段": "Bridge", "间奏": "Instrumental", "前奏": "Intro", "尾奏": "Outro"}


def _normalize_lyrics(text: str) -> str:
    for zh, en in SECTION_TAGS.items():
        text = text.replace(f"[{zh}]", f"[{en}]").replace(f"【{zh}】", f"[{en}]")
    return text.strip()


def _caption(styles: list[str], description: str, instrumental: bool, arrangement: str = "") -> str:
    # Drop vocal-type tags in instrumental mode so they never contradict "Instrumental only".
    chosen = [s for s in styles if not (instrumental and s in VOCAL_STYLES)]
    parts = [STYLE_CAPTIONS.get(s, s) for s in chosen]
    description = description.strip()
    arrangement = arrangement.strip()[:300]
    segments: list[str] = []
    if parts:
        segments.append(", ".join(parts))
    elif not description and not arrangement:
        # Only fall back to default pop when the user supplied no style, description, or arrangement.
        segments.append("polished contemporary pop")
    if description:
        segments.append(description)
    if arrangement:
        segments.append(arrangement)
    caption = ". ".join(segments)
    caption += ". Instrumental only, no vocals." if instrumental else ". Clear lead vocal, memorable chorus."
    return caption + " Modern, detailed stereo production."


def _title(lyrics: str, description: str) -> str:
    for line in lyrics.splitlines():
        line = line.strip()
        if line and not line.startswith("["):
            return line[:14]
    return (description or tr("本地新作"))[:14]


async def _tick(job: Job, expected: float, start: float, stop: asyncio.Event, lo: float, hi: float, labels):
    while not stop.is_set():
        frac = min(1.0, (time.time() - start) / expected)
        label = labels[min(len(labels) - 1, int(frac * len(labels)))]
        job.update(lo + (hi - lo) * frac * 0.97, tr(label))
        try:
            await asyncio.wait_for(stop.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            pass


async def generate(job: Job) -> dict:
    p = job.params
    mode = p.get("mode", "prompt")
    text = str(p.get("text", "")).strip()
    styles = [str(s) for s in p.get("styles", [])][:6]
    arrangement = str(p.get("arrangement", "")).strip()[:300]
    req_lang = str(p.get("language") or "").strip().lower()
    lang = req_lang if req_lang in MUSIC_LANGUAGES else ""
    # The model picker sends a model id; older clients send engine=chinese.
    engine = "chinese" if p.get("model") == "music.yue2" or p.get("engine") == "chinese" else "standard"
    duration = max(30, min(300, int(p.get("duration", 120))))
    seed = int(p.get("seed") or random.randint(1, 2**31 - 1))
    if not text:
        raise JobFailed(tr("请先输入歌曲描述或歌词"))

    instrumental = mode == "instrumental"
    description = "" if mode == "lyrics" else text
    if mode == "lyrics":
        lyrics = _normalize_lyrics(text)
        if not lang:
            lang = llm.detect_language(lyrics, lyrics=True)
    elif instrumental:
        lyrics = "[instrumental]"
    else:
        if not lang:
            lang = llm.detect_language(text)
        job.update(3, tr("正在写歌词"))
        lyrics = await llm.write_lyrics(job, text, styles, seed, lang)

    # YuE2 only sings Chinese and English; route French vocals to ACE-Step.
    if engine == "chinese" and (instrumental or lang == "fr"):
        engine = "standard"

    if instrumental:
        job.set_title("纯音乐 · {text}", text=text[:10])
    else:
        job.title = _title(lyrics, description)
    job.params = {**p, "seed": seed, "lyrics": lyrics}
    job.save()

    wav = job.dir / "audio.wav"
    if engine == "chinese" and not instrumental:
        yue2_model = catalog.model_path("music.yue2")
        if yue2_model is None:
            raise JobFailed(tr("音乐模型未安装，请在设置里下载"))
        model_dir = yue2_model.parent
        style = ("Chinese, " if lang == "zh" else "English, ") + _caption(styles, description, False, arrangement)
        cmd = [config.AUDIOCPP_CLI, "--task", "gen", *system.audio_backend_args(), "--family", "yue2",
               "--model", model_dir, "--lyrics", lyrics, "--request-option", f"style={style}",
               "--seed", seed, "--out", wav]
        expected = 25 + 7.0 * max(8, len([l for l in lyrics.splitlines() if l and not l.startswith("[")]))
    else:
        model = catalog.model_path("music.ace")
        if model is None:
            raise JobFailed(tr("音乐模型未安装，请在设置里下载"))
        cmd = [config.AUDIOCPP_CLI, "--task", "gen", *system.audio_backend_args(), "--family", "ace_step",
               "--model", model, "--task-route", "text2music",
               "--text", _caption(styles, description, instrumental, arrangement),
               "--duration-seconds", duration, "--seed", seed, "--out", wav]
        if not instrumental:
            cmd += ["--lyrics", lyrics, "--language", lang]
        expected = 15 + 0.65 * duration

    stop = asyncio.Event()
    ticker = asyncio.create_task(_tick(job, expected, time.time(), stop, 10, 92,
                                       ["正在规划旋律与结构", "正在生成演唱与编曲", "正在完成混音"]))
    try:
        await job.run(cmd, cwd=config.AUDIOCPP_ROOT, log_name="music.log")
    finally:
        stop.set()
        await ticker
    if not wav.exists():
        raise JobFailed(tr("生成完成，但没有找到音频文件"))

    job.update(95, tr("正在完成音频文件"))
    m4a = job.dir / "audio.m4a"
    await media.finish_audio(job, wav, m4a)
    return {"audio": "audio.m4a", "wav": "audio.wav", "duration": await media.probe_duration(m4a),
            "lyrics": lyrics, "engine": engine, "language": lang}


def _source_title(ref, source: Path, source_name: str | None) -> str:
    if isinstance(ref, dict) and ref.get("library"):
        meta = config.LIBRARY_DIR / str(ref["library"]) / "job.json"
        try:
            title = json.loads(meta.read_text(encoding="utf-8")).get("title")
            if title:
                return str(title)[:20]
        except (OSError, ValueError):
            pass
    return (Path(source_name or source.name).stem or tr("歌曲"))[:20]


async def stems(job: Job) -> dict:
    model = catalog.model_path("music.stems")
    if model is None:
        raise JobFailed(tr("分轨模型未安装，请在设置里下载"))

    p = job.params
    ref = p.get("source")
    source = uploads.resolve(ref)
    job.set_title("分轨 · {name}", name=_source_title(ref, source, p.get("sourceName")))
    job.save()

    mix = job.dir / "mix.wav"
    stems_dir = job.dir / "stems"
    try:
        job.update(3, tr("正在读取音频"))
        try:
            await job.run([
                config.FFMPEG, "-y", "-v", "error", "-i", source, "-vn",
                "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", mix,
            ], log_name="ffmpeg.log")
        except RuntimeError:
            raise JobFailed(tr("没有检测到有效的音频"))

        if not mix.exists():
            raise JobFailed(tr("没有检测到有效的音频"))
        try:
            with wave.open(str(mix)) as w:
                duration = w.getnframes() / w.getframerate() if w.getframerate() else 0.0
        except (wave.Error, OSError):
            duration = 0.0
        if duration < 0.3:
            raise JobFailed(tr("没有检测到有效的音频"))

        # Measured ~16 s for a 45 s song on HTDemucs.
        expected = max(5.0, duration * (16.0 / 45.0))
        cmd = [
            config.AUDIOCPP_CLI, "--task", "sep", "--family", "htdemucs",
            "--model", model, *system.audio_backend_args(),
            "--audio", mix, "--out-dir", stems_dir,
        ]
        stop = asyncio.Event()
        ticker = asyncio.create_task(_tick(job, expected, time.time(), stop, 10, 88,
                                           ["正在加载分轨模型", "正在分离人声与乐器", "正在输出各条音轨"]))
        try:
            await job.run(cmd, cwd=config.AUDIOCPP_ROOT, log_name="stems.log")
        finally:
            stop.set()
            await ticker

        # Move stems to job.dir root because the file server only serves single-level filenames.
        stem_names = ("vocals", "drums", "bass", "other")
        for stem_name in stem_names:
            src_stem = stems_dir / f"{stem_name}.wav"
            if not src_stem.exists():
                raise JobFailed(tr("分轨完成，但没有找到音轨文件"))
            src_stem.replace(job.dir / f"{stem_name}.wav")

        job.update(92, tr("正在合成伴奏"))
        acc = job.dir / "accompaniment.wav"
        await job.run([
            config.FFMPEG, "-y", "-v", "error",
            "-i", job.dir / "drums.wav",
            "-i", job.dir / "bass.wav",
            "-i", job.dir / "other.wav",
            "-filter_complex", "amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.891:level=false",
            "-c:a", "pcm_s16le", acc,
        ], log_name="ffmpeg.log")
        if not acc.exists():
            raise JobFailed(tr("分轨完成，但没有找到音轨文件"))
    finally:
        mix.unlink(missing_ok=True)
        shutil.rmtree(stems_dir, ignore_errors=True)

    return {
        "stems": {
            "vocals": "vocals.wav",
            "drums": "drums.wav",
            "bass": "bass.wav",
            "other": "other.wav",
            "accompaniment": "accompaniment.wav",
        },
        "duration": duration,
    }


def _fmt_sec(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def _wav_sample_count(path: Path, sample_rate: int = REPAINT_SAMPLE_RATE) -> int | None:
    try:
        with wave.open(str(path)) as w:
            fr = w.getframerate()
            if fr <= 0:
                return None
            frames = w.getnframes()
            return frames if fr == sample_rate else round(frames * sample_rate / fr)
    except (wave.Error, OSError):
        return None


async def splice_repaint(
    original: Path,
    repainted: Path,
    out: Path,
    start: float,
    end: float,
    *,
    fade: float = REPAINT_CROSSFADE,
    sample_rate: int = REPAINT_SAMPLE_RATE,
    job: Job | None = None,
) -> None:
    """Replace audio outside [start, end] with original audio, crossfading both boundaries."""
    total = _wav_sample_count(original, sample_rate)
    if total is None:
        dur = await media.probe_duration(original)
        total = round(dur * sample_rate)
    if total <= 0:
        raise JobFailed(tr("没有检测到有效的音频"))

    s_idx = max(0, min(total, round(start * sample_rate)))
    e_idx = max(s_idx, min(total, round(end * sample_rate)))
    span = e_idx - s_idx
    if span <= 0:
        raise JobFailed(tr("结束时间必须大于开始时间"))

    # Keep crossfades inside [start, end] so samples strictly outside the selection stay pure original.
    fade_n = max(0, min(round(fade * sample_rate), span // 2))
    has_pre = s_idx > 0
    has_post = e_idx < total
    norm = f"aresample={sample_rate},aformat=sample_rates={sample_rate}:channel_layouts=stereo"

    if not has_pre and not has_post:
        filt = f"[1:a]{norm},apad=whole_len={total},atrim=start_sample=0:end_sample={total},asetpts=N/SR/TB[out]"
    else:
        parts = [f"[1:a]{norm},apad=whole_len={e_idx},atrim=start_sample={s_idx}:end_sample={e_idx},asetpts=N/SR/TB[mid]"]
        if has_pre and has_post:
            parts.append(f"[0:a]{norm},apad=whole_len={total},asplit=2[o1][o2]")
            parts.append(f"[o1]atrim=start_sample=0:end_sample={s_idx + fade_n},asetpts=N/SR/TB[pre]")
            parts.append(f"[o2]atrim=start_sample={e_idx - fade_n}:end_sample={total},asetpts=N/SR/TB[post]")
            if fade_n > 0:
                parts.append(f"[pre][mid]acrossfade=ns={fade_n}:c1=tri:c2=tri[pm]")
                parts.append(
                    f"[pm][post]acrossfade=ns={fade_n}:c1=tri:c2=tri,"
                    f"atrim=start_sample=0:end_sample={total},asetpts=N/SR/TB[out]"
                )
            else:
                parts.append(f"[pre][mid][post]concat=n=3:v=0:a=1,atrim=start_sample=0:end_sample={total}[out]")
        elif has_pre:
            parts.append(f"[0:a]{norm},apad=whole_len={total},atrim=start_sample=0:end_sample={s_idx + fade_n},asetpts=N/SR/TB[pre]")
            if fade_n > 0:
                parts.append(
                    f"[pre][mid]acrossfade=ns={fade_n}:c1=tri:c2=tri,"
                    f"atrim=start_sample=0:end_sample={total},asetpts=N/SR/TB[out]"
                )
            else:
                parts.append(f"[pre][mid]concat=n=2:v=0:a=1,atrim=start_sample=0:end_sample={total}[out]")
        else:
            parts.append(f"[0:a]{norm},apad=whole_len={total},atrim=start_sample={e_idx - fade_n}:end_sample={total},asetpts=N/SR/TB[post]")
            if fade_n > 0:
                parts.append(
                    f"[mid][post]acrossfade=ns={fade_n}:c1=tri:c2=tri,"
                    f"atrim=start_sample=0:end_sample={total},asetpts=N/SR/TB[out]"
                )
            else:
                parts.append(f"[mid][post]concat=n=2:v=0:a=1,atrim=start_sample=0:end_sample={total}[out]")
        filt = ";".join(parts)

    cmd = [
        config.FFMPEG, "-y", "-v", "error",
        "-i", original, "-i", repainted,
        "-filter_complex", filt,
        "-map", "[out]",
        "-ar", str(sample_rate), "-ac", "2", "-c:a", "pcm_s16le",
        out,
    ]
    if job is not None:
        await job.run(cmd, log_name="ffmpeg.log")
    else:
        proc = await asyncio.create_subprocess_exec(
            *[str(c) for c in cmd],
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        _, err = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg exited with {proc.returncode}: {err.decode(errors='replace').strip()}")


async def repaint(job: Job) -> dict:
    model = catalog.model_path("music.ace")
    if model is None:
        raise JobFailed(tr("音乐模型未安装，请在设置里下载"))

    p = job.params
    try:
        start = float(p["start"])
        end = float(p["end"])
    except (KeyError, TypeError, ValueError):
        raise JobFailed(tr("请指定有效的重做起止时间"))
    if not (math.isfinite(start) and math.isfinite(end)):
        raise JobFailed(tr("请指定有效的重做起止时间"))
    if start < 0:
        raise JobFailed(tr("开始时间不能小于 0 秒"))
    if end <= start:
        raise JobFailed(tr("结束时间必须大于开始时间"))
    span = end - start
    if span < REPAINT_MIN_SECONDS - 1e-6:
        raise JobFailed(tr("选段时长不能少于 3 秒"))
    if span > REPAINT_MAX_SECONDS + 1e-6:
        raise JobFailed(tr("选段时长不能超过 60 秒"))

    ref = p.get("source")
    source = uploads.resolve(ref)
    parent = str(ref["library"]) if isinstance(ref, dict) and ref.get("library") else None

    src_meta: dict = {}
    if parent:
        meta_path = config.LIBRARY_DIR / parent / "job.json"
        try:
            src_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            src_meta = {}
    src_params = src_meta.get("params") if isinstance(src_meta.get("params"), dict) else {}
    src_result = src_meta.get("result") if isinstance(src_meta.get("result"), dict) else {}

    # Avoid chaining "{name} · 重做 · 重做" on consecutive repaints.
    src_tpl = src_meta.get("titleTemplate")
    if (isinstance(src_tpl, list) and len(src_tpl) == 2 and src_tpl[0] == "{name} · 重做"
            and isinstance(src_tpl[1], dict) and src_tpl[1].get("name")):
        base_name = str(src_tpl[1]["name"])[:20]
    else:
        base_name = _source_title(ref, source, p.get("sourceName"))
    job.set_title("{name} · 重做", name=base_name)

    mode = str(p.get("mode") or src_params.get("mode") or "prompt")
    styles_raw = p["styles"] if p.get("styles") is not None else (src_params.get("styles") or [])
    styles = [str(s) for s in styles_raw][:6]
    arrangement_raw = p["arrangement"] if p.get("arrangement") is not None else (src_params.get("arrangement") or "")
    arrangement = str(arrangement_raw).strip()[:300]
    text_raw = p["text"] if p.get("text") is not None else (src_params.get("text") or "")
    text = str(text_raw).strip()
    description = "" if mode == "lyrics" else text

    if p.get("lyrics") is not None:
        raw_lyrics = str(p["lyrics"])
    else:
        raw_lyrics = str(src_result.get("lyrics") or src_params.get("lyrics") or (text if mode == "lyrics" else ""))

    raw_stripped = raw_lyrics.strip()
    if raw_stripped.lower() == "[instrumental]" or not raw_stripped:
        instrumental = True
        lyrics = "[instrumental]"
        lang = ""
    else:
        instrumental = False
        lyrics = _normalize_lyrics(raw_lyrics)
        req_lang = str(p.get("language") or "").strip().lower()
        if req_lang in MUSIC_LANGUAGES:
            lang = req_lang
        else:
            non_tag = "\n".join(l for l in lyrics.splitlines() if l.strip() and not l.strip().startswith("["))
            if non_tag:
                lang = llm.detect_language(non_tag, lyrics=True)
            else:
                src_lang = str(src_result.get("language") or src_params.get("language") or "").strip().lower()
                lang = src_lang if src_lang in MUSIC_LANGUAGES else "en"

    strength = str(p.get("strength") or "strong").strip().lower()
    if strength not in REPAINT_STRENGTHS:
        strength = "strong"
    repaint_mode, repaint_strength = REPAINT_STRENGTHS[strength]
    seed = int(p.get("seed") or random.randint(1, 2**31 - 1))

    job.params = {
        **p,
        "mode": mode,
        "text": text,
        "styles": styles,
        "arrangement": arrangement,
        "lyrics": lyrics,
        "language": lang,
        "strength": strength,
        "start": round(start, 3),
        "end": round(end, 3),
        "seed": seed,
    }
    job.save()

    src_wav = job.dir / "source.wav"
    spliced_wav = job.dir / "spliced.wav"
    wav = job.dir / "audio.wav"
    try:
        job.update(3, tr("正在读取音频"))
        try:
            await job.run([
                config.FFMPEG, "-y", "-v", "error", "-i", source, "-vn",
                "-ac", "2", "-ar", str(REPAINT_SAMPLE_RATE), "-c:a", "pcm_s16le", src_wav,
            ], log_name="ffmpeg.log")
        except RuntimeError:
            raise JobFailed(tr("没有检测到有效的音频"))
        if not src_wav.exists():
            raise JobFailed(tr("没有检测到有效的音频"))
        try:
            with wave.open(str(src_wav)) as w:
                duration = w.getnframes() / w.getframerate() if w.getframerate() else 0.0
        except (wave.Error, OSError):
            duration = 0.0
        if duration < 0.3:
            raise JobFailed(tr("没有检测到有效的音频"))
        if duration < REPAINT_MIN_SECONDS:
            raise JobFailed(tr("音频时长不足 3 秒，无法选段重做"))
        if end > duration + 1e-6:
            raise JobFailed(tr("结束时间不能超过歌曲总时长"))
        end = min(end, duration)

        cmd = [
            config.AUDIOCPP_CLI, "--task", "gen", *system.audio_backend_args(),
            "--family", "ace_step", "--model", model, "--task-route", "repaint",
            "--audio", src_wav,
            "--text", _caption(styles, description, instrumental, arrangement),
            "--lyrics", lyrics,
        ]
        if not instrumental:
            cmd += ["--language", lang]
        cmd += [
            "--repaint-start", _fmt_sec(start),
            "--repaint-end", _fmt_sec(end),
            "--repaint-mode", repaint_mode,
            "--repaint-strength", repaint_strength,
            "--seed", seed,
            "--out", wav,
        ]

        # Measured ~18 s for a 45 s song on ACE-Step repaint.
        expected = max(8.0, duration * (18.0 / 45.0))
        stop = asyncio.Event()
        ticker = asyncio.create_task(_tick(job, expected, time.time(), stop, 10, 86,
                                           ["正在分析原曲选段", "正在重做选段", "正在完成混音"]))
        try:
            await job.run(cmd, cwd=config.AUDIOCPP_ROOT, log_name="music.log")
        finally:
            stop.set()
            await ticker
        if not wav.exists():
            raise JobFailed(tr("生成完成，但没有找到音频文件"))

        job.update(90, tr("正在衔接原曲"))
        await splice_repaint(src_wav, wav, spliced_wav, start, end, fade=REPAINT_CROSSFADE, job=job)
        if not spliced_wav.exists():
            raise JobFailed(tr("生成完成，但没有找到音频文件"))
        spliced_wav.replace(wav)
    finally:
        src_wav.unlink(missing_ok=True)
        spliced_wav.unlink(missing_ok=True)

    job.update(95, tr("正在完成音频文件"))
    m4a = job.dir / "audio.m4a"
    await media.finish_audio(job, wav, m4a)
    return {
        "audio": "audio.m4a",
        "wav": "audio.wav",
        "duration": await media.probe_duration(m4a),
        "lyrics": lyrics,
        "engine": "standard",
        "language": lang,
        "parent": parent,
        "range": [round(start, 3), round(end, 3)],
    }


def _resolve_accompany_parts(raw_parts) -> tuple[list[str], str]:
    if raw_parts is None:
        selected = list(ACCOMPANY_ROLE_ORDER)
    else:
        if isinstance(raw_parts, str):
            raw_parts = [raw_parts]
        valid = {str(x).strip().lower() for x in raw_parts if str(x).strip().lower() in ACCOMPANY_VALID_PARTS}
        selected = [role for role in ACCOMPANY_ROLE_ORDER if role in valid]
    if not selected:
        raise JobFailed(tr("请至少选择一种伴奏乐器"))
    return selected, "+".join(selected)


def _accompany_prompt(styles: list[str], style_text: str) -> str:
    chosen = [s for s in styles if s not in VOCAL_STYLES]
    style_parts = [STYLE_CAPTIONS.get(s, s) for s in chosen]
    text = style_text.strip()[:ACCOMPANY_STYLE_MAX_CHARS]
    segments: list[str] = []
    if style_parts:
        segments.append(", ".join(style_parts))
    if text:
        segments.append(text)
    if not segments:
        return "warm acoustic accompaniment, clean rhythm section"
    return ". ".join(segments)


async def accompany(job: Job) -> dict:
    model = catalog.model_path("music.magenta")
    if model is None:
        raise JobFailed(tr("配伴奏模型未安装，请在设置里下载"))

    p = job.params
    selected_parts, target_role = _resolve_accompany_parts(p.get("parts"))
    style_text = str(p.get("style") or "").strip()[:ACCOMPANY_STYLE_MAX_CHARS]
    styles_raw = p.get("styles") or []
    styles = [str(s) for s in styles_raw if str(s).strip()][:6]

    raw_seed = p.get("seed")
    if raw_seed is None or raw_seed == "":
        seed = random.randint(0, 2**32 - 1)
    else:
        try:
            seed = int(raw_seed)
        except (TypeError, ValueError):
            seed = random.randint(0, 2**32 - 1)
        seed = max(0, min(2**32 - 1, seed))

    ref = p.get("source")
    source = uploads.resolve(ref)
    base_name = _source_title(ref, source, p.get("sourceName"))
    job.set_title("{name} · 配伴奏", name=base_name)
    job.params = {
        **p,
        "style": style_text,
        "styles": styles,
        "parts": selected_parts,
        "seed": seed,
    }
    job.save()

    in48 = job.dir / "in48.wav"
    raw_acc = job.dir / "acc.wav"
    acc_wav = job.dir / "accompaniment.wav"
    mix_wav = job.dir / "audio.wav"
    try:
        job.update(3, tr("正在读取音频"))
        try:
            # Magenta RealTime 3 requires 48 kHz input; other rates fail with a libsoxr error.
            await job.run([
                config.FFMPEG, "-y", "-v", "error", "-i", source, "-vn",
                "-ac", "2", "-ar", str(ACCOMPANY_SAMPLE_RATE), "-c:a", "pcm_s16le", in48,
            ], log_name="ffmpeg.log")
        except RuntimeError:
            raise JobFailed(tr("没有检测到有效的音频"))
        if not in48.exists():
            raise JobFailed(tr("没有检测到有效的音频"))
        try:
            with wave.open(str(in48)) as w:
                in_frames = w.getnframes()
                in_rate = w.getframerate()
                duration = in_frames / in_rate if in_rate else 0.0
        except (wave.Error, OSError):
            in_frames = 0
            duration = 0.0
        if duration <= 0.0 or in_frames <= 0:
            raise JobFailed(tr("没有检测到有效的音频"))
        if duration < ACCOMPANY_MIN_SECONDS - 1e-6:
            raise JobFailed(tr("录音时长不足 3 秒，无法配伴奏"))
        if duration > ACCOMPANY_MAX_SECONDS + 1e-6:
            raise JobFailed(tr("录音时长超过 5 分钟，请截取后再试"))

        prompt_text = _accompany_prompt(styles, style_text)
        cmd = [
            config.AUDIOCPP_CLI,
            "--family", "magenta_realtime_3",
            "--task", "gen",
            "--model", model,
            "--audio", in48,
            "--text", prompt_text,
            "--request-option", f"target_role={target_role}",
            "--request-option", f"seed={seed}",
            "--out", raw_acc,
            *system.audio_backend_args(),
        ]
        # Measured for a 45 s recording: 20 s on an RTX 5090 D, 122 s on an M2.
        expected = max(8.0, duration * ((122.0 if config.IS_MAC else 20.0) / 45.0))
        stop = asyncio.Event()
        ticker = asyncio.create_task(_tick(job, expected, time.time(), stop, 10, 86,
                                           ["正在加载配伴奏模型", "正在生成伴奏", "正在完成混音"]))
        try:
            await job.run(cmd, cwd=config.AUDIOCPP_ROOT, log_name="accompany.log")
        finally:
            stop.set()
            await ticker
        if not raw_acc.exists():
            raise JobFailed(tr("生成完成，但没有找到音频文件"))

        job.update(90, tr("正在混合原声与伴奏"))
        norm = (
            f"aresample={ACCOMPANY_SAMPLE_RATE},"
            f"aformat=sample_rates={ACCOMPANY_SAMPLE_RATE}:channel_layouts=stereo,"
            f"apad=whole_len={in_frames},atrim=start_sample=0:end_sample={in_frames}"
        )
        await job.run([
            config.FFMPEG, "-y", "-v", "error", "-i", raw_acc,
            "-af", f"{norm},alimiter=limit=0.891:level=false",
            "-ac", "2", "-ar", str(ACCOMPANY_SAMPLE_RATE), "-c:a", "pcm_s16le", acc_wav,
        ], log_name="ffmpeg.log")
        if not acc_wav.exists():
            raise JobFailed(tr("生成完成，但没有找到音频文件"))

        mix_filter = (
            f"[0:a][1:a]amix=inputs=2:duration=first:normalize=0,"
            f"alimiter=limit=0.891:level=false,"
            f"apad=whole_len={in_frames},atrim=start_sample=0:end_sample={in_frames}[out]"
        )
        await job.run([
            config.FFMPEG, "-y", "-v", "error",
            "-i", in48, "-i", acc_wav,
            "-filter_complex", mix_filter,
            "-map", "[out]",
            "-ac", "2", "-ar", str(ACCOMPANY_SAMPLE_RATE), "-c:a", "pcm_s16le", mix_wav,
        ], log_name="ffmpeg.log")
        if not mix_wav.exists():
            raise JobFailed(tr("生成完成，但没有找到音频文件"))
    finally:
        in48.unlink(missing_ok=True)
        raw_acc.unlink(missing_ok=True)

    job.update(95, tr("正在完成音频文件"))
    m4a = job.dir / "audio.m4a"
    await media.finish_audio(job, mix_wav, m4a)
    return {
        "audio": "audio.m4a",
        "wav": "audio.wav",
        "accompaniment": "accompaniment.wav",
        "duration": await media.probe_duration(m4a),
        "engine": "magenta",
        "parts": selected_parts,
    }


async def export_video(job: Job) -> dict:
    source_id = re.sub(r"[^0-9a-f]", "", str(job.params.get("source", "")))
    source_dir = config.LIBRARY_DIR / source_id
    audio = source_dir / "audio.m4a"
    if not source_id or not audio.exists():
        raise JobFailed(tr("请先生成一首可用的歌曲"))
    try:
        title = json.loads((source_dir / "job.json").read_text(encoding="utf-8")).get("title") or tr("歌曲")
    except (OSError, ValueError):
        title = tr("歌曲")
    job.set_title("{title} · 动效视频", title=title)
    out = job.dir / "video.mp4"
    await media.export_visual_video(job, audio, str(job.params.get("visual", "flow")), out)
    return {"video": "video.mp4", "duration": await media.probe_duration(out)}
