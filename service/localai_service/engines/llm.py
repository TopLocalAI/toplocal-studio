"""Small local LLM (llama.cpp) used as a writing assistant: song lyrics, prompt expansion."""
import re

from .. import catalog, config
from ..i18n import tr
from ..jobs import Job, JobFailed

LYRICS_SYSTEM = (
    "你是一位专业作词人。根据用户对歌曲的描述写一首可以直接演唱的歌词。"
    "要求：严格按指定的歌词语言创作；结构为 [Verse]、[Pre-Chorus]、[Chorus]、[Verse]、[Chorus]、[Bridge]、[Chorus]；"
    "每段 2 到 4 行；中文歌词每行不超过 14 个字，不要夹杂任何英文单词；"
    "英文歌词全部用英文；法语歌词全部用自然法语，每行不超过约 9 个词，不要夹杂任何英文单词；"
    "副歌押韵、朗朗上口。"
    "只输出歌词本身，每段前用英文方括号标出段落名，不要解释，不要标题。"
)

_FRENCH_EXPLICIT = re.compile(r"法语|\bfrench\b|\bfran[cç]ais\b", re.IGNORECASE)
_FRENCH_ACCENTS = re.compile(r"[àâäæçéèêëîïôœùûüÿÀÂÄÆÇÉÈÊËÎÏÔŒÙÛÜŸ]")
_FRENCH_WORDS = re.compile(
    r"\b(?:le|la|les|un|une|des|du|de|et|est|sont|dans|avec|sous|sur|pas|plus|"
    r"je|tu|il|elle|nous|vous|ils|elles|mon|ma|mes|tes|ses|notre|votre|"
    r"qui|que|quoi|mais|où|comme|tout|tous|toute|toutes|cette|ces|aux|au|ce|se|"
    r"ne|suis|sommes|êtes|avoir|être|faire|cœur|coeur|amour|nuit|jour|vie|chanson|"
    r"sa|changez|mettez|ajoutez|enlevez|supprimez|remplacez|soleil|très|sans|chez|vers|entre|aussi|quand|bien|ici|là)\b"
    r"|(?:^|[\s,(])(?:l'|d'|j'|n'|s'|c'|m'|t'|qu')",
    re.IGNORECASE,
)


def detect_language(text: str, *, lyrics: bool = False) -> str:
    """Detect zh/fr/en. A description may name the language ("a French song"); lyrics only show it."""
    if not lyrics and _FRENCH_EXPLICIT.search(text):
        return "fr"
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    accents = len(_FRENCH_ACCENTS.findall(text))
    fr_words = {m.strip(" ,(").lower() for m in _FRENCH_WORDS.findall(text)}
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    if len(fr_words) >= 2 or accents >= 2 or (accents >= 1 and (len(fr_words) >= 1 or len(words) <= 3)):
        return "fr"
    return "en"


def _chatml(system: str, user: str) -> str:
    return (f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n")


async def complete(job: Job, system: str, user: str, *, max_tokens: int = 700, temperature: float = 0.8,
                   seed: int = -1) -> str:
    model = catalog.model_path("llm.writer")
    if model is None:
        raise JobFailed(tr("写作助手模型未安装，请在设置里下载后再试，或切换到“我的歌词”模式"))
    out = await job.run([
        config.LLAMA_COMPLETION, "-m", model, "-p", _chatml(system, user), "-no-cnv", "--no-display-prompt",
        "-n", str(max_tokens), "--temp", str(temperature), "-s", str(seed), "-ngl", "99", "-c", "4096",
        "--simple-io", "--no-warmup",
    ], log_name="llm.log")
    return out.split("<|im_end|>")[0].replace("[end of text]", "").strip()


_HAN = re.compile(r"[\u3400-\u9fff]+")


async def _complete_in(job: Job, lang: str, system: str, user: str, *, seed: int = -1, **options) -> str:
    """complete() for one output language: the writer sometimes drops Chinese words into French or English."""
    out = await complete(job, system, user, seed=seed, **options)
    if lang != "zh" and _HAN.search(out):
        out = await complete(job, system, user, seed=seed + 1 if seed >= 0 else -1, **options)
        out = re.sub(r"[ \t]{2,}", " ", _HAN.sub("", out))
    return out


def clean_lyrics(text: str) -> str:
    """Keep bracketed section tags and lyric lines; drop chatter the model may add."""
    lines = []
    for line in text.splitlines():
        line = line.strip().strip("*")
        if not line:
            if lines and lines[-1]:
                lines.append("")
            continue
        if re.match(r"^(歌词|标题|Title|Lyrics|Paroles|Titre)\s*[:：]", line, re.IGNORECASE):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


async def write_lyrics(job: Job, description: str, styles: list[str], seed: int, language: str = "") -> str:
    lang = language if language in ("zh", "en", "fr") else detect_language(description)
    style = f"风格：{'、'.join(styles)}。" if styles else ""
    # Style tags are Chinese labels; state the lyric language explicitly so non-Chinese
    # descriptions still get lyrics in the requested language.
    lang_hint = {
        "zh": "歌词全部使用中文，每行不超过 14 个字，不要夹杂英文。",
        "en": "Write the lyrics entirely in English.",
        "fr": "Écris les paroles entièrement en français naturel, environ 9 mots maximum par ligne, sans aucun mot anglais.",
    }[lang]
    text = await _complete_in(job, lang, LYRICS_SYSTEM, f"{style}歌曲描述：{description}\n{lang_hint}", seed=seed)
    lyrics = clean_lyrics(text)
    if lang == "zh":
        # Chinese song: drop stray Latin words inside lyric lines (section tags stay).
        lyrics = "\n".join(
            l if l.startswith("[") else re.sub(r"\s*[A-Za-z][A-Za-z'’-]*", "", l).strip()
            for l in lyrics.splitlines()
        )
    if "[" not in lyrics or len(lyrics) < 20:
        raise JobFailed(tr("歌词生成失败，请换个描述再试一次"))
    return lyrics


VIDEO_SYSTEM = (
    "You write prompts for a text-to-video model. Rewrite the user's idea as one English paragraph "
    "of 60 to 110 words describing, in present tense: the main subject and its appearance, the action "
    "as it unfolds over a few seconds, the setting, lighting and colors, {camera}and the ambient "
    "sounds. Keep every concrete detail the user gave. Keep any quoted dialogue or spoken lines "
    "verbatim in their original language. Do not add text overlays or dialogue unless asked. "
    "Output only the paragraph."
)


IMAGE_MOTION_SYSTEM = (
    "You write prompts for an image-to-video model. The first frame is a picture you cannot see. Rewrite the "
    "user's request as 25 to 60 words of English in present tense describing only the motion, facial expression, "
    "gestures and ambient sounds over a few seconds. Translate pronouns (elle = she, il = he); they are not names. "
    "Call the main subject 'the subject', 'she' or 'he'. Never describe or guess the place, clothing, hair color, "
    "age, lighting, colors, art style or medium, and never add people or objects the user did not mention. Keep any "
    "quoted dialogue verbatim in its original language inside double quotes. Output only the prompt."
)


async def video_prompt(job: Job, idea: str, from_image: bool, image_desc: str = "", camera: str = "auto") -> str:
    """Expand a short idea into the detailed English prompt LTX works best with."""
    cam = camera or "auto"
    if cam == "auto":
        system = VIDEO_SYSTEM.format(camera="the camera movement, ")
    else:
        system = VIDEO_SYSTEM.format(camera="") + (
            " Do not describe any camera movement, panning, tilting, zooming, tracking, or framing changes."
        )
    hint = ""
    if from_image and image_desc:
        hint = ("The first frame is given as an image; describe the motion that follows and keep the exact "
                "visual style of that image (for a painting or illustration, say so explicitly in the first "
                "sentence and keep it that medium, never turn it into a photograph). "
                f"The image shows: {image_desc}. Motion requested: ")
    elif from_image:
        # The writer cannot see an uploaded picture: anything it says about looks or place is made up
        # and pulls the video away from the photo, so it may only describe what moves and sounds.
        system = IMAGE_MOTION_SYSTEM
        if cam == "auto":
            system += " You may add one gentle camera movement."
        else:
            system += " Do not mention the camera."
        hint = "Motion requested: "
    text = await complete(job, system, hint + idea, max_tokens=260, temperature=0.6)
    text = " ".join(text.split())
    return text if len(text) > 40 else idea


IMAGE_SYSTEM = (
    "你是文生图提示词助手。把用户的一句话扩写成一段适合图像模型的画面描述，"
    "包含主体、环境、光线、构图、色调和风格，60 到 120 字。"
    "用户写在引号里的文字必须原样保留在引号里。使用和用户相同的语言。只输出描述本身，不要解释。"
)
MUSIC_SYSTEM = (
    "你是音乐制作助手。把用户对歌曲的简单描述扩写得更具体：情绪、节奏、乐器、人声和段落起伏，"
    "40 到 80 字。使用和用户相同的语言。只输出描述本身，不要写歌词，不要解释。"
)
# A Chinese instruction makes the writer mix Chinese into other languages, so those get their own.
_POLISH = {
    "image": "You write prompts for an image model. Expand the user's idea into one paragraph of 40 to 80 words "
             "describing the subject, setting, light, composition, colors and style. Keep every detail the user gave "
             "and copy text inside quotation marks unchanged. ",
    "music": "You are a music producer. Expand the user's idea into a more specific description of the song: mood, "
             "rhythm, instruments, vocals and how it builds, in 30 to 60 words. Do not write lyrics. ",
}
_POLISH_LANGUAGE = {"fr": "Write in natural, correct French only.", "en": "Write in English only."}


_QUOTED = re.compile(r"«\s*(.+?)\s*»|“(.+?)”|\"(.+?)\"")
TRANSLATE_SYSTEM = (
    "You translate prompts for an image model from {language} to English. Translate everything faithfully and add "
    "nothing. Name places so that they cannot be mistaken for an object: 'plateau de télévision' is 'television "
    "studio', not 'TV set'. Always write the gender the original gives each person: 'une présentatrice' is 'a female "
    "presenter', 'une infirmière' is 'a female nurse', 'un infirmier' is 'a male nurse', 'deux danseuses' is 'two "
    "female dancers'. Weather surrounds people: 'sous la neige' is 'outdoors in falling snow', never "
    "'under the snow'. Copy text inside quotation marks unchanged, in its original language, inside double quotes. "
    "Output only the translation."
)


async def french_to_english(job: Job, text: str) -> str:
    """Translate a French picture prompt; returns `text` when it is not French or the writer cannot help."""
    return await to_english(job, text, {"fr": "French"})


async def to_english(job: Job, text: str, languages: dict | None = None) -> str:
    """Translate a French or Chinese picture prompt, or return it unchanged like french_to_english."""
    language = (languages or {"fr": "French", "zh": "Chinese"}).get(detect_language(text, lyrics=True))
    if language is None or not catalog.installed("llm.writer"):
        return text
    try:
        out = await complete(job, TRANSLATE_SYSTEM.replace("{language}", language), text, max_tokens=400, temperature=0.1, seed=1)
    except (JobFailed, RuntimeError):
        return text
    out = " ".join(out.split())
    quoted = [next(g for g in m.groups() if g) for m in _QUOTED.finditer(text)]
    if not quoted:
        out = out.strip('"“”').strip()  # the writer sometimes wraps its answer, and image models draw quoted text
    if not out or len(out) > 3 * len(text) + 40 or any(q not in out for q in quoted):
        return text
    return out


# FLUX 3 often returns the photo untouched for a bare scene ("the same woman in a night market"). An explicit
# "Replace the entire background with ..." worked in 34 of 34 test images, so requests are rewritten first.
EDIT_SYSTEM = (
    "You turn a user's request about a photo into one clear English editing instruction for an image editor. "
    "If the request names a place, scene, weather, season or time of day, start with 'Replace the entire background with' and describe that place in a few concrete words, then add the other changes asked for, including clothes, posture and action. "
    "A request about clothes, hair, objects, people, text or colors names no place: then never replace the background, only state the change and end with 'Leave everything else unchanged.' "
    "Keep every detail the user gave and add no other change. Keep references such as 'image 1' and 'image 2'. "
    "Copy text inside quotation marks unchanged, inside double quotes. Output only the instruction.\n"
    "Examples:\n"
    "La même femme dans une bibliothèque -> Replace the entire background with a library full of bookshelves. The same woman is now inside the library.\n"
    "他穿着西装在机场 -> Replace the entire background with an airport terminal. The man now wears a suit.\n"
    "Sur un plateau de télévision -> Replace the entire background with a television studio with cameras and spotlights.\n"
    "把头发换成金色 -> Change the hair to blonde. Leave everything else unchanged.\n"
    "Debout sous la pluie, avec un parapluie -> Replace the entire background with a rainy street, with rain falling. The person is standing and holding an umbrella.\n"
    "Avec un chapeau rouge -> Add a red hat to the person. Leave everything else unchanged.\n"
    "图1的人穿上图2的外套 -> The person in image 1 now wears the coat from image 2. Leave everything else unchanged."
)


async def edit_instruction(job: Job, text: str) -> str:
    """Rewrite a photo edit request as an explicit English instruction; "" when the writer cannot do it safely."""
    if len(text) > 400 or not catalog.installed("llm.writer"):
        return ""
    try:
        out = await complete(job, EDIT_SYSTEM, text, max_tokens=300, temperature=0.1, seed=1)
    except (JobFailed, RuntimeError):
        return ""
    out = " ".join(out.split())
    quoted = [next(g for g in m.groups() if g) for m in _QUOTED.finditer(text)]
    if not quoted:
        out = out.strip('"“”').strip()  # the writer sometimes wraps its answer, and image models draw quoted text
    if not out or len(out) > 3 * len(text) + 400 or any(q not in out for q in quoted) or _HAN.search(_QUOTED.sub("", out)):
        return ""
    return out


async def enhance(job: Job) -> dict:
    """"Polish" button: expand a short idea into a fuller prompt for the chosen module."""
    p = job.params
    text = str(p.get("text", "")).strip()[:500]
    if not text:
        raise JobFailed(tr("先写一句想法，再让写作助手润色"))
    target = p.get("target")
    job.update(10, tr("正在润色"))
    if target == "video":
        from_image = bool(p.get("fromImage"))
        camera = str(p.get("camera") or ("fixed" if from_image else "auto"))
        out = await video_prompt(job, text, from_image, camera=camera)
    else:
        lang = detect_language(text, lyrics=True)
        if lang == "zh":
            system = MUSIC_SYSTEM if target == "music" else IMAGE_SYSTEM
        else:
            system = f"{_POLISH['music' if target == 'music' else 'image']}{_POLISH_LANGUAGE[lang]} Output only the description."
        out = await _complete_in(job, lang, system, text, max_tokens=300, temperature=0.7)
    out = out.strip().strip("“”\"").strip()
    # The model sometimes repeats the user's line after its answer.
    if out.endswith(text) and len(out) > len(text) + 10:
        out = out[: -len(text)].rstrip()
    if not out:
        raise JobFailed(tr("润色失败，请重试"))
    return {"text": out}
