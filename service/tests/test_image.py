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


def _make_upload(env_dirs, upload_id: str, size=(800, 600), color=(40, 80, 120), mode="RGB") -> dict:
    path = env_dirs["uploads"] / f"{upload_id}.png"
    Image.new(mode, size, color).save(path, format="PNG")
    return {"upload": upload_id}


def _make_library_image(env_dirs, job_id: str, filename="image.png", size=(1600, 1200), color=(90, 40, 20)) -> dict:
    d = env_dirs["library"] / job_id
    d.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(d / filename, format="PNG")
    return {"library": job_id, "file": filename}


@pytest.mark.parametrize("ref_count,expected_refs", [(0, 0), (1, 1), (3, 3), (5, 3)])
def test_flux3_edit_sdcpp_command_and_references(env_dirs, monkeypatch, ref_count, expected_refs):
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "sdcpp")
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.flux3")
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    parts = {
        "diffusion": env_dirs["models"] / "image/sdcpp/flux3/flux-3-image-klein-Q8_0.gguf",
        "vae": env_dirs["models"] / "image/sdcpp/vae-flux2/flux2-vae.safetensors",
        "llm": env_dirs["models"] / "image/sdcpp/flux3/Qwen3VL-4B-Instruct-Q4_K_M.gguf",
    }
    monkeypatch.setattr(catalog, "part", lambda mid, k: parts[k])

    # Source is non-multiple-of-16 portrait; references are oversized landscape & library items.
    src_ref = _make_upload(env_dirs, "1111111111111111", size=(650, 970))
    refs = []
    for i in range(ref_count):
        if i == 1:
            refs.append(_make_library_image(env_dirs, f"{i:012x}", size=(2400, 1800)))
        else:
            refs.append(_make_upload(env_dirs, f"{i + 2:016x}", size=(2000, 1500), mode="RGBA", color=(10, 20, 30, 128)))

    seen = []

    async def fake_sdcpp(job, args, **kwargs):
        seen.append(([str(a) for a in args], kwargs))
        out = Path(args[args.index("-o") + 1])
        Image.effect_noise((64, 64), 80).save(out)

    monkeypatch.setattr(sdcpp, "run", fake_sdcpp)
    params = {"text": "换上外套", "source": src_ref, "model": "image.flux3", "seed": 42}
    if ref_count:
        params["references"] = refs
    job = Job(module="image", task="edit", params=params)
    res = asyncio.run(image.edit(job))

    args, kwargs = seen[0]
    expected_ref_paths = [job.dir / "source.png", *(job.dir / f"ref-{i}.png" for i in range(1, expected_refs + 1))]
    expected_r_flags = [str(x) for p in expected_ref_paths for x in ("-r", p)]

    # Width/height come from source.png (650x970 -> 640x960, multiple of 16), never from landscape refs.
    assert (res["width"], res["height"]) == (640, 960)
    assert res["width"] % 16 == 0 and res["height"] % 16 == 0
    assert res["model"] == "image.flux3"
    assert args == [
        str(config.SDCPP_CLI), "--diffusion-fa",
        "--diffusion-model", str(parts["diffusion"]),
        "--vae", str(parts["vae"]),
        "--llm", str(parts["llm"]),
        *expected_r_flags,
        "--cfg-scale", "1.0",
        "--steps", "8",
        "--sampling-method", "euler",
        "--offload-to-cpu",
        "-W", "640", "-H", "960",
        "-s", "42",
        "-p", image.FLUX3_EDIT.replace("{text}", "换上外套"),
        "-o", str(job.dir / "image.png"),
    ]
    assert kwargs["steps"] == 8
    assert kwargs["expected"] == pytest.approx(20.0)

    # Check prepared reference PNGs exist up to 3, are RGB, and stay within 1024x1024 pixels.
    for i in range(1, expected_refs + 1):
        ref_file = job.dir / f"ref-{i}.png"
        assert ref_file.is_file()
        with Image.open(ref_file) as im:
            assert im.format == "PNG"
            assert im.mode == "RGB"
            assert im.width * im.height <= 1024 * 1024
            assert im.width % 16 == 0 and im.height % 16 == 0
    assert not (job.dir / f"ref-{expected_refs + 1}.png").exists()


@pytest.mark.parametrize("ref_count,expected_refs", [(0, 0), (1, 1), (3, 3), (4, 3)])
def test_flux3_edit_mlx_command_and_references(env_dirs, monkeypatch, ref_count, expected_refs):
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "mlx")
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.flux3")

    async def untranslated(job, text):
        return text

    async def no_rewrite(job, text):
        return ""

    monkeypatch.setattr(image.llm, "to_english", untranslated)
    monkeypatch.setattr(image.llm, "edit_instruction", no_rewrite)
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    flux3_dir = env_dirs["models"] / "image" / "mlx" / "flux3-klein-q4"
    transformer = flux3_dir / "transformer"
    transformer.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(catalog, "model_path", lambda mid: transformer)

    src_ref = _make_upload(env_dirs, "2222222222222222", size=(780, 520))
    refs = [_make_upload(env_dirs, f"{i + 10:016x}", size=(1800, 1800)) for i in range(ref_count)]

    seen_mflux = []

    async def fake_run_mflux(job, cmd, steps, expected):
        seen_mflux.append(([str(c) for c in cmd], steps, expected))
        out = Path(cmd[cmd.index("--output") + 1])
        Image.new("RGB", (64, 64), (10, 20, 30)).save(out)

    monkeypatch.setattr(image, "_run_mflux", fake_run_mflux)
    params = {"text": "穿上第2张图的外套", "source": src_ref, "model": "image.flux3", "seed": 77}
    if ref_count:
        params["references"] = refs
    job = Job(module="image", task="edit", params=params)
    res = asyncio.run(image.edit(job))

    cmd, steps, expected = seen_mflux[0]
    expected_paths = [str(job.dir / "source.png"), *(str(job.dir / f"ref-{i}.png") for i in range(1, expected_refs + 1))]
    assert (res["width"], res["height"]) == (768, 512)
    assert cmd == [
        *[str(c) for c in config.engine_cmd("mflux-generate-flux3-edit")],
        "--model", str(flux3_dir),
        "--image-paths", *expected_paths,
        "--prompt", image.FLUX3_EDIT.replace("{text}", "穿上第2张图的外套"),
        "--width", "768",
        "--height", "512",
        "--steps", "8",
        "--seed", "77",
        "--low-ram",
        "--compute-precision", "float16",
        "--output", str(job.dir / "image.png"),
    ]
    assert steps == 8
    assert expected == pytest.approx(150.0)
    assert not (job.dir / "ref-4.png").exists()


def test_other_edit_models_unchanged_and_ignore_references(env_dirs, monkeypatch):
    src_ref = _make_upload(env_dirs, "3333333333333333", size=(640, 640))
    # Deliberately invalid reference id: non-FLUX 3 models must ignore references without resolving them.
    bad_refs = [{"upload": "0000000000000000"}]
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "installed", lambda mid: True)

    # 1) klein9b on MLX
    klein_dir = env_dirs["models"] / "image" / "mlx" / "flux2-klein-9b-q4"
    klein_transformer = klein_dir / "transformer"
    klein_transformer.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "mlx")
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.klein9b")
    monkeypatch.setattr(catalog, "model_path", lambda mid: klein_transformer)
    mflux_calls = []

    async def fake_mflux(job, cmd, steps, expected):
        mflux_calls.append(([str(c) for c in cmd], steps, expected))
        Image.new("RGB", (64, 64), (1, 2, 3)).save(cmd[cmd.index("--output") + 1])

    monkeypatch.setattr(image, "_run_mflux", fake_mflux)
    job_k9_mlx = Job(module="image", task="edit",
                     params={"text": "warm light", "source": src_ref, "model": "image.klein9b",
                             "seed": 9, "references": bad_refs})
    asyncio.run(image.edit(job_k9_mlx))
    cmd, steps, expected = mflux_calls[0]
    assert cmd == [
        *[str(c) for c in config.engine_cmd("mflux-generate-flux2-edit")],
        "--image-paths", str(job_k9_mlx.dir / "source.png"),
        "--model", str(klein_dir),
        "--base-model", "flux2-klein-9b",
        "--steps", "4",
        "--prompt", "warm light",
        "--width", "640", "--height", "640",
        "--seed", "9", "--low-ram",
        "--output", str(job_k9_mlx.dir / "image.png"),
    ]
    assert steps == 4 and expected == pytest.approx(40.0)
    assert not (job_k9_mlx.dir / "ref-1.png").exists()

    # 2) klein4b on sdcpp
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "sdcpp")
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.klein4b")
    k4_parts = {
        "diffusion": env_dirs["models"] / "k4-diff.gguf",
        "vae": env_dirs["models"] / "k4-vae.safetensors",
        "llm": env_dirs["models"] / "k4-llm.gguf",
    }
    monkeypatch.setattr(catalog, "part", lambda mid, k: k4_parts[k])
    sd_calls = []

    async def fake_sd(job, args, **kwargs):
        sd_calls.append(([str(a) for a in args], kwargs))
        Image.effect_noise((64, 64), 80).save(args[args.index("-o") + 1])

    monkeypatch.setattr(sdcpp, "run", fake_sd)
    job_k4_sd = Job(module="image", task="edit",
                    params={"text": "snowy", "source": src_ref, "model": "image.klein4b",
                            "seed": 11, "references": bad_refs})
    asyncio.run(image.edit(job_k4_sd))
    args, kwargs = sd_calls[0]
    assert args == [
        str(config.SDCPP_CLI), "--diffusion-fa",
        "--diffusion-model", str(k4_parts["diffusion"]),
        "--vae", str(k4_parts["vae"]),
        "--llm", str(k4_parts["llm"]),
        "-p", "snowy",
        "-r", str(job_k4_sd.dir / "source.png"),
        "--cfg-scale", "1.0", "--steps", "4",
        "--sampling-method", "euler",
        "-W", "640", "-H", "640",
        "-s", "11", "-o", str(job_k4_sd.dir / "image.png"),
    ]
    assert kwargs["steps"] == 4 and kwargs["expected"] == pytest.approx(30.0)
    assert not (job_k4_sd.dir / "ref-1.png").exists()

    # 3) qwenedit ignores references and keeps exact command
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.qwenedit")
    q_parts = {
        "diffusion": env_dirs["models"] / "q-diff.gguf",
        "vae": env_dirs["models"] / "q-vae.safetensors",
        "llm": env_dirs["models"] / "q-llm.gguf",
        "vision": env_dirs["models"] / "q-vis.gguf",
        "lora": env_dirs["models"] / "lora/q-lora.safetensors",
    }
    monkeypatch.setattr(catalog, "part", lambda mid, k: q_parts[k])
    job_q = Job(module="image", task="edit",
                params={"text": "neon", "source": src_ref, "model": "image.qwenedit",
                        "seed": 13, "references": bad_refs})
    asyncio.run(image.edit(job_q))
    q_args, q_kwargs = sd_calls[1]
    assert q_args == [
        str(config.SDCPP_CLI), "--diffusion-fa",
        "--diffusion-model", str(q_parts["diffusion"]),
        "--vae", str(q_parts["vae"]),
        "--llm", str(q_parts["llm"]),
        "--llm_vision", str(q_parts["vision"]),
        "--flow-shift", "3",
        "--model-args", "qwen_image_zero_cond_t=true",
        "--offload-to-cpu",
        "--lora-model-dir", str(q_parts["lora"].parent),
        "-p", "neon<lora:q-lora:1>",
        "-r", str(job_q.dir / "source.png"),
        "--cfg-scale", "1.0", "--steps", "4",
        "--sampling-method", "euler",
        "-W", "640", "-H", "640",
        "-s", "13", "-o", str(job_q.dir / "image.png"),
    ]
    assert q_kwargs["steps"] == 4 and q_kwargs["expected"] == pytest.approx(60.0)
    assert not (job_q.dir / "ref-1.png").exists()


def test_flux3_edit_hd_keeps_references_within_1mp_and_retries_blank(env_dirs, monkeypatch):
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "sdcpp")
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "task_model", lambda task, req, mem: "image.flux3")
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    monkeypatch.setattr(catalog, "part", lambda mid, k: env_dirs["models"] / f"flux3-{k}.gguf")

    src_ref = _make_upload(env_dirs, "4444444444444444", size=(2000, 2000))
    ref1 = _make_upload(env_dirs, "5555555555555555", size=(2000, 2000))

    calls = []

    async def fake_sd(job, args, **kwargs):
        calls.append(([str(a) for a in args], kwargs))
        out = Path(args[args.index("-o") + 1])
        if len(calls) == 1:
            Image.new("RGB", (64, 64), (255, 255, 255)).save(out)  # blank -> triggers retry
        else:
            Image.effect_noise((64, 64), 80).save(out)

    monkeypatch.setattr(sdcpp, "run", fake_sd)
    job = Job(module="image", task="edit",
              params={"text": "高清重绘", "source": src_ref, "references": [ref1],
                      "model": "image.flux3", "size": "hd", "seed": 123})
    res = asyncio.run(image.edit(job))

    assert (res["width"], res["height"]) == (1440, 1440)
    with Image.open(job.dir / "ref-1.png") as im:
        assert im.size == (1024, 1024)
    assert len(calls) == 2
    first_args, first_kw = calls[0]
    retry_args, retry_kw = calls[1]
    assert "--vae-tiling" in first_args and first_kw["steps"] == 8
    assert first_kw["expected"] == pytest.approx(20.0 * image.HD_TIME)
    assert "--diffusion-fa" not in retry_args and "--attn-scale" in retry_args
    assert retry_args.count("-r") == 2 and retry_kw["steps"] == 8


def test_french_prompts_are_translated_for_klein(monkeypatch):
    from localai_service.engines import llm

    answers = []

    async def fake_complete(job, system, user, **kwargs):
        answers.append(user)
        return reply

    monkeypatch.setattr(llm, "complete", fake_complete)
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    run = lambda text: asyncio.run(llm.french_to_english(None, text))
    reply = "a cat on a roof"
    assert run("un chat sur un toit") == "a cat on a roof"
    assert run("a cat on a roof") == "a cat on a roof" and run("屋顶上的猫") == "屋顶上的猫"
    assert len(answers) == 1
    poster = "Affiche avec le titre « NUIT D'ABIDJAN » et une ville"
    reply = 'Poster with the title "ABIDJAN NIGHT" and a city'
    assert run(poster) == poster
    reply = 'Poster with the title "NUIT D\'ABIDJAN" and a city'
    assert run(poster) == reply
    monkeypatch.setattr(catalog, "installed", lambda mid: False)
    assert run(poster) == poster


def test_flux3_edit_translates_french_and_asks_for_a_visible_change(env_dirs, monkeypatch):
    """A bare French scene ("la même femme dans un marché") used to return the photo untouched."""
    seen = []
    async def translate(job, text):
        seen.append(text)
        return "The same woman in a market."
    async def capture(job, cmd, out, **_):
        seen.append(str(cmd[cmd.index("-p") + 1]))
        out.write_bytes(b"x")
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "sdcpp")
    monkeypatch.setattr(catalog, "task_model", lambda *a: "image.flux3")
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    monkeypatch.setattr(catalog, "part", lambda mid, k: env_dirs["models"] / k)
    monkeypatch.setattr(image.uploads, "resolve", lambda ref: ref)
    monkeypatch.setattr(image, "_prepare_source", lambda *a, **k: (720, 1280))
    rewritten = [""]
    async def rewrite(job, text):
        return rewritten[0]
    monkeypatch.setattr(image.llm, "edit_instruction", rewrite)
    monkeypatch.setattr(image.llm, "to_english", translate)
    monkeypatch.setattr(image, "_run_sdcpp_checked", capture)
    asyncio.run(image.edit(Job(module="image", task="edit", params={"text": "La même femme dans un marché", "source": "x"})))
    assert seen[0] == "La même femme dans un marché"  # no writer: translated and wrapped
    assert "shows this: The same woman in a market. The new picture must look clearly different" in seen[1]
    rewritten[0] = "Replace the entire background with a market."
    asyncio.run(image.edit(Job(module="image", task="edit", params={"text": "La même femme dans un marché", "source": "x"})))
    assert seen[-1] == "Replace the entire background with a market. Keep the person's face, hair and identity exactly the same."
    rewritten[0] = "Make the woman look older. Leave everything else unchanged."
    asyncio.run(image.edit(Job(module="image", task="edit", params={"text": "Rends-la plus âgée", "source": "x"})))
    assert seen[-1] == rewritten[0]
