"""Tests for image module aspects, portrait style, and EXIF/HEIC source preparation."""
import asyncio
from pathlib import Path

import pillow_heif
import pytest
from PIL import Image

from localai_service import catalog, config, system
from localai_service.engines import image, sdcpp
from localai_service.jobs import Job


@pytest.fixture
def env_dirs(tmp_path, monkeypatch):
    data = tmp_path / "data"
    lib = data / "library"
    up = data / "uploads"
    models = tmp_path / "models"
    for d in (data, lib, up, models):
        d.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "LIBRARY_DIR", lib)
    monkeypatch.setattr(config, "UPLOADS_DIR", up)
    monkeypatch.setattr(config, "MODELS_DIR", models)
    return {"data": data, "library": lib, "uploads": up, "models": models}


def test_aspect_4_5_and_portrait_style():
    assert image.ASPECTS["4:5"] == (896, 1120)
    assert image.HD_ASPECTS["4:5"] == (1280, 1600)
    assert "写实人像" in image.STYLE_PROMPTS
    style = image.STYLE_PROMPTS["写实人像"].lower()
    assert "pores" in style
    assert "skin tone" in style
    assert "85mm" in style
    assert "natural light" in style
    assert "airbrushing" in style or "unretouched" in style
    prompt = image._prompt("一位微笑的女生", ["写实人像"])
    assert "一位微笑的女生" in prompt
    assert image.STYLE_PROMPTS["写实人像"] in prompt


def test_prepare_source_applies_exif_and_heic_and_alpha(env_dirs):
    # 1) Landscape stored pixels with EXIF orientation 6 -> portrait after transpose.
    src_jpg = env_dirs["uploads"] / "rotated.jpg"
    raw = Image.new("RGB", (1200, 800), (10, 20, 30))
    exif = Image.Exif()
    exif[274] = 6
    raw.save(src_jpg, format="JPEG", exif=exif.tobytes())
    dest = env_dirs["library"] / "out_jpg.png"
    w, h = image._prepare_source(src_jpg, dest)
    assert h > w  # portrait, not landscape
    assert w % 16 == 0 and h % 16 == 0
    with Image.open(dest) as out:
        assert out.size == (w, h)
        assert out.mode == "RGB"

    # 2) HEIC source works via uploads.open_image.
    pillow_heif.register_heif_opener()
    src_heic = env_dirs["uploads"] / "pic.heic"
    Image.new("RGB", (512, 640), (100, 150, 200)).save(src_heic, format="HEIF")
    dest_heic = env_dirs["library"] / "out_heic.png"
    hw, hh = image._prepare_source(src_heic, dest_heic)
    assert (hw, hh) == (512, 640)

    # 3) Transparent PNG composites onto white.
    src_rgba = env_dirs["uploads"] / "trans.png"
    rgba = Image.new("RGBA", (320, 320), (0, 0, 0, 0))
    rgba.save(src_rgba, format="PNG")
    dest_rgba = env_dirs["library"] / "out_rgba.png"
    image._prepare_source(src_rgba, dest_rgba)
    with Image.open(dest_rgba) as out:
        assert out.mode == "RGB"
        assert out.getpixel((10, 10)) == (255, 255, 255)


def test_image_generate_4_5_standard_and_hd(env_dirs, monkeypatch):
    model_file = env_dirs["models"] / "image" / "z" / "model.safetensors"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_bytes(b"stub")
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.z")
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    monkeypatch.setattr(catalog, "model_path", lambda mid: model_file)
    monkeypatch.setattr(catalog, "part", lambda mid, k: model_file)

    # MLX standard 4:5
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "mlx")
    cmds = []

    async def fake_run(self, cmd, **kwargs):
        cmds.append([str(c) for c in cmd])
        out = Path(cmd[cmd.index("--output") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (896, 1120), (120, 80, 60)).save(out)
        return ""

    monkeypatch.setattr(Job, "run", fake_run)
    job = Job(module="image", task="generate", params={"text": "街拍肖像", "aspect": "4:5", "styles": ["写实人像"]})
    res = asyncio.run(image.generate(job))
    assert (res["width"], res["height"]) == (896, 1120)
    assert cmds[0][cmds[0].index("--width") + 1] == "896"
    assert cmds[0][cmds[0].index("--height") + 1] == "1120"
    assert image.STYLE_PROMPTS["写实人像"] in cmds[0][cmds[0].index("--prompt") + 1]

    # sdcpp HD 4:5
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "sdcpp")
    sd_cmds = []

    async def fake_sdcpp(job, args, **kwargs):
        sd_cmds.append([str(a) for a in args])
        out = Path(args[args.index("-o") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGB", (1280, 1600), (80, 100, 120))
        im.putpixel((0, 0), (200, 200, 200))
        im.save(out)

    monkeypatch.setattr(sdcpp, "run", fake_sdcpp)
    job_hd = Job(module="image", task="generate", params={"text": "街拍肖像", "aspect": "4:5", "size": "hd"})
    res_hd = asyncio.run(image.generate(job_hd))
    assert (res_hd["width"], res_hd["height"]) == (1280, 1600)
    assert sd_cmds[0][sd_cmds[0].index("-W") + 1] == "1280"
    assert sd_cmds[0][sd_cmds[0].index("-H") + 1] == "1600"


def test_image_edit_uses_exif_oriented_source(env_dirs, monkeypatch):
    model_file = env_dirs["models"] / "image" / "klein" / "model.safetensors"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_bytes(b"stub")
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "mlx")
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.klein9b")
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    monkeypatch.setattr(catalog, "model_path", lambda mid: model_file)

    up_id = "fedcba9876543210"
    src_jpg = env_dirs["uploads"] / f"{up_id}.jpg"
    raw = Image.new("RGB", (1200, 800), (60, 90, 120))
    exif = Image.Exif()
    exif[274] = 6  # upright should be portrait 800x1200
    raw.save(src_jpg, format="JPEG", exif=exif.tobytes())

    cmds = []

    async def fake_run(self, cmd, **kwargs):
        cmds.append([str(c) for c in cmd])
        out = Path(cmd[cmd.index("--output") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (int(cmd[cmd.index("--width") + 1]), int(cmd[cmd.index("--height") + 1])), (50, 60, 70)).save(out)
        return ""

    monkeypatch.setattr(Job, "run", fake_run)
    job = Job(module="image", task="edit", params={"text": "换成暖色调", "source": {"upload": up_id}})
    res = asyncio.run(image.edit(job))
    assert res["height"] > res["width"]
    with Image.open(job.dir / "source.png") as prepared:
        assert prepared.size == (res["width"], res["height"])


@pytest.mark.parametrize("engine", ["mlx", "sdcpp"])
def test_qwen_edit_runs_on_sdcpp_everywhere(env_dirs, monkeypatch, engine):
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", engine)
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    for rel in catalog.QWEN_EDIT["parts"].values():
        path = config.MODELS_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    (env_dirs["uploads"] / ("a" * 16 + ".png")).parent.mkdir(exist_ok=True)
    Image.new("RGB", (900, 1210), "red").save(env_dirs["uploads"] / ("a" * 16 + ".png"))
    seen = []

    async def fake_run(job, args, **_):
        seen.append([str(a) for a in args])
        Image.effect_noise((64, 64), 80).save(args[args.index("-o") + 1])

    monkeypatch.setattr(sdcpp, "run", fake_run)
    job = Job(module="image", task="edit",
              params={"text": "in a cafe", "source": {"upload": "a" * 16}, "model": "image.qwenedit"})
    result = asyncio.run(image.edit(job))
    args = seen[0]
    assert result["model"] == "image.qwenedit" and result["width"] % 32 == 0 == result["height"] % 32
    assert args[args.index("--model-args") + 1] == "qwen_image_zero_cond_t=true"
    assert "<lora:Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16:1>" in args[args.index("-p") + 1]
    assert "--llm_vision" in args and args.count("-p") == 1
