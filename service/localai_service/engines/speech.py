"""Speech module through audio.cpp.

Transcribe: ffmpeg → 16 kHz mono → Silero VAD chunks → ASR per chunk → TXT + SRT + words.json.
The VAD chunk boundaries give real subtitle timings with every ASR model; enabling `precise`
runs Qwen3-ForcedAligner over the chunks in batch mode for word-level timestamps.

Retime: aligns edited transcript text back onto existing word timestamps without running an engine.

Clean: separates voice from background music/noise with HTDemucs and remuxes video when present.

Synthesize: Chinese preset voices use Kokoro (fast). Mixed Latin text, cloned voices,
explicit non-Chinese languages, and bundled French preset voices go through Qwen3-TTS;
Ming 3.0 handles cross-lingual synthesis, voice design, and explicit `speech.ming` requests.
"""
import asyncio
import difflib
import functools
import json
import re
import shutil
import time
import wave
from pathlib import Path

import cn2an

from .. import catalog, config, procs, system, uploads
from ..i18n import tr
from ..jobs import Job, JobCancelled, JobFailed
from . import llm, media

VAD_MODEL = "assets/framework/models/silero_vad"  # relative to AUDIOCPP_ROOT
SR = 16000
ALIGN_BATCH_SIZE = 120  # caps per-process WAV PCM memory while keeping launches tiny on 1 h audio
PAUSE_BREAK_SECONDS = 0.6
MIN_CUE_SECONDS = 1.0
MAX_CUE_SECONDS = 7.0

ASR_MODELS = {
    "standard": ("speech.asr", "qwen3_asr"),
    "accurate": ("speech.asr-hq", "qwen3_asr"),
    "fast": ("speech.asr-fast", "sense_asr"),
}

# Full English names expected by Qwen3-ASR (--language) and Qwen3-TTS (--language).
QWEN_LANGUAGES = {
    "zh": "Chinese",
    "en": "English",
    "yue": "Cantonese",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "pt": "Portuguese",
    "it": "Italian",
    "ru": "Russian",
    "ja": "Japanese",
    "ko": "Korean",
}
TTS_LANGUAGES = {k: v for k, v in QWEN_LANGUAGES.items() if k != "yue"}
MING_LANGUAGES = {"zh", "en", "ja", "ko", "de", "fr", "es"}
# Reference audio, its transcript, the text and the generated speech share 512 positions. Measured: a 10 s
# reference reads 600 characters in full, an 18 s one silently drops most of 300, a 28 s one fails.
MING_CHUNK_LIMIT_CJK = 150
MING_CHUNK_LIMIT_LATIN = 300
MING_FIRST_CHUNK_CJK = 40  # a designed voice's first chunk becomes the reference for the rest
MING_FIRST_CHUNK_LATIN = 130
MING_REF_MAX_SECONDS = 12
MING_REF_CUT_SECONDS = 10
MING_CHUNK_GAP_SECONDS = 0.2
SENSE_LANGUAGES = {"", "zh", "en", "yue", "ja", "ko"}

KOKORO_VOICES = {
    "zf_xiaoxiao": "晓晓 · 女声", "zf_xiaoyi": "晓伊 · 女声", "zf_xiaobei": "晓北 · 女声", "zf_xiaoni": "晓妮 · 女声",
    "zm_yunxi": "云希 · 男声", "zm_yunjian": "云健 · 男声", "zm_yunyang": "云扬 · 男声", "zm_yunxia": "云夏 · 男声",
}
PRESET_REF_TEXT = "你好，很高兴认识你。今天天气不错，我们一起出去走走吧。"

FRENCH_REF_TEXT = (
    "À dix-sept heures, la réalisatrice retrouve son équipe devant le cinéma. "
    "Le tournage n'est pas terminé : il reste vingt-trois scènes et un budget de 4 500 euros."
)
FRENCH_VOICES = {
    "fr_homme_grave": ("低沉男声 · 法语", FRENCH_REF_TEXT),
    "fr_homme_jeune": ("年轻男声 · 法语", FRENCH_REF_TEXT),
    "fr_femme_douce": ("柔和女声 · 法语", FRENCH_REF_TEXT),
    "fr_femme_pro": ("专业女声 · 法语", FRENCH_REF_TEXT),
    "fr_documentaire": ("纪录片旁白 · 法语", FRENCH_REF_TEXT),
    "fr_presentatrice": ("电视主持 · 法语", FRENCH_REF_TEXT),
}

_HANZI = re.compile(r"[\u4e00-\u9fff]")
_KANA = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\uff66-\uff9f]")
_HANGUL = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")
_MING_SENTENCE_SPLIT = re.compile(r"([。！？][”’\"'»）)\]]*|[.!?][\"'”’»）)\]]*(?=\s+|$))")
_MING_CLAUSE_SPLIT = re.compile(r"([，；：、]|[,;:](?=\s+|$))")


_FR_UNITS = ("zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize "
             "dix-sept dix-huit dix-neuf").split()
_FR_TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _french_number(n: int) -> str:
    """0 to 999 999 999 999 in words (1750 → mille sept cent cinquante)."""
    if n < 20:
        return _FR_UNITS[n]
    if n < 70:
        tens, unit = divmod(n, 10)
        return _FR_TENS[tens] + ("" if not unit else " et un" if unit == 1 else f"-{_FR_UNITS[unit]}")
    if n < 80:
        return "soixante et onze" if n == 71 else f"soixante-{_FR_UNITS[n - 60]}"
    if n < 100:
        return "quatre-vingts" if n == 80 else f"quatre-vingt-{_FR_UNITS[n - 80]}"
    if n < 1000:
        head, rest = divmod(n, 100)
        hundreds = "cent" if head == 1 else f"{_FR_UNITS[head]} cent"
        return f"{hundreds} {_french_number(rest)}" if rest else hundreds + ("s" if head > 1 else "")
    if n < 10**6:
        head, rest = divmod(n, 1000)
        # "cent" and "vingt" lose their plural s before "mille".
        words = "mille" if head == 1 else re.sub(r"(cent|vingt)s$", r"\1", _french_number(head)) + " mille"
    else:
        size, name = (10**9, "milliard") if n >= 10**9 else (10**6, "million")
        head, rest = divmod(n, size)
        words = f"{_french_number(head)} {name}" + ("s" if head > 1 else "")
    return f"{words} {_french_number(rest)}" if rest else words


# 1 000 and up, with or without thousands spaces, and an optional decimal part. Not phone numbers,
# codes (A3200) or dotted numbers.
_FR_BIG_NUMBER = re.compile(r"(?<![\w.,])(?<!\d[ \u00a0\u202f])(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d{4,12})(?:,(\d{1,2}))?(?![\w]|[.,]\d|[ \u00a0\u202f]\d)")


_ZH_DIGITS = "零一二三四五六七八九"


def _chinese_number(n: int) -> str:
    """0 to 999 999 999 999 in words (2500 → 两千五百, 100200 → 十万零二百)."""
    def group(g: int) -> str:
        out, gap = "", False
        for size, unit in ((1000, "千"), (100, "百"), (10, "十"), (1, "")):
            digit = g // size % 10
            if digit:
                out += ("零" if gap and out else "") + _ZH_DIGITS[digit] + unit
            gap = not digit
        return out

    if n == 0:
        return "零"
    words, rest, skipped = "", n, False
    for size, unit in ((10**8, "亿"), (10**4, "万"), (1, "")):
        head, rest = divmod(rest, size)
        if head:
            words += ("零" if words and (skipped or head < 1000) else "") + group(head) + unit
        skipped = not head
    words = re.sub(r"^一十", "十", words)
    return re.sub(r"^二(?=[千万亿])", "两", words)


# A four-digit year, or 1 000 and up with or without thousands commas and decimals. Not phone numbers or codes.
_ZH_YEAR = re.compile(r"(?<![\w.,-])([12]\d{3})(?=\s*年)", re.ASCII)
_ZH_BIG_NUMBER = re.compile(r"(?<![\w.,-])(\d{1,3}(?:,\d{3})+|\d{4,9})(?:\.(\d{1,4}))?(?![\w-]|[.,]\d)", re.ASCII)


def _speakable_zh(text: str) -> str:
    def words(m: re.Match) -> str:
        digits = m.group(1).replace(",", "")
        if digits.startswith("0") or len(digits) > 12:
            return m.group(0)
        tail = "点" + "".join(_ZH_DIGITS[int(d)] for d in m.group(2)) if m.group(2) else ""
        return _chinese_number(int(digits)) + tail

    text = _ZH_YEAR.sub(lambda m: "".join(_ZH_DIGITS[int(d)] for d in m.group(1)), text)
    return _ZH_BIG_NUMBER.sub(words, text)


def _speakable(text: str, lang: str) -> str:
    """Spell out large numbers in French and Chinese: the models garble them as digits (12 500, 2500)."""
    if lang == "zh":
        return _speakable_zh(text)
    if lang != "fr":
        return text

    def words(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(1))
        if digits.startswith("0") or len(digits) > 12:
            return m.group(0)
        decimals = m.group(2)
        tail = ""
        if decimals:
            tail = " virgule " + ("zéro " if decimals[0] == "0" and len(decimals) > 1 else "") + _french_number(int(decimals))
        return _french_number(int(digits)) + tail

    return _FR_BIG_NUMBER.sub(words, text)


def voices() -> list[dict]:
    return [
        *({"id": vid, "name": tr(name), "language": "zh"} for vid, name in KOKORO_VOICES.items()),
        *({"id": vid, "name": tr(name), "language": "fr"} for vid, (name, _) in FRENCH_VOICES.items()),
    ]


def _cli(*args) -> list:
    return [config.AUDIOCPP_CLI, *args, *system.audio_backend_args()]


async def to_wav16k(job: Job, src: Path, dest: Path) -> float:
    await job.run([config.FFMPEG, "-y", "-v", "error", "-i", src, "-vn", "-ac", "1", "-ar", str(SR),
                   "-c:a", "pcm_s16le", dest], log_name="ffmpeg.log")
    with wave.open(str(dest)) as w:
        return w.getnframes() / SR


@functools.cache
def _t2s():
    import opencc

    return opencc.OpenCC("t2s")


def _should_simplify(lang: str, text: str) -> bool:
    """Convert Traditional→Simplified only for Chinese, never corrupting Japanese kanji."""
    if lang == "zh":
        return True
    if lang:
        return False
    return bool(_HANZI.search(text)) and not bool(_KANA.search(text))


def _fmt_srt(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _wrap_words(text: str, limit: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    # Keep French spaced punctuation attached to the preceding word so lines never start with ":" or "?".
    tokens: list[str] = []
    for word in words:
        if tokens and word in (":", ";", "!", "?", "»"):
            tokens[-1] = f"{tokens[-1]} {word}"
        else:
            tokens.append(word)
    lines, buf = [], ""
    for tok in tokens:
        if not buf:
            buf = tok
        elif len(buf) + 1 + len(tok) <= limit:
            buf = f"{buf} {tok}"
        else:
            lines.append(buf)
            buf = tok
    if buf:
        lines.append(buf)
    return lines


def _split_line(text: str, start: float, end: float, limit: int) -> list[tuple[float, float, str]]:
    """Split a long chunk transcript into subtitle lines, timing them by character share."""
    text = re.sub(r"<\|[^|]*\|>", "", text).strip()
    if not text:
        return []
    if _HANZI.search(text) or _KANA.search(text):
        parts = [p for p in re.split(r"(?<=[，。！？；,.!?;])\s*", text) if p]
        lines, buf = [], ""
        for part in parts:
            if buf and len(buf) + len(part) > limit:
                lines.append(buf)
                buf = part
            else:
                buf += part
        if buf:
            lines.append(buf)
    else:
        normalized = re.sub(r"\s+", " ", text).strip()
        parts = [p.strip() for p in re.split(r"(?<=[,.!?;:])\s+", normalized) if p.strip()]
        lines, buf = [], ""
        for part in parts:
            if len(part) > limit:
                if buf and buf[-1] in ".!?":
                    lines.append(buf)
                    buf = ""
                wrapped = _wrap_words(f"{buf} {part}" if buf else part, limit)
                lines.extend(wrapped[:-1])
                buf = wrapped[-1] if wrapped else ""
            elif buf and len(buf) + 1 + len(part) > limit:
                lines.append(buf)
                buf = part
            else:
                buf = f"{buf} {part}" if buf else part
        if buf:
            lines.append(buf)
    total = sum(len(l) for l in lines)
    out, t = [], start
    for line in lines:
        dur = (end - start) * len(line) / total
        out.append((t, t + dur, line.strip()))
        t += dur
    return out


_CJK_CHAR = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\u31f0-\u31ff\uff66-\uff9f]")
_CJK_PUNCT = set("，。！？；：、（）《》【】「」『』")
_OPEN_PUNCT = set("“‘（《【「『([«")
_CLOSE_PUNCT = set("，。！？；：、”’）》】」』.,!?;:)]»…—")
_FR_SPACED_CLOSE = {":", ";", "!", "?", "»"}
_SENTENCE_END = re.compile(r"[。！？.!?][\"'”’»）)\]]*$")
_CLAUSE_END = re.compile(r"[，、；：,;:\-—][\"'”’»）)\]]*$")
_SRT_TIME = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")
_VIDEO_STREAM = re.compile(r"^\s*Stream #\d+:\d+[^:]*:\s*Video:", re.I)


def _norm_word(token: str) -> str:
    """Normalize a display or aligner token to compare letters/digits/CJK without punctuation."""
    return re.sub(r"[\W_]+", "", token.lower())


def _tokenize_display(text: str) -> list[str]:
    """Split text into display tokens: per-character for CJK, per-word for space languages,
    keeping punctuation and French spaced punctuation attached to neighboring tokens."""
    cleaned = re.sub(r"<\|[^|]*\|>", "", text).strip()
    if not cleaned:
        return []
    raw_parts = cleaned.split()
    # Reattach French spaced punctuation before tokenizing CJK runs.
    segments: list[str] = []
    pending_open = ""
    for part in raw_parts:
        if part == "«":
            pending_open = f"{pending_open}{part} " if pending_open else "« "
        elif segments and part in _FR_SPACED_CLOSE:
            segments[-1] = f"{segments[-1]} {part}"
        else:
            if pending_open:
                part = f"{pending_open}{part}"
                pending_open = ""
            segments.append(part)
    if pending_open:
        if segments:
            segments[-1] = f"{segments[-1]} {pending_open.strip()}"
        else:
            segments.append(pending_open.strip())

    tokens: list[str] = []
    for seg in segments:
        if not _CJK_CHAR.search(seg):
            tokens.append(seg)
            continue
        buf = ""
        lead = ""
        n = len(seg)
        for idx, ch in enumerate(seg):
            if _CJK_CHAR.match(ch):
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(f"{lead}{ch}")
                lead = ""
            elif ch in _OPEN_PUNCT:
                if buf:
                    tokens.append(buf)
                    buf = ""
                lead += ch
            elif ch in _CLOSE_PUNCT:
                if buf:
                    tokens.append(buf)
                    buf = ""
                if tokens:
                    tokens[-1] += ch
                else:
                    lead += ch
            elif ch == "-" and buf and idx + 1 < n and not _CJK_CHAR.match(seg[idx + 1]) and seg[idx + 1] not in _CLOSE_PUNCT:
                buf += ch
            else:
                if lead:
                    buf += lead
                    lead = ""
                buf += ch
        if buf:
            tokens.append(buf)
        if lead:
            if tokens:
                tokens[-1] += lead
            else:
                tokens.append(lead)
    return tokens


def _join_tokens(tokens: list[str]) -> str:
    """Reassemble display tokens with natural spacing for CJK, Latin, and mixed text."""
    if not tokens:
        return ""
    out = [tokens[0]]
    for tok in tokens[1:]:
        prev = out[-1]
        if not prev or not tok:
            out.append(tok)
        elif (_CJK_CHAR.search(prev) and _CJK_CHAR.search(tok)) or prev[-1] in _CJK_PUNCT:
            out.append(tok)
        else:
            out.append(" " + tok)
    return "".join(out)


def _enforce_monotonic(words: list[dict]) -> list[dict]:
    """Ensure every word has 0 <= s <= e and non-decreasing boundaries across the list."""
    prev = 0.0
    out: list[dict] = []
    for item in words:
        s = max(prev, round(float(item["s"]), 3))
        e = max(s, round(float(item["e"]), 3))
        out.append({"w": str(item["w"]), "s": s, "e": e})
        prev = e
    return out


def _estimate_word_timings(tokens: list[str], start: float, end: float) -> list[dict]:
    """Distribute [start, end] across display tokens proportionally to character length."""
    if not tokens:
        return []
    span = max(0.0, end - start)
    weights = [max(1, len(_norm_word(tok)) or len(tok)) for tok in tokens]
    total = sum(weights)
    t = max(0.0, start)
    words: list[dict] = []
    for tok, weight in zip(tokens, weights):
        dur = span * weight / total
        words.append({"w": tok, "s": t, "e": t + dur})
        t += dur
    return _enforce_monotonic(words)


def _align_tokens_to_timed_words(
    display_tokens: list[str],
    timed_words: list[tuple[str, float, float]],
    fallback_start: float,
    fallback_end: float,
) -> list[dict]:
    """Map display tokens onto timed reference words via difflib, interpolating gaps monotonically."""
    if not display_tokens:
        return []
    if not timed_words:
        return _estimate_word_timings(display_tokens, fallback_start, fallback_end)

    ref_norms = [_norm_word(w) for w, _, _ in timed_words]
    tgt_norms = [_norm_word(t) for t in display_tokens]
    matcher = difflib.SequenceMatcher(None, ref_norms, tgt_norms, autojunk=False)
    out: list[dict] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(j2 - j1):
                _, s, e = timed_words[i1 + k]
                out.append({"w": display_tokens[j1 + k], "s": s, "e": e})
        elif tag == "replace":
            span_s = timed_words[i1][1]
            span_e = timed_words[i2 - 1][2]
            out.extend(_estimate_word_timings(display_tokens[j1:j2], span_s, max(span_s, span_e)))
        elif tag == "insert":
            prev_e = timed_words[i1 - 1][2] if i1 > 0 else fallback_start
            next_s = timed_words[i2][1] if i2 < len(timed_words) else max(fallback_end, prev_e)
            if next_s > prev_e:
                out.extend(_estimate_word_timings(display_tokens[j1:j2], prev_e, next_s))
            else:
                for tok in display_tokens[j1:j2]:
                    out.append({"w": tok, "s": prev_e, "e": prev_e})
    return _enforce_monotonic(out)


def _best_split_index(buf: list[dict]) -> int | None:
    """Pick the cleanest split index inside buf: sentence end > clause end > pause > 0.25 s."""
    n = len(buf)
    if n < 2:
        return None
    min_k = max(1, n // 3)
    for k in range(n - 1, 0, -1):
        if _SENTENCE_END.search(buf[k - 1]["w"]):
            return k
    for k in range(n - 1, min_k - 1, -1):
        if _CLAUSE_END.search(buf[k - 1]["w"]):
            return k
    best_k, best_gap = None, 0.25
    for k in range(min_k, n):
        gap = buf[k]["s"] - buf[k - 1]["e"]
        if gap > best_gap:
            best_gap = gap
            best_k = k
    return best_k


def _rebalance_groups(groups: list[list[dict]], limit: int, forced: set[int], words: list[dict]) -> list[list[dict]]:
    """Avoid a lone last word on its own line: share the sentence out over both lines instead."""
    text = lambda g: _join_tokens([x["w"] for x in g]).strip()
    starts_forced = {id(words[i]) for i in forced if i < len(words)}
    out: list[list[dict]] = []
    for g in groups:
        prev = out[-1] if out else None
        if (prev and len(text(g)) < limit * 0.3 and len(prev) > 2 and id(g[0]) not in starts_forced
                and not _SENTENCE_END.search(prev[-1]["w"]) and g[0]["s"] - prev[-1]["e"] <= PAUSE_BREAK_SECONDS):
            both = prev + g
            total = len(text(both))

            def cost(k: int) -> float:
                left, right = len(text(both[:k])), len(text(both[k:]))
                over = max(0, left - limit) + max(0, right - limit)
                clause = 0 if _CLAUSE_END.search(both[k - 1]["w"]) else total * 0.15
                return over * 100 + abs(left - right) + clause

            k = min(range(1, len(both)), key=cost)
            out[-1:] = [both[:k], both[k:]]
        else:
            out.append(g)
    return out


def _build_srt_from_words(
    words: list[dict],
    limit: int,
    forced_breaks: set[int] | None = None,
    total_duration: float = 0.0,
) -> list[tuple[float, float, str]]:
    """Break timed words into non-overlapping 1–7 s SRT cues respecting length, punctuation, pauses, and newlines."""
    if not words:
        return []
    forced = forced_breaks or set()
    groups: list[list[dict]] = []
    buf: list[dict] = []

    for i, w in enumerate(words):
        if buf:
            if i in forced:
                groups.append(buf)
                buf = []
            elif w["s"] - buf[-1]["e"] > PAUSE_BREAK_SECONDS:
                groups.append(buf)
                buf = []
            elif _SENTENCE_END.search(buf[-1]["w"]):
                cur_dur = buf[-1]["e"] - buf[0]["s"]
                if cur_dur >= MIN_CUE_SECONDS or (w["s"] - buf[-1]["e"]) > 0.3:
                    groups.append(buf)
                    buf = []

        if buf:
            cand_text = _join_tokens([x["w"] for x in buf] + [w["w"]])
            cand_dur = w["e"] - buf[0]["s"]
            if len(cand_text) > limit or cand_dur > MAX_CUE_SECONDS:
                split_k = _best_split_index(buf)
                if split_k is not None:
                    groups.append(buf[:split_k])
                    buf = buf[split_k:]
                    # Still too long even after splitting inside buf: flush remainder before adding w.
                    if buf:
                        rem_text = _join_tokens([x["w"] for x in buf] + [w["w"]])
                        rem_dur = w["e"] - buf[0]["s"]
                        if len(rem_text) > limit or rem_dur > MAX_CUE_SECONDS:
                            groups.append(buf)
                            buf = []
                else:
                    groups.append(buf)
                    buf = []
        buf.append(w)

    if buf:
        groups.append(buf)

    groups = _rebalance_groups(groups, limit, forced, words)
    raw_cues: list[list] = []
    for g in groups:
        line = _join_tokens([x["w"] for x in g]).strip()
        if not line:
            continue
        raw_cues.append([round(float(g[0]["s"]), 3), round(float(g[-1]["e"]), 3), line])

    if not raw_cues:
        return []

    # Normalize cue intervals: extend short cues into following silence up to 1 s, repair zero-length
    # cues (from edits inserted at zero-gap boundaries), and enforce non-overlapping monotonicity.
    for k, cue in enumerate(raw_cues):
        if k > 0 and cue[0] < raw_cues[k - 1][1]:
            cue[0] = raw_cues[k - 1][1]
        if cue[1] < cue[0]:
            cue[1] = cue[0]
        next_s = raw_cues[k + 1][0] if k + 1 < len(raw_cues) else None
        if cue[1] - cue[0] < MIN_CUE_SECONDS:
            if next_s is not None:
                ceiling = next_s
            else:
                ceiling = max(total_duration, cue[1]) if total_duration > 0 else cue[0] + MIN_CUE_SECONDS
            if ceiling > cue[1]:
                cue[1] = round(min(cue[0] + MIN_CUE_SECONDS, ceiling), 3)

    for k, cue in enumerate(raw_cues):
        if cue[1] > cue[0]:
            continue
        # Borrow a small slice from adjacent cues if available so zero-length inserted lines stay visible.
        if k > 0:
            prev = raw_cues[k - 1]
            prev_dur = prev[1] - prev[0]
            if prev_dur > 0.12:
                take = round(min(0.25, prev_dur / 3.0), 3)
                prev[1] = round(prev[1] - take, 3)
                cue[0] = prev[1]
        if k + 1 < len(raw_cues):
            nxt = raw_cues[k + 1]
            nxt_dur = nxt[1] - nxt[0]
            if nxt_dur > 0.12:
                take = round(min(0.25, nxt_dur / 3.0), 3)
                nxt[0] = round(nxt[0] + take, 3)
                cue[1] = nxt[0]
        if cue[1] <= cue[0]:
            cue[1] = round(cue[0] + 0.1, 3)
            if k + 1 < len(raw_cues) and raw_cues[k + 1][0] < cue[1]:
                raw_cues[k + 1][0] = cue[1]
                if raw_cues[k + 1][1] < raw_cues[k + 1][0]:
                    raw_cues[k + 1][1] = raw_cues[k + 1][0]

    # Final pass: guarantee strict s < e and e_k <= s_{k+1}.
    prev_end = 0.0
    final_cues: list[tuple[float, float, str]] = []
    for s, e, line in raw_cues:
        s = max(prev_end, round(s, 3))
        e = max(round(s + 0.05, 3), round(e, 3))
        final_cues.append((s, e, line))
        prev_end = e
    return final_cues


def _format_srt(cues: list[tuple[float, float, str]]) -> str:
    return "\n".join(f"{idx}\n{_fmt_srt(s)} --> {_fmt_srt(e)}\n{line}\n" for idx, (s, e, line) in enumerate(cues, 1))


def _parse_srt(srt_text: str) -> list[tuple[float, float, str]]:
    """Parse SRT cue blocks into (start_sec, end_sec, text) tuples."""
    cues: list[tuple[float, float, str]] = []
    blocks = re.split(r"\r?\n\s*\r?\n", srt_text.strip())
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        time_idx = next((i for i, ln in enumerate(lines) if _SRT_TIME.search(ln)), None)
        if time_idx is None:
            continue
        m = _SRT_TIME.search(lines[time_idx])
        if not m:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, m.groups())
        start = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        end = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        body = " ".join(lines[time_idx + 1:]).strip()
        if body:
            cues.append((start, max(start, end), body))
    return cues


def _words_from_srt(srt_text: str) -> list[dict]:
    """Reconstruct approximate word timings from an older transcription that has no words.json."""
    words: list[dict] = []
    for start, end, body in _parse_srt(srt_text):
        words.extend(_estimate_word_timings(_tokenize_display(body), start, end))
    return _enforce_monotonic(words)


def _align_language_for(lang: str, text: str) -> str:
    """Qwen3-ForcedAligner requires a non-empty language; it only branches on Chinese/Cantonese vs space-delimited."""
    if lang and lang in QWEN_LANGUAGES:
        return QWEN_LANGUAGES[lang]
    return "Chinese" if (_HANZI.search(text) and not _KANA.search(text)) else "English"


async def _align_chunks_precise(
    job: Job,
    aligner_model: Path,
    chunk_dir: Path,
    chunk_items: list[tuple[dict, str, str]],
    lang: str,
) -> list[dict] | None:
    """Run Qwen3-ForcedAligner in batched --request-sequence sessions over the VAD chunks.

    Returns word timings aligned to each chunk's display tokens, or None if alignment fails.
    """
    alignable: list[tuple[dict, str, str, list[str]]] = []
    for c, cid, cleaned in chunk_items:
        tokens = _tokenize_display(cleaned)
        if not tokens:
            continue
        alignable.append((c, cid, cleaned, tokens))
    if not alignable:
        return None

    requests_to_run = [
        {
            "id": cid,
            "audio": str(chunk_dir / f"{cid}.wav"),
            "text": cleaned,
            "language": _align_language_for(lang, cleaned),
            "options": {"clamp_timestamps_to_audio": "true"},
        }
        for c, cid, cleaned, tokens in alignable
        if any(_norm_word(t) for t in tokens) and (c["end_sample"] > c["start_sample"])
    ]
    if not requests_to_run:
        return None

    align_dir = job.dir / "align"
    align_dir.mkdir(exist_ok=True)
    aligned_by_id: dict[str, list[dict]] = {}
    done_count = 0
    total_reqs = len(requests_to_run)

    def on_align_line(line: str) -> None:
        nonlocal done_count
        if line.startswith("request_id="):
            done_count += 1
            job.update(80 + 17 * min(1.0, done_count / total_reqs), tr("正在精确对齐字幕"))

    try:
        job.update(80, tr("正在精确对齐字幕"))
        for b_idx in range(0, total_reqs, ALIGN_BATCH_SIZE):
            batch = requests_to_run[b_idx:b_idx + ALIGN_BATCH_SIZE]
            seq_path = align_dir / f"seq_{b_idx // ALIGN_BATCH_SIZE:03d}.json"
            words_base = align_dir / f"w_{b_idx // ALIGN_BATCH_SIZE:03d}.json"
            seq_path.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
            await job.run(
                _cli(
                    "--task", "align",
                    "--family", "qwen3_forced_aligner",
                    "--model", aligner_model,
                    "--request-sequence", seq_path,
                    "--words-out", words_base,
                ),
                cwd=config.AUDIOCPP_ROOT,
                log_name="align.log",
                on_line=on_align_line,
            )
            for req in batch:
                cid = req["id"]
                out_file = align_dir / f"{words_base.stem}_{cid}{words_base.suffix}"
                if out_file.is_file():
                    raw = json.loads(out_file.read_text(encoding="utf-8"))
                    if isinstance(raw, list) and raw:
                        aligned_by_id[cid] = raw
    except JobCancelled:
        raise
    except Exception:
        return None
    finally:
        shutil.rmtree(align_dir, ignore_errors=True)

    if not aligned_by_id:
        return None

    all_words: list[dict] = []
    for c, cid, _, tokens in alignable:
        c_start = c["start_sample"] / SR
        c_end = c["end_sample"] / SR
        raw = aligned_by_id.get(cid)
        if raw:
            timed = []
            for item in raw:
                w_text = str(item.get("word", ""))
                s = min(c_end, max(c_start, c_start + float(item.get("start_sample", 0)) / SR))
                e = min(c_end, max(s, c_start + float(item.get("end_sample", 0)) / SR))
                timed.append((w_text, s, e))
            all_words.extend(_align_tokens_to_timed_words(tokens, timed, c_start, c_end))
        else:
            all_words.extend(_estimate_word_timings(tokens, c_start, c_end))
    return _enforce_monotonic(all_words)


async def transcribe(job: Job) -> dict:
    p = job.params
    source = uploads.resolve(p.get("source"))
    req_lang = str(p.get("language") or "").strip().lower()
    lang = req_lang if req_lang in QWEN_LANGUAGES else ""
    precise_req = bool(p.get("precise", False))
    by_model = {m: q for q, (m, _) in ASR_MODELS.items()}
    tier = by_model.get(p.get("model")) or (p.get("quality") if p.get("quality") in ASR_MODELS else "standard")
    model_id, family = ASR_MODELS[tier]
    # SenseVoice only supports auto/zh/en/yue/ja/ko; fall back to an installed Qwen3-ASR model.
    if family == "sense_asr" and lang not in SENSE_LANGUAGES:
        if catalog.model_path("speech.asr") is not None:
            model_id, family = "speech.asr", "qwen3_asr"
        elif catalog.model_path("speech.asr-hq") is not None:
            model_id, family = "speech.asr-hq", "qwen3_asr"
        else:
            raise JobFailed(tr("极速模型暂不支持该语言，请在设置里下载标准或高精度语音识别模型"))
    model = catalog.model_path(model_id)
    if model is None:
        raise JobFailed(tr("语音识别模型未安装，请在设置里下载"))
    aligner_model = catalog.model_path("speech.aligner") if (precise_req and family == "qwen3_asr") else None
    job.set_title("{name} · 文字稿", name=Path(p.get("sourceName") or source.name).stem[:20])
    job.save()

    job.update(3, tr("正在读取音频"))
    wav = job.dir / "input.wav"
    duration = await to_wav16k(job, source, wav)
    if duration < 0.3:
        raise JobFailed(tr("没有检测到有效的音频"))

    job.update(10, tr("正在切分语句"))
    vad_json = job.dir / "vad.json"
    await job.run(_cli("--task", "vad", "--family", "silero_vad", "--model", VAD_MODEL, "--audio", wav,
                       "--vad-chunks-out", vad_json, "--vad-chunk-max-seconds", "12"),
                  cwd=config.AUDIOCPP_ROOT, log_name="vad.log")
    chunks = json.loads(vad_json.read_text(encoding="utf-8")) if vad_json.exists() else []
    if not chunks:
        raise JobFailed(tr("没有检测到说话的声音。如果是歌曲，或背景音乐很大，请先用“去配乐”提取人声，再转写"))

    chunk_dir = job.dir / "chunks"
    chunk_dir.mkdir(exist_ok=True)
    try:
        with wave.open(str(wav)) as w:
            frames = w.readframes(w.getnframes())
        for c in chunks:
            with wave.open(str(chunk_dir / f"{c['index']:05d}.wav"), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(SR)
                out.writeframes(frames[c["start_sample"] * 2:c["end_sample"] * 2])

        texts: dict[str, str] = {}
        current = {"id": None}
        asr_span = 65.0 if aligner_model is not None else 80.0

        def on_line(line: str) -> None:
            if line.startswith("request_id="):
                current["id"] = line.split("=", 1)[1]
            elif line.startswith("text_output=") and current["id"]:
                texts[current["id"]] = texts.get(current["id"], "") + line.split("=", 1)[1]
                job.update(15 + asr_span * len(texts) / len(chunks), tr("正在识别文字"))

        job.update(15, tr("正在识别文字"))
        args = ["--task", "asr", "--family", family, "--model", model, "--batch-audio-dir", chunk_dir]
        if family == "qwen3_asr":
            args += ["--text", ""]
            if lang:
                # Qwen3-ASR prompts expect full English language names (e.g. "French", "Chinese").
                args += ["--language", QWEN_LANGUAGES[lang]]
        elif lang in ("zh", "en", "yue", "ja", "ko"):
            # SenseVoice reads options["language"] as short codes (zh/en/yue/ja/ko).
            args += ["--request-option", f"language={lang}"]
        await job.run(_cli(*args), cwd=config.AUDIOCPP_ROOT, log_name="asr.log", on_line=on_line)

        all_text = "".join(texts.values())
        limit = 24 if (_HANZI.search(all_text) or _KANA.search(all_text)) else 60
        to_simplified = _t2s().convert if _should_simplify(lang, all_text) else (lambda t: t)

        chunk_items: list[tuple[dict, str, str]] = []
        plain: list[str] = []
        for c in chunks:
            cid = f"{c['index']:05d}"
            raw_text = to_simplified(texts.get(cid, "").strip())
            cleaned = re.sub(r"<\|[^|]*\|>", "", raw_text).strip()
            if not cleaned:
                continue
            plain.append(cleaned)
            chunk_items.append((c, cid, cleaned))
        if not plain:
            raise JobFailed(tr("没有识别出文字"))

        used_precise = False
        words: list[dict] | None = None
        if aligner_model is not None:
            words = await _align_chunks_precise(job, aligner_model, chunk_dir, chunk_items, lang)
            if words:
                used_precise = True

        if used_precise and words:
            cues = _build_srt_from_words(words, limit, total_duration=duration)
            srt_text = _format_srt(cues)
        else:
            # Estimate word timings from VAD chunk spans so editing / retiming always works.
            est_words: list[dict] = []
            est_cues: list[tuple[float, float, str]] = []
            for c, _, cleaned in chunk_items:
                c_start, c_end = c["start_sample"] / SR, c["end_sample"] / SR
                est_cues.extend(_split_line(cleaned, c_start, c_end, limit))
                est_words.extend(_estimate_word_timings(_tokenize_display(cleaned), c_start, c_end))
            words = _enforce_monotonic(est_words)
            srt_text = _format_srt(est_cues)
    finally:
        shutil.rmtree(chunk_dir, ignore_errors=True)

    joiner = "" if limit == 24 else " "
    full_text = joiner.join(plain)
    (job.dir / "transcript.txt").write_text(full_text + "\n", encoding="utf-8")
    (job.dir / "subtitles.srt").write_text(srt_text, encoding="utf-8")
    (job.dir / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return {
        "text": "transcript.txt",
        "srt": "subtitles.srt",
        "duration": duration,
        "preview": full_text[:2000],
        "model": model_id,
        "precise": used_precise,
    }


def _retime_words(
    old_words: list[dict],
    edited_text: str,
    duration: float = 0.0,
) -> tuple[list[dict], set[int]]:
    """Align edited text onto previous word timestamps; newlines record forced SRT line breaks."""
    lines = [ln.strip() for ln in edited_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    new_tokens: list[str] = []
    forced_breaks: set[int] = set()
    for line in lines:
        if not line:
            continue
        toks = _tokenize_display(line)
        if not toks:
            continue
        if new_tokens:
            forced_breaks.add(len(new_tokens))
        new_tokens.extend(toks)
    if not new_tokens:
        return [], set()
    timed_ref = [(str(w["w"]), float(w["s"]), float(w["e"])) for w in old_words]
    end_bound = max(duration, timed_ref[-1][2] if timed_ref else 0.0)
    words = _align_tokens_to_timed_words(new_tokens, timed_ref, 0.0, end_bound)
    return words, forced_breaks


async def retime(job: Job) -> dict:
    p = job.params
    source_id = re.sub(r"[^0-9a-f]", "", str(p.get("source") or ""))
    source_dir = config.LIBRARY_DIR / source_id if source_id else None
    if not source_id or source_dir is None or not source_dir.is_dir():
        raise JobFailed(tr("找不到原始转写作品"))

    raw_text = str(p.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")
    clean_text = "\n".join(line.strip() for line in raw_text.split("\n")).strip()
    if not clean_text:
        raise JobFailed(tr("请输入修改后的文字"))

    meta: dict = {}
    meta_path = source_dir / "job.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
    orig_result = meta.get("result") or {}
    duration = float(orig_result.get("duration") or 0.0)

    if isinstance(meta.get("titleTemplate"), list) and len(meta["titleTemplate"]) == 2:
        job.title_template = meta["titleTemplate"]
        job.title = tr(job.title_template[0], **job.title_template[1])
    else:
        job.title = str(meta.get("title") or tr("文字稿"))
    job.save()

    job.update(20, tr("正在重新对齐字幕"))
    words_path = source_dir / "words.json"
    srt_path = source_dir / "subtitles.srt"
    old_words: list[dict] = []
    if words_path.is_file():
        try:
            loaded = json.loads(words_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                old_words = loaded
        except (OSError, ValueError):
            old_words = []
    if not old_words and srt_path.is_file():
        old_words = _words_from_srt(srt_path.read_text(encoding="utf-8"))
    if not old_words:
        raise JobFailed(tr("找不到原始字幕时间信息"))

    new_words, forced_breaks = _retime_words(old_words, clean_text, duration=duration)
    if not new_words:
        raise JobFailed(tr("请输入修改后的文字"))

    limit = 24 if (_HANZI.search(clean_text) or _KANA.search(clean_text)) else 60
    cues = _build_srt_from_words(new_words, limit, forced_breaks=forced_breaks, total_duration=duration)
    job.dir.mkdir(parents=True, exist_ok=True)
    (job.dir / "transcript.txt").write_text(clean_text + "\n", encoding="utf-8")
    (job.dir / "subtitles.srt").write_text(_format_srt(cues), encoding="utf-8")
    (job.dir / "words.json").write_text(json.dumps(new_words, ensure_ascii=False), encoding="utf-8")
    return {
        "text": "transcript.txt",
        "srt": "subtitles.srt",
        "duration": duration or (new_words[-1]["e"] if new_words else 0.0),
        "preview": clean_text[:2000],
        "model": orig_result.get("model", ""),
        "precise": bool(orig_result.get("precise", False)),
    }


def _source_title(ref, source: Path, source_name: str | None) -> str:
    if isinstance(ref, dict) and ref.get("library"):
        meta = config.LIBRARY_DIR / str(ref["library"]) / "job.json"
        try:
            title = json.loads(meta.read_text(encoding="utf-8")).get("title")
            if title:
                return str(title)[:20]
        except (OSError, ValueError):
            pass
    return (Path(source_name or source.name).stem or tr("音频"))[:20]


def _parse_has_video(ffmpeg_stderr: str) -> bool:
    """True when ffmpeg -i reports a real video stream (ignoring cover art / attached pics)."""
    for line in ffmpeg_stderr.splitlines():
        if _VIDEO_STREAM.search(line) and "attached pic" not in line.lower():
            return True
    return False


async def _has_video_stream(path: Path) -> bool:
    proc = await asyncio.create_subprocess_exec(
        config.FFMPEG, "-hide_banner", "-i", str(path),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE, **procs.spawn_kwargs())
    _, err = await proc.communicate()
    return _parse_has_video(err.decode(errors="replace"))


async def _tick(job: Job, expected: float, start: float, stop: asyncio.Event, lo: float, hi: float, labels):
    while not stop.is_set():
        frac = min(1.0, (time.time() - start) / expected)
        label = labels[min(len(labels) - 1, int(frac * len(labels)))]
        job.update(lo + (hi - lo) * frac * 0.97, tr(label))
        try:
            await asyncio.wait_for(stop.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            pass


async def clean(job: Job) -> dict:
    model = catalog.model_path("music.stems")
    if model is None:
        raise JobFailed(tr("去配乐模型未安装，请在设置里下载"))

    p = job.params
    ref = p.get("source")
    source = uploads.resolve(ref)
    job.set_title("去配乐 · {name}", name=_source_title(ref, source, p.get("sourceName")))
    job.save()

    mix = job.dir / "mix.wav"
    stems_dir = job.dir / "stems"
    voice_wav = job.dir / "voice.wav"
    voice_m4a = job.dir / "voice.m4a"
    bg_wav = job.dir / "background.wav"
    voice_mp4 = job.dir / "voice.mp4"

    try:
        job.update(3, tr("正在读取音频"))
        has_video = await _has_video_stream(source)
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

        expected = max(5.0, duration * (16.0 / 45.0))
        cmd = _cli("--task", "sep", "--family", "htdemucs", "--model", model, "--audio", mix, "--out-dir", stems_dir)
        stop = asyncio.Event()
        ticker = asyncio.create_task(_tick(job, expected, time.time(), stop, 10, 82,
                                           ["正在加载人声分离模型", "正在分离人声与背景音", "正在输出音频"]))
        try:
            await job.run(cmd, cwd=config.AUDIOCPP_ROOT, log_name="clean.log")
        finally:
            stop.set()
            await ticker

        for stem_name in ("vocals", "drums", "bass", "other"):
            if not (stems_dir / f"{stem_name}.wav").exists():
                raise JobFailed(tr("去配乐完成，但没有找到音轨文件"))

        (stems_dir / "vocals.wav").replace(voice_wav)

        job.update(85, tr("正在合成背景音"))
        await job.run([
            config.FFMPEG, "-y", "-v", "error",
            "-i", stems_dir / "drums.wav",
            "-i", stems_dir / "bass.wav",
            "-i", stems_dir / "other.wav",
            "-filter_complex", "amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.891:level=false",
            "-c:a", "pcm_s16le", bg_wav,
        ], log_name="ffmpeg.log")
        if not bg_wav.exists():
            raise JobFailed(tr("去配乐完成，但没有找到音轨文件"))

        job.update(89, tr("正在完成音频文件"))
        await media.finish_audio(job, voice_wav, voice_m4a)

        video_out: str | None = None
        if has_video:
            job.update(93, tr("正在合成视频"))
            try:
                await job.run([
                    config.FFMPEG, "-y", "-v", "error", "-i", source, "-i", voice_wav,
                    "-map", "0:V:0", "-map", "1:a:0",
                    "-c:v", "copy",
                    "-af", "alimiter=limit=0.891:level=false", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", voice_mp4,
                ], log_name="ffmpeg.log")
            except RuntimeError:
                await job.run([
                    config.FFMPEG, "-y", "-v", "error", "-i", source, "-i", voice_wav,
                    "-map", "0:V:0", "-map", "1:a:0",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                    "-af", "alimiter=limit=0.891:level=false", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", voice_mp4,
                ], log_name="ffmpeg.log")
            if voice_mp4.exists():
                video_out = "voice.mp4"
    finally:
        mix.unlink(missing_ok=True)
        shutil.rmtree(stems_dir, ignore_errors=True)

    final_dur = await media.probe_duration(voice_m4a) or duration
    return {
        "audio": "voice.m4a",
        "wav": "voice.wav",
        "background": "background.wav",
        "video": video_out,
        "duration": final_dur,
    }


def _kokoro_text(text: str) -> str:
    try:
        return cn2an.transform(text, "an2cn")
    except Exception:
        return text


async def _kokoro(job: Job, text: str, voice: str, out: Path, log: str = "tts.log") -> None:
    model = catalog.model_path("speech.tts-fast")
    if model is None:
        raise JobFailed(tr("快速配音模型未安装，请在设置里下载"))
    await job.run(_cli("--task", "tts", "--family", "kokoro_tts", "--model", model, "--language", "zh",
                       "--voice-id", voice, "--text", _kokoro_text(text), "--out", out),
                  cwd=config.AUDIOCPP_ROOT, log_name=log)


async def _preset_reference(job: Job, voice: str) -> tuple[Path, str]:
    """Kokoro rendering of a preset voice, cached, used as a Qwen3-TTS reference."""
    cache = config.DATA_DIR / "voices" / f"{voice}.wav"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        await _kokoro(job, PRESET_REF_TEXT, voice, cache, log="voice-ref.log")
    return cache, PRESET_REF_TEXT


_SPANISH_WORDS = re.compile(r"\b(?:el|los|las|una|del|con|para|por|muy|esta|pero|como|y|no|se)\b")
_GERMAN_WORDS = re.compile(r"\b(?:der|die|das|und|ist|nicht|ein|eine|mit|wir|ich|sie|auf|für|zu)\b")


def _detect_tts_language(text: str) -> str:
    """Detect language for Ming TTS when auto: kana→ja, hangul→ko, else llm.detect_language."""
    if _KANA.search(text):
        return "ja"
    if _HANGUL.search(text):
        return "ko"
    if _HANZI.search(text):
        return "zh"
    if re.search(r"[ñ¿¡]", text, re.I) or len(set(_SPANISH_WORDS.findall(text.lower()))) >= 3:
        return "es"
    if "ß" in text or len(set(_GERMAN_WORDS.findall(text.lower()))) >= 3:
        return "de"
    return llm.detect_language(text, lyrics=True)


def _split_by_delim(text: str, pattern: re.Pattern) -> list[str]:
    pieces = pattern.split(text)
    out: list[str] = []
    for i in range(0, len(pieces), 2):
        body = pieces[i]
        delim = pieces[i + 1] if i + 1 < len(pieces) else ""
        item = (body + delim).strip()
        if item:
            out.append(item)
    return out


def _ming_chunk_limit(text: str, lang: str) -> int:
    if lang in ("zh", "ja", "ko") or _HANZI.search(text) or _KANA.search(text) or _HANGUL.search(text):
        return MING_CHUNK_LIMIT_CJK
    return MING_CHUNK_LIMIT_LATIN


def _split_long_piece(piece: str, limit: int, is_cjk: bool) -> list[str]:
    if len(piece) <= limit:
        return [piece]
    clauses = _split_by_delim(piece, _MING_CLAUSE_SPLIT)
    joiner = "" if is_cjk else " "
    out: list[str] = []
    buf = ""
    for clause in clauses:
        if len(clause) > limit:
            if buf:
                out.append(buf)
                buf = ""
            if not is_cjk and " " in clause:
                for line in _wrap_words(clause, limit):
                    if len(line) <= limit:
                        out.append(line)
                    else:
                        out.extend(line[i:i + limit] for i in range(0, len(line), limit))
            else:
                out.extend(clause[i:i + limit] for i in range(0, len(clause), limit))
        elif buf and len(buf) + len(joiner) + len(clause) > limit:
            out.append(buf)
            buf = clause
        else:
            buf = f"{buf}{joiner}{clause}" if buf else clause
    if buf:
        out.append(buf)
    return out


def _split_ming_chunks(text: str, lang: str, designed: bool = False) -> list[str]:
    """Split long text on sentence boundaries so each Ming call stays within a stable length."""
    text = text.strip()
    limit = _ming_chunk_limit(text, lang)
    is_cjk = limit == MING_CHUNK_LIMIT_CJK
    if len(text) <= limit:
        return [text]
    if designed:
        first, *rest = _pack_ming_chunks(text, MING_FIRST_CHUNK_CJK if is_cjk else MING_FIRST_CHUNK_LATIN, is_cjk)
        return [first, *(_pack_ming_chunks("\n".join(rest), limit, is_cjk) if rest else [])]
    return _pack_ming_chunks(text, limit, is_cjk)


def _pack_ming_chunks(text: str, limit: int, is_cjk: bool) -> list[str]:

    sentences: list[str] = []
    for para in re.split(r"\r?\n+", text):
        para = para.strip()
        if not para:
            continue
        for sent in _split_by_delim(para, _MING_SENTENCE_SPLIT):
            sentences.extend(_split_long_piece(sent, limit, is_cjk))

    joiner = "" if is_cjk else " "
    chunks: list[str] = []
    buf = ""
    for sent in sentences:
        if buf and len(buf) + len(joiner) + len(sent) > limit:
            chunks.append(buf)
            buf = sent
        else:
            buf = f"{buf}{joiner}{sent}" if buf else sent
    if buf:
        chunks.append(buf)
    return chunks or [text[:limit]]


async def _concat_wavs(job: Job, parts: list[Path], out: Path, gap: float = MING_CHUNK_GAP_SECONDS) -> None:
    """Concatenate WAV chunks with a short silence gap between consecutive chunks."""
    if len(parts) == 1:
        parts[0].replace(out)
        return
    cmd: list = [config.FFMPEG, "-y", "-v", "error"]
    for part in parts:
        cmd += ["-i", part]
    filters = [f"[{i}:a]apad=pad_dur={gap}[a{i}]" for i in range(len(parts) - 1)]
    concat_in = "".join(f"[a{i}]" for i in range(len(parts) - 1)) + f"[{len(parts) - 1}:a]"
    filters.append(f"{concat_in}concat=n={len(parts)}:v=0:a=1[out]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[out]", "-c:a", "pcm_s16le", out]
    await job.run(cmd, log_name="ffmpeg.log")


async def _prepare_clone_reference(job: Job, clone_ref) -> tuple[Path, str]:
    ref = job.dir / "voice-ref.wav"
    job.update(5, tr("正在分析参考声音"))
    dur = await to_wav16k(job, uploads.resolve(clone_ref), ref)
    if dur < 3:
        raise JobFailed(tr("参考录音太短，请提供 5 到 20 秒的清晰人声"))
    if dur > 30:
        await job.run([config.FFMPEG, "-y", "-v", "error", "-i", ref, "-t", "20", str(ref) + ".cut.wav"],
                      log_name="ffmpeg.log")
        Path(str(ref) + ".cut.wav").replace(ref)
    ref_text = await _reference_text(job, ref)
    return ref, ref_text


async def _shorten_ming_reference(job: Job, ref: Path, ref_text: str) -> tuple[Path, str]:
    """Cut a long reference at its quietest moment between 6 and 10 s and transcribe what is left."""
    try:
        with wave.open(str(ref)) as w:
            params, rate = w.getparams(), w.getframerate()
            if w.getnframes() / rate <= MING_REF_MAX_SECONDS or w.getsampwidth() != 2:
                return ref, ref_text
            frames = w.readframes(MING_REF_CUT_SECONDS * rate)
    except (EOFError, wave.Error):  # not a plain PCM WAV: let the engine read it
        return ref, ref_text
    samples = memoryview(frames).cast("h")
    step = rate * params.nchannels // 10
    starts = range(6 * rate * params.nchannels, len(samples) - step + 1, step)
    quiet = min(starts, key=lambda i: sum(abs(x) for x in samples[i:i + step]))
    short = job.dir / "voice-ref-short.wav"
    with wave.open(str(short), "wb") as w:
        w.setparams(params)
        w.writeframes(samples[:quiet + step // 2 // params.nchannels * params.nchannels].tobytes())
    return short, await _reference_text(job, short)


async def _synthesize_ming(
    job: Job,
    model: Path,
    text: str,
    tts_lang: str,
    wav: Path,
    *,
    design: str | None = None,
    ref: Path | None = None,
    ref_text: str = "",
) -> None:
    speakable = _speakable(text, tts_lang)
    chunks = _split_ming_chunks(speakable, tts_lang, designed=design is not None)
    if ref is not None:
        ref, ref_text = await _shorten_ming_reference(job, ref, ref_text)

    def _chunk_cmd(chunk: str, out_wav: Path, *, use_design: bool, ref_wav: Path | None, ref_txt: str) -> list:
        if use_design:
            return [
                "--family", "ming3_tts", "--task", "vdes", "--model", model,
                "--request-option", f"instruct={design}",
                "--text", chunk, "--request-option", f"language={tts_lang}", "--out", out_wav,
            ]
        return [
            "--family", "ming3_tts", "--task", "clon", "--model", model,
            "--voice-ref", ref_wav, "--request-option", f"reference_text={ref_txt}",
            "--text", chunk, "--request-option", f"language={tts_lang}", "--out", out_wav,
        ]

    if len(chunks) == 1:
        job.update(20, tr("正在朗读"))
        cmd = _chunk_cmd(chunks[0], wav, use_design=(design is not None), ref_wav=ref, ref_txt=ref_text)
        await job.run(_cli(*cmd), cwd=config.AUDIOCPP_ROOT, log_name="tts.log")
        return

    chunks_dir = job.dir / "ming_chunks"
    chunks_dir.mkdir(exist_ok=True)
    part_wavs: list[Path] = []
    try:
        first_wav: Path | None = None
        for idx, chunk in enumerate(chunks):
            job.update(20 + 70 * idx / len(chunks), tr("正在朗读"))
            part_wav = chunks_dir / f"chunk_{idx:03d}.wav"
            if design is not None and idx == 0:
                cmd = _chunk_cmd(chunk, part_wav, use_design=True, ref_wav=None, ref_txt="")
            elif design is not None:
                # Reuse the first designed chunk as the cloning reference so voice identity stays consistent.
                cmd = _chunk_cmd(chunk, part_wav, use_design=False, ref_wav=first_wav, ref_txt=chunks[0])
            else:
                cmd = _chunk_cmd(chunk, part_wav, use_design=False, ref_wav=ref, ref_txt=ref_text)
            await job.run(_cli(*cmd), cwd=config.AUDIOCPP_ROOT, log_name="tts.log")
            if not part_wav.exists():
                raise JobFailed(tr("生成完成，但没有找到音频"))
            if idx == 0:
                first_wav = part_wav
            part_wavs.append(part_wav)
        job.update(91, tr("正在拼接音频"))
        await _concat_wavs(job, part_wavs, wav)
    finally:
        shutil.rmtree(chunks_dir, ignore_errors=True)


async def synthesize(job: Job) -> dict:
    p = job.params
    text = str(p.get("text", "")).strip()
    if not text:
        raise JobFailed(tr("请输入要朗读的文字"))
    if len(text) > 5000:
        raise JobFailed(tr("一次最多朗读 5000 字，请分段生成"))
    voice = p.get("voice") or {}
    has_design = "design" in voice and voice.get("design") is not None
    design = str(voice.get("design") or "").strip() if has_design else None
    if has_design:
        if not design:
            raise JobFailed(tr("请输入音色描述"))
        if len(design) > 200:
            raise JobFailed(tr("音色描述最多 200 字"))
    preset = None if has_design else voice.get("preset")
    req_model = str(p.get("model") or "").strip()
    req_lang = str(p.get("language") or "").strip().lower()
    lang = req_lang if req_lang in TTS_LANGUAGES else ""
    is_zh_preset = preset in KOKORO_VOICES
    is_fr_preset = preset in FRENCH_VOICES

    ming_model = catalog.model_path("speech.ming")
    ming_available = ming_model is not None

    use_ming = has_design or req_model == "speech.ming"

    # Chinese preset voices reading French switch to Ming when installed; otherwise keep the old error.
    if lang == "fr" and is_zh_preset and not use_ming:
        if ming_available:
            use_ming = True
        else:
            raise JobFailed(tr("中文音色暂不支持朗读法语，请改选法语音色或使用自己的录音"))

    # Auto-select Ming on cross-lingual preset synthesis when no model was explicitly requested.
    if not use_ming and not req_model and ming_available and (is_zh_preset or is_fr_preset):
        voice_lang = "fr" if is_fr_preset else "zh"
        target_lang = lang or _detect_tts_language(text)
        if target_lang != voice_lang and target_lang in MING_LANGUAGES:
            use_ming = True

    # In tests Qwen3-TTS garbled these languages with a French reference voice, whichever model was picked.
    if not use_ming and is_fr_preset:
        target_lang = lang or _detect_tts_language(text)
        if target_lang in ("zh", "ja", "ko", "es"):
            if ming_available:
                use_ming = True
            elif target_lang == "zh":
                raise JobFailed(tr("法语音色朗读中文需要 Ming 3.0，请在设置里下载，或改选中文音色"))

    if use_ming:
        if ming_model is None:
            raise JobFailed(tr("Ming 3.0 配音模型未安装，请在设置里下载"))
        if lang and lang not in MING_LANGUAGES:
            raise JobFailed(tr("Ming 3.0 暂不支持该语言，请改用 Qwen3-TTS"))

    job.set_title("配音 · {text}", text=text[:14])
    job.save()
    wav = job.dir / "speech.wav"
    has_latin = bool(re.search(r"[A-Za-z]{2,}", text))

    if use_ming:
        tts_lang = lang or _detect_tts_language(text)
        if has_design:
            ref, ref_text = None, ""
        elif is_fr_preset:
            ref = config.ASSETS_DIR / "voices" / f"{preset}.wav"
            if not ref.exists():
                raise JobFailed(tr("法语参考音频文件缺失"))
            _, ref_text = FRENCH_VOICES[preset]
        elif is_zh_preset:
            job.update(8, tr("正在准备音色"))
            ref, ref_text = await _preset_reference(job, preset)
        else:
            ref, ref_text = await _prepare_clone_reference(job, voice.get("clone"))
        await _synthesize_ming(job, ming_model, text, tts_lang, wav, design=design, ref=ref, ref_text=ref_text)
        engine = "ming3_tts"
        result_lang = tts_lang
    elif is_zh_preset and lang in ("", "zh") and not has_latin and req_model != "speech.tts":
        # Kokoro reads Chinese preset voices fastest but skips Latin words.
        job.update(20, tr("正在朗读"))
        await _kokoro(job, text, preset, wav)
        engine = "kokoro"
        result_lang = lang or "zh"
    else:
        qwen_model = catalog.model_path("speech.tts")
        if is_fr_preset:
            if qwen_model is None:
                raise JobFailed(tr("配音模型未安装，请在设置里下载"))
            ref = config.ASSETS_DIR / "voices" / f"{preset}.wav"
            if not ref.exists():
                raise JobFailed(tr("法语参考音频文件缺失"))
            _, ref_text = FRENCH_VOICES[preset]
            tts_lang = lang or "fr"
            run_ming_clone = False
        elif is_zh_preset:
            if qwen_model is None:
                raise JobFailed(tr("配音模型未安装，请在设置里下载"))
            job.update(8, tr("正在准备音色"))
            ref, ref_text = await _preset_reference(job, preset)
            tts_lang = lang
            run_ming_clone = False
        else:
            if qwen_model is None and not (not req_model and ming_available):
                raise JobFailed(tr("配音模型未安装，请在设置里下载"))
            ref, ref_text = await _prepare_clone_reference(job, voice.get("clone"))
            target_lang = lang or _detect_tts_language(text)
            run_ming_clone = bool(
                not req_model and ming_available and ref_text
                and _detect_tts_language(ref_text) != target_lang
                and target_lang in MING_LANGUAGES
            )
            tts_lang = target_lang if run_ming_clone else lang

        if run_ming_clone:
            await _synthesize_ming(job, ming_model, text, tts_lang, wav, design=None, ref=ref, ref_text=ref_text)
            engine = "ming3_tts"
            result_lang = tts_lang
        else:
            if qwen_model is None:
                raise JobFailed(tr("配音模型未安装，请在设置里下载"))
            job.update(20, tr("正在朗读"))
            cmd = ["--task", "tts", "--family", "qwen3_tts", "--model", qwen_model, "--voice-ref", ref,
                   "--reference-text", ref_text, "--text", _speakable(text, tts_lang), "--out", wav]
            if tts_lang:
                cmd += ["--language", TTS_LANGUAGES[tts_lang]]
            await job.run(_cli(*cmd), cwd=config.AUDIOCPP_ROOT, log_name="tts.log")
            engine = "qwen3_tts"
            result_lang = tts_lang

    if not wav.exists():
        raise JobFailed(tr("生成完成，但没有找到音频"))
    job.update(95, tr("正在完成音频文件"))
    m4a = job.dir / "speech.m4a"
    await media.finish_audio(job, wav, m4a)
    return {"audio": "speech.m4a", "wav": "speech.wav", "duration": await media.probe_duration(m4a),
            "text": text, "engine": engine, "language": result_lang}


async def _reference_text(job: Job, ref: Path) -> str:
    """Transcribe the cloning reference so the user never has to type it."""
    model = catalog.model_path("speech.asr")
    if model is None:
        return ""
    out = await job.run(_cli("--task", "asr", "--family", "qwen3_asr", "--model", model, "--text", "",
                             "--audio", ref), cwd=config.AUDIOCPP_ROOT, log_name="ref-asr.log")
    lines = [l.split("=", 1)[1] for l in out.splitlines() if l.startswith("text_output=")]
    return "".join(lines).strip()
