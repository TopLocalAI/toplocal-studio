"""Tests for LLM language detection, multilingual lyrics generation, and camera-aware video prompts."""
import asyncio

import pytest

from localai_service import catalog, config
from localai_service.engines import llm
from localai_service.jobs import Job


@pytest.fixture
def env_dirs(tmp_path, monkeypatch):
    data = tmp_path / "data"
    lib = data / "library"
    models = tmp_path / "models"
    for d in (data, lib, models):
        d.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "LIBRARY_DIR", lib)
    monkeypatch.setattr(config, "MODELS_DIR", models)
    model_file = models / "llm" / "writer.gguf"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_bytes(b"stub")
    monkeypatch.setattr(catalog, "model_path", lambda mid: model_file)
    return {"data": data, "library": lib, "models": models}


@pytest.mark.parametrize(
    "text, expected",
    [
        ("写一首关于夏夜海风的情歌", "zh"),
        ("写一首法语浪漫情歌", "fr"),
        ("A French pop ballad about Paris", "fr"),
        ("Chanson douce en français", "fr"),
        ("Une chanson douce dans la nuit avec mon amour", "fr"),
        ("Sous la pluie à Paris, je rêve d'été", "fr"),
        ("Cœur brisé", "fr"),
        ("Changez sa robe en une robe rouge", "fr"),
        ("A quiet night driving down the highway", "en"),
        ("La la la, dancing in the summer rain", "en"),
        ("Coffee at a small café in London tonight", "en"),
    ],
)
def test_detect_language(text, expected):
    assert llm.detect_language(text) == expected


def test_write_lyrics_languages_and_backward_compat(env_dirs, monkeypatch):
    seen_prompts = []

    async def fake_run(self, cmd, **kwargs):
        prompt = cmd[cmd.index("-p") + 1]
        seen_prompts.append(prompt)
        if "français naturel" in prompt:
            return "[Verse]\nSous la pluie douce de Paris\nJe marche seul dans la nuit\n\n[Chorus]\nMon cœur bat encore pour toi"
        if "Write the lyrics entirely in English" in prompt:
            return "[Verse]\nWalking down the quiet street tonight\n\n[Chorus]\nHolding onto morning light"
        return "[Verse]\n海风吹过夏夜的街 hello\n月光洒在你的肩\n\n[Chorus]\n一起看星光闪烁"

    monkeypatch.setattr(Job, "run", fake_run)
    job = Job(module="music", task="generate", params={})

    # Auto French from Chinese request mentioning 法语
    fr_lyrics = asyncio.run(llm.write_lyrics(job, "写一首法语情歌", ["流行"], 42))
    assert "Sous la pluie" in fr_lyrics
    assert "français naturel" in seen_prompts[-1]
    assert "9" in seen_prompts[-1]

    # Explicit language override ("fr" on English description)
    fr_override = asyncio.run(llm.write_lyrics(job, "rainy night in town", [], 42, language="fr"))
    assert "Mon cœur" in fr_override
    assert "français naturel" in seen_prompts[-1]

    # Explicit English
    en_lyrics = asyncio.run(llm.write_lyrics(job, "夏夜公路", [], 42, language="en"))
    assert "Walking down" in en_lyrics
    assert "Write the lyrics entirely in English" in seen_prompts[-1]

    # Auto Chinese (4-arg backward compatible call); stray Latin words removed from lyric lines, tags preserved
    zh_lyrics = asyncio.run(llm.write_lyrics(job, "夏夜海风", ["华语流行"], 42))
    assert "[Verse]" in zh_lyrics
    assert "hello" not in zh_lyrics
    assert "中文歌词每行不超过 14 个字" in llm.LYRICS_SYSTEM


def test_video_prompt_camera_and_enhance(env_dirs, monkeypatch):
    seen = []

    async def fake_run(self, cmd, **kwargs):
        seen.append(cmd[cmd.index("-p") + 1])
        return "A woman in a warm cafe smiles gently and says 'Bonjour' while steam rises softly from her cup."

    monkeypatch.setattr(Job, "run", fake_run)
    job = Job(module="video", task="generate", params={})

    # auto keeps camera movement instruction and verbatim dialogue rule
    asyncio.run(llm.video_prompt(job, '她说"你好"', False, camera="auto"))
    assert "the camera movement" in seen[-1]
    assert "Do not describe any camera movement" not in seen[-1]
    assert "verbatim in their original language" in seen[-1]

    # non-auto forbids camera movement
    for cam in ("fixed", "subtle", "push-in", "pull-out"):
        asyncio.run(llm.video_prompt(job, '她说"你好"', True, "a portrait", camera=cam))
        assert "Do not describe any camera movement" in seen[-1]
        assert "the camera movement" not in seen[-1]
        assert "verbatim in their original language" in seen[-1]

    # an uploaded photo has no description: the writer must not invent looks, place or medium
    asyncio.run(llm.video_prompt(job, '她说"你好"', True, camera="fixed"))
    assert "a picture you cannot see" in seen[-1] and "Do not mention the camera" in seen[-1]
    assert "painting or illustration" not in seen[-1] and "quoted dialogue verbatim" in seen[-1]

    # enhance forwards camera, and defaults sensibly when omitted
    seen.clear()
    j1 = Job(module="shared", task="enhance", params={"target": "video", "text": "smile", "fromImage": True, "camera": "push-in"})
    asyncio.run(llm.enhance(j1))
    assert "Do not mention the camera" in seen[-1]

    j2 = Job(module="shared", task="enhance", params={"target": "video", "text": "ocean waves", "fromImage": False})
    asyncio.run(llm.enhance(j2))
    assert "the camera movement" in seen[-1]

    j3 = Job(module="shared", task="enhance", params={"target": "video", "text": "smile", "fromImage": True})
    asyncio.run(llm.enhance(j3))
    assert "Do not mention the camera" in seen[-1]


def test_polish_keeps_the_users_language(env_dirs, monkeypatch):
    from localai_service.engines import llm
    from localai_service.jobs import Job

    calls = []
    answers = ["Un marché avec des 摊位 en bois sous la pluie", "Un marché avec des 摊位 en bois sous la pluie"]

    async def fake(job, system, user, **kwargs):
        calls.append(system)
        return answers[min(len(calls), len(answers)) - 1]

    monkeypatch.setattr(llm, "complete", fake)
    for target in ("image", "music"):
        calls.clear()
        out = asyncio.run(llm.enhance(Job(module="shared", task="enhance", params={"target": target, "text": "un marché sous la pluie à Abidjan"})))
        assert out["text"] == "Un marché avec des en bois sous la pluie"
        assert len(calls) == 2 and all("French only" in c for c in calls)

    calls.clear()
    out = asyncio.run(llm.enhance(Job(module="shared", task="enhance", params={"target": "image", "text": "雨中的市场"})))
    assert calls == [llm.IMAGE_SYSTEM] and "摊位" in out["text"]


def test_to_english_covers_chinese_but_the_french_helper_does_not(env_dirs, monkeypatch):
    from localai_service.engines import llm
    from localai_service.jobs import Job

    systems = []

    async def fake(job, system, user, **kwargs):
        systems.append(system)
        return 'A sign reading "山海书店" in a night market'

    monkeypatch.setattr(llm, "complete", fake)
    monkeypatch.setattr(llm.catalog, "installed", lambda mid: True)
    job, zh = Job(module="image", task="edit", params={}), "夜市里的招牌写着“山海书店”"
    assert asyncio.run(llm.french_to_english(job, zh)) == zh and not systems
    assert asyncio.run(llm.to_english(job, zh)).startswith("A sign") and "from Chinese to English" in systems[0]
    assert asyncio.run(llm.to_english(job, "a night market")) == "a night market" and len(systems) == 1


def test_edit_instruction_falls_back_when_the_answer_is_unsafe(env_dirs, monkeypatch):
    from localai_service.engines import llm
    from localai_service.jobs import Job

    answer = ['Change the sign to "山海书店". Leave everything else unchanged.']

    async def fake(job, system, user, **kwargs):
        return answer[0]

    monkeypatch.setattr(llm, "complete", fake)
    monkeypatch.setattr(llm.catalog, "installed", lambda mid: True)
    job, zh = Job(module="image", task="edit", params={}), "招牌改成“山海书店”"
    ask = lambda text: asyncio.run(llm.edit_instruction(job, text))
    assert ask(zh) == answer[0]
    answer[0] = "Change the sign."  # lost the quoted words
    assert ask(zh) == ""
    answer[0] = "Replace the background with a 夜市"  # Chinese left over
    assert ask("夜市") == ""
    answer[0] = "Replace the entire background with a night market."
    assert ask("夜市") == answer[0] and ask("x" * 401) == ""
    monkeypatch.setattr(llm.catalog, "installed", lambda mid: False)
    assert ask("夜市") == ""


def test_translation_drops_wrapping_quotes_but_keeps_real_ones(env_dirs, monkeypatch):
    answers = []

    async def fake_complete(job, system, user, **kwargs):
        return answers.pop(0)

    monkeypatch.setattr(llm, "complete", fake_complete)
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    job = Job(module="image", task="edit", params={})
    answers.append('"Change her dress into a red dress"')
    assert asyncio.run(llm.french_to_english(job, "Changez sa robe en une robe rouge")) == "Change her dress into a red dress"
    answers.append('A poster with the title "NUIT D\'ABIDJAN"')
    assert asyncio.run(llm.french_to_english(job, "Une affiche avec le titre « NUIT D'ABIDJAN »")).endswith('"NUIT D\'ABIDJAN"')
