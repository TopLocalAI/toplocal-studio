"""Tests for video sizing, EXIF/HEIC image handling, first-frame composition, camera prompts, and ffmpeg cropping."""
import asyncio
import math
import shutil
import subprocess
from pathlib import Path

import pillow_heif
import pytest
from PIL import Image

from localai_service import catalog, config, system, uploads
from localai_service.engines import llm, media, sdcpp, video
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


# Four distinct corner colors for 1080x1920 upright orientation tests.
CORNERS = {
    "tl": (255, 0, 0),    # red
    "tr": (0, 255, 0),    # green
    "bl": (0, 0, 255),    # blue
    "br": (255, 255, 0),  # yellow
}

# Inverse transform from upright -> raw stored pixels for EXIF orientation 1..8.
EXIF_INVERSE = {
    1: lambda im: im,
    2: lambda im: im.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
    3: lambda im: im.transpose(Image.Transpose.ROTATE_180),
    4: lambda im: im.transpose(Image.Transpose.FLIP_TOP_BOTTOM),
    5: lambda im: im.transpose(Image.Transpose.TRANSPOSE),
    6: lambda im: im.transpose(Image.Transpose.ROTATE_90),
    7: lambda im: im.transpose(Image.Transpose.TRANSVERSE),
    8: lambda im: im.transpose(Image.Transpose.ROTATE_270),
}


def _make_marked_portrait(w: int = 1080, h: int = 1920, patch: int = 160) -> Image.Image:
    im = Image.new("RGB", (w, h), (40, 40, 40))
    for (x0, y0), color in [
        ((0, 0), CORNERS["tl"]),
        ((w - patch, 0), CORNERS["tr"]),
        ((0, h - patch), CORNERS["bl"]),
        ((w - patch, h - patch), CORNERS["br"]),
    ]:
        im.paste(Image.new("RGB", (patch, patch), color), (x0, y0))
    return im


def _color_close(actual: tuple[int, int, int], expected: tuple[int, int, int], tol: int = 35) -> bool:
    return all(abs(a - e) <= tol for a, e in zip(actual, expected))


def _save_with_orientation(im: Image.Image, path: Path, orientation: int, fmt: str = "JPEG") -> None:
    raw = EXIF_INVERSE[orientation](im)
    exif = Image.Exif()
    exif[274] = orientation
    kwargs = {"quality": 95} if fmt == "JPEG" else {}
    raw.save(path, format=fmt, exif=exif.tobytes(), **kwargs)


@pytest.mark.parametrize("orientation", list(range(1, 9)))
def test_exif_orientations_1_to_8_open_normalize_and_contain(env_dirs, orientation):
    src = env_dirs["uploads"] / f"portrait_{orientation}.jpg"
    _save_with_orientation(_make_marked_portrait(), src, orientation)
    before_bytes = src.read_bytes()

    # 1) open_image always produces upright 1080x1920 with corners in the right places.
    im = uploads.open_image(src)
    assert im.size == (1080, 1920)
    assert im.mode == "RGB"
    assert _color_close(im.getpixel((40, 40)), CORNERS["tl"])
    assert _color_close(im.getpixel((1040, 40)), CORNERS["tr"])
    assert _color_close(im.getpixel((40, 1880)), CORNERS["bl"])
    assert _color_close(im.getpixel((1040, 1880)), CORNERS["br"])

    # 2) contain into 480p source AND 16:9 keeps all four corners in the right positions with <1% ratio error.
    for aspect in ("source", "16:9"):
        ew, eh, ow, oh = video.plan(aspect, im.width / im.height, "480p")
        first, poster = video.compose_first_frame(im, ew, eh, ow, oh, fit="contain")
        assert first.size == (ew, eh)
        assert poster.size == (ow, oh)

        scale = min(ow / im.width, oh / im.height)
        fw = max(1, min(ow, round(im.width * scale)))
        fh = max(1, min(oh, round(im.height * scale)))
        assert abs((fw / fh) - (1080 / 1920)) / (1080 / 1920) < 0.01

        px, py = (ow - fw) // 2, (oh - fh) // 2
        inset = max(4, min(fw, fh) // 20)
        assert _color_close(poster.getpixel((px + inset, py + inset)), CORNERS["tl"])
        assert _color_close(poster.getpixel((px + fw - 1 - inset, py + inset)), CORNERS["tr"])
        assert _color_close(poster.getpixel((px + inset, py + fh - 1 - inset)), CORNERS["bl"])
        assert _color_close(poster.getpixel((px + fw - 1 - inset, py + fh - 1 - inset)), CORNERS["br"])
    im.close()

    # 3) normalize_image leaves orientation=1 bytes untouched; rewrites 2..8 in place as upright JPEG.
    out_path, w, h = uploads.normalize_image(src)
    assert out_path == src
    assert (w, h) == (1080, 1920)
    if orientation == 1:
        assert src.read_bytes() == before_bytes
    else:
        with Image.open(src) as raw:
            assert raw.format == "JPEG"
            assert raw.size == (1080, 1920)
            assert raw.getexif().get(274, 1) == 1
            assert _color_close(raw.getpixel((40, 40)), CORNERS["tl"])
            assert _color_close(raw.getpixel((1040, 40)), CORNERS["tr"])
            assert _color_close(raw.getpixel((40, 1880)), CORNERS["bl"])
            assert _color_close(raw.getpixel((1040, 1880)), CORNERS["br"])


def test_heic_open_and_normalize_and_transparency_and_corrupt(env_dirs):
    pillow_heif.register_heif_opener()
    heic = env_dirs["uploads"] / "photo.heic"
    marked = _make_marked_portrait(360, 640, patch=60)
    marked.save(heic, format="HEIF")

    im = uploads.open_image(heic)
    assert im.size == (360, 640)
    assert im.mode == "RGB"
    assert _color_close(im.getpixel((20, 20)), CORNERS["tl"])
    assert _color_close(im.getpixel((340, 620)), CORNERS["br"])
    im.close()

    jpg_path, w, h = uploads.normalize_image(heic)
    assert jpg_path == heic.with_suffix(".jpg")
    assert jpg_path.exists()
    assert not heic.exists()
    assert (w, h) == (360, 640)
    with Image.open(jpg_path) as reopened:
        assert reopened.format == "JPEG"
        assert reopened.size == (360, 640)

    # Transparent PNG composites onto white background in open_image; normal PNG bytes untouched by normalize.
    rgba_path = env_dirs["uploads"] / "alpha.png"
    rgba = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    rgba.paste((255, 0, 0, 255), (0, 0, 32, 32))
    rgba.save(rgba_path, format="PNG")
    before = rgba_path.read_bytes()
    norm_p, nw, nh = uploads.normalize_image(rgba_path)
    assert (norm_p, nw, nh) == (rgba_path, 64, 64)
    assert rgba_path.read_bytes() == before
    flat = uploads.open_image(rgba_path)
    assert flat.mode == "RGB"
    assert flat.getpixel((10, 10)) == (255, 0, 0)
    assert flat.getpixel((50, 50)) == (255, 255, 255)
    flat.close()

    # Corrupted image raises in both open_image and normalize_image.
    bad = env_dirs["uploads"] / "broken.jpg"
    bad.write_bytes(b"not-a-valid-image-file")
    with pytest.raises(Exception):
        uploads.open_image(bad)
    with pytest.raises(Exception):
        uploads.normalize_image(bad)

    # PNG with EXIF orientation != 1 stays PNG and becomes upright.
    rot_png = env_dirs["uploads"] / "rot.png"
    _save_with_orientation(_make_marked_portrait(120, 240, patch=30), rot_png, 6, fmt="PNG")
    norm_png, pw, ph = uploads.normalize_image(rot_png)
    assert norm_png == rot_png
    assert (pw, ph) == (120, 240)
    with Image.open(rot_png) as raw_png:
        assert raw_png.format == "PNG"
        assert raw_png.size == (120, 240)
        assert raw_png.getexif().get(274, 1) == 1
        assert _color_close(raw_png.getpixel((10, 10)), CORNERS["tl"])


def test_plan_all_aspects_and_resolutions():
    expected_engine = {
        "480p": {"9:16": (448, 832), "16:9": (832, 448), "1:1": (640, 640), "4:5": (576, 704)},
        "720p": {"9:16": (704, 1280), "16:9": (1280, 704), "1:1": (960, 960), "4:5": (832, 1024)},
    }
    for res, table in expected_engine.items():
        for aspect, (exp_w, exp_h) in table.items():
            ew, eh, ow, oh = video.plan(aspect, None, res)
            assert (ew, eh) == (exp_w, exp_h)
            assert ew % 64 == 0 and eh % 64 == 0
            assert ow <= ew and oh <= eh
            assert ow % 2 == 0 and oh % 2 == 0
            target = video.ASPECT_RATIOS[aspect]
            assert abs((ow / oh) - target) / target < 0.01

    # "source" without ratio falls back to 16:9.
    for res in ("480p", "720p"):
        assert video.plan("source", None, res) == video.plan("16:9", None, res)

    # "source" across wide range of ratios (including beyond clamp bounds 0.4..2.5).
    for res in ("480p", "720p"):
        for r in (0.2, 0.4, 0.5, 9 / 16, 2 / 3, 3 / 4, 4 / 5, 1.0, 4 / 3, 3 / 2, 16 / 9, 2.0, 2.5, 4.0):
            ew, eh, ow, oh = video.plan("source", r, res)
            assert ew % 64 == 0 and eh % 64 == 0
            assert ow <= ew and oh <= eh
            assert ow % 2 == 0 and oh % 2 == 0
            clamped = max(0.4, min(2.5, r))
            assert abs((ow / oh) - clamped) / clamped < 0.01


def test_compose_first_frame_cover_and_blurred_edges():
    src = _make_marked_portrait(600, 1200, patch=100)
    ew, eh, ow, oh = video.plan("16:9", None, "480p")  # 832x448 -> 796x448
    first_cover, poster_cover = video.compose_first_frame(src, ew, eh, ow, oh, fit="cover")
    assert first_cover.size == (ew, eh)
    assert poster_cover.size == (ow, oh)
    # Edge strip outside out box (x=0..17) should be filled from the image (not pure black/white).
    edge_px = first_cover.getpixel((5, eh // 2))
    assert edge_px != (0, 0, 0) and edge_px != (255, 255, 255)


def _setup_video_mocks(env_dirs, monkeypatch, engine: str):
    model_file = env_dirs["models"] / "video" / "ltx" / "model.safetensors"
    model_file.parent.mkdir(parents=True, exist_ok=True)
    model_file.write_bytes(b"stub")
    monkeypatch.setattr(config, "DIFFUSION_ENGINE", engine)
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setattr(catalog, "model_path", lambda mid: model_file)
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    monkeypatch.setattr(catalog, "part", lambda mid, k: model_file)

    async def fake_probe(path):
        return 5.0

    monkeypatch.setattr(media, "probe_duration", fake_probe)


def test_video_camera_and_enhance_combinations(env_dirs, monkeypatch):
    _setup_video_mocks(env_dirs, monkeypatch, "mlx")
    up_id = "0123456789abcdef"
    src_img = env_dirs["uploads"] / f"{up_id}.jpg"
    _make_marked_portrait(360, 640, patch=40).save(src_img, format="JPEG")

    llm_calls = []

    async def fake_video_prompt(job, idea, from_image, image_desc="", camera="auto"):
        llm_calls.append((idea, from_image, camera))
        return "A detailed expanded video description in English with smooth motion and warm lighting."

    monkeypatch.setattr(llm, "video_prompt", fake_video_prompt)

    async def run_case(params):
        captured = []

        async def fake_run(self, cmd, **kwargs):
            captured.append([str(c) for c in cmd])
            if "-o" in cmd:
                Path(cmd[cmd.index("-o") + 1]).write_bytes(b"video")
            elif "--output" in cmd:
                Path(cmd[cmd.index("--output") + 1]).write_bytes(b"video")
            elif str(cmd[0]) == str(config.FFMPEG):
                Path(cmd[-1]).write_bytes(b"cropped")
            return ""

        monkeypatch.setattr(Job, "run", fake_run)
        job = Job(module="video", task="generate", params=params)
        res = await video.generate(job)
        return res, captured

    # 1) All cameras x enhance True/False
    for cam in ("fixed", "subtle", "push-in", "pull-out", "auto"):
        for enhance in (True, False):
            res, _ = asyncio.run(run_case({"text": "cat smiles", "aspect": "1:1", "camera": cam, "enhance": enhance}))
            if cam == "auto":
                for k, v in video.CAMERA_PROMPTS.items():
                    if v:
                        assert v not in res["prompt"]
            else:
                assert res["prompt"].endswith(video.CAMERA_PROMPTS[cam])

    # 2) LLM failure fallback still appends camera instruction.
    async def failing_prompt(*args, **kwargs):
        raise RuntimeError("llm crashed")

    monkeypatch.setattr(llm, "video_prompt", failing_prompt)
    res, _ = asyncio.run(run_case({"text": "person waves", "aspect": "1:1", "camera": "fixed", "enhance": True}))
    assert res["prompt"].startswith("person waves")
    assert res["prompt"].endswith(video.CAMERA_PROMPTS["fixed"])

    # 3) Legacy request without aspect/fit/camera: with source -> source + contain + fixed; without -> 16:9 + auto.
    monkeypatch.setattr(llm, "video_prompt", fake_video_prompt)
    llm_calls.clear()
    res_img, _ = asyncio.run(run_case({"text": "smile gently", "source": {"upload": up_id}}))
    assert llm_calls[-1][2] == "fixed"
    assert res_img["prompt"].endswith(video.CAMERA_PROMPTS["fixed"])
    assert res_img["poster"] == "poster.png"
    assert res_img["width"] < res_img["height"]

    llm_calls.clear()
    res_t2v, _ = asyncio.run(run_case({"text": "ocean waves at sunset"}))
    assert llm_calls[-1][2] == "auto"
    assert res_t2v["poster"] is None
    assert (res_t2v["width"], res_t2v["height"]) == (796, 448)
    for k, v in video.CAMERA_PROMPTS.items():
        if v:
            assert v not in res_t2v["prompt"]


def test_video_mlx_and_sdcpp_commands(env_dirs, monkeypatch):
    # --- MLX path: out != engine triggers ffmpeg crop; out == engine skips ffmpeg ---
    _setup_video_mocks(env_dirs, monkeypatch, "mlx")
    mlx_cmds = []

    async def fake_mlx_run(self, cmd, **kwargs):
        mlx_cmds.append([str(c) for c in cmd])
        if "--output" in cmd:
            Path(cmd[cmd.index("--output") + 1]).write_bytes(b"raw-mp4")
        elif str(cmd[0]) == str(config.FFMPEG):
            Path(cmd[-1]).write_bytes(b"cropped-mp4")
        return ""

    monkeypatch.setattr(Job, "run", fake_mlx_run)
    job_crop = Job(module="video", task="generate", params={"text": "city rain", "aspect": "9:16", "enhance": False})
    res = asyncio.run(video.generate(job_crop))
    assert (res["width"], res["height"]) == (448, 796)
    assert len(mlx_cmds) == 2
    assert "--width" in mlx_cmds[0] and mlx_cmds[0][mlx_cmds[0].index("--width") + 1] == "448"
    assert "--height" in mlx_cmds[0] and mlx_cmds[0][mlx_cmds[0].index("--height") + 1] == "832"
    assert "-vf" in mlx_cmds[1] and mlx_cmds[1][mlx_cmds[1].index("-vf") + 1] == "crop=448:796"
    assert "-c:v" in mlx_cmds[1] and mlx_cmds[1][mlx_cmds[1].index("-c:v") + 1] == "libx264"
    assert "-crf" in mlx_cmds[1] and mlx_cmds[1][mlx_cmds[1].index("-crf") + 1] == "18"
    assert "-c:a" in mlx_cmds[1] and mlx_cmds[1][mlx_cmds[1].index("-c:a") + 1] == "copy"
    assert (job_crop.dir / "video.mp4").read_bytes() == b"cropped-mp4"

    mlx_cmds.clear()
    job_same = Job(module="video", task="generate", params={"text": "city rain", "aspect": "1:1", "enhance": False})
    res_same = asyncio.run(video.generate(job_same))
    assert (res_same["width"], res_same["height"]) == (640, 640)
    assert len(mlx_cmds) == 1  # no extra ffmpeg crop when out == engine

    # --- sdcpp path: crop merged into existing ffmpeg transcode ---
    _setup_video_mocks(env_dirs, monkeypatch, "sdcpp")
    sd_calls, ff_cmds = [], []

    async def fake_sdcpp_run(job, args, **kwargs):
        sd_calls.append([str(a) for a in args])
        Path(args[args.index("-o") + 1]).write_bytes(b"webm")

    async def fake_ff_run(self, cmd, **kwargs):
        ff_cmds.append([str(c) for c in cmd])
        Path(cmd[-1]).write_bytes(b"mp4")
        return ""

    monkeypatch.setattr(sdcpp, "run", fake_sdcpp_run)
    monkeypatch.setattr(Job, "run", fake_ff_run)
    job_sd = Job(module="video", task="generate", params={"text": "forest wind", "aspect": "16:9", "enhance": False})
    res_sd = asyncio.run(video.generate(job_sd))
    assert (res_sd["width"], res_sd["height"]) == (796, 448)
    assert sd_calls[0][sd_calls[0].index("-W") + 1] == "832"
    assert sd_calls[0][sd_calls[0].index("-H") + 1] == "448"
    assert len(ff_cmds) == 1
    assert "-vf" in ff_cmds[0] and ff_cmds[0][ff_cmds[0].index("-vf") + 1] == "crop=796:448"

    sd_calls.clear()
    ff_cmds.clear()
    job_sd_sq = Job(module="video", task="generate", params={"text": "forest wind", "aspect": "1:1", "enhance": False})
    res_sd_sq = asyncio.run(video.generate(job_sd_sq))
    assert (res_sd_sq["width"], res_sd_sq["height"]) == (640, 640)
    assert "-vf" not in ff_cmds[0]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_real_ffmpeg_crop_preserves_size_and_audio(env_dirs):
    job = Job(module="video", task="generate", params={"text": "test"})
    job.dir.mkdir(parents=True, exist_ok=True)
    mp4 = job.dir / "video.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=448x832:rate=24:duration=1",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(mp4),
        ],
        check=True,
    )

    asyncio.run(media.crop_video(job, mp4, 448, 796))
    assert mp4.exists()
    assert not mp4.with_suffix(".crop.mp4").exists()

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,codec_name", "-of", "csv=p=0", str(mp4)],
        check=True, capture_output=True, text=True,
    )
    lines = [line.strip() for line in probe.stdout.splitlines() if line.strip()]
    assert any("video" in line and "448,796" in line for line in lines), lines
    assert any("audio" in line and "aac" in line for line in lines), lines


def test_video_end_frame_sdcpp_and_mlx_commands(env_dirs, monkeypatch):
    src_id = "1111111111111111"
    end_id = "2222222222222222"
    _make_marked_portrait(360, 640, patch=40).save(env_dirs["uploads"] / f"{src_id}.jpg", format="JPEG")
    Image.new("RGB", (800, 450), (30, 120, 200)).save(env_dirs["uploads"] / f"{end_id}.jpg", format="JPEG")

    # --- 1) sdcpp: without end (exact legacy command) vs with end (--end-img) ---
    _setup_video_mocks(env_dirs, monkeypatch, "sdcpp")
    sd_calls = []

    async def fake_sdcpp_run(job, args, **kwargs):
        sd_calls.append([str(a) for a in args])
        Path(args[args.index("-o") + 1]).write_bytes(b"webm")

    async def fake_ff_run(self, cmd, **kwargs):
        Path(cmd[-1]).write_bytes(b"mp4")
        return ""

    monkeypatch.setattr(sdcpp, "run", fake_sdcpp_run)
    monkeypatch.setattr(Job, "run", fake_ff_run)

    job_sd_no_end = Job(
        module="video", task="generate",
        params={"text": "gentle breeze", "source": {"upload": src_id}, "aspect": "1:1", "seed": 42, "enhance": False},
    )
    res_sd_no_end = asyncio.run(video.generate(job_sd_no_end))
    model_file = str(env_dirs["models"] / "video" / "ltx" / "model.safetensors")
    expected_sd_no_end = [
        *[str(a) for a in sdcpp.base_args()], "-M", "vid_gen",
        "--diffusion-model", model_file, "--llm", model_file, "--vae", model_file, "--audio-vae", model_file,
        "--cfg-scale", "1.0", "--steps", "8", "--sampling-method", "euler", "--sigmas", video.DISTILLED_SIGMAS,
        "--video-frames", "121", "--fps", "24", "--offload-to-cpu", "--vae-tiling", "--vae-tile-size", "384x384",
        "--temporal-tiling", "-p", video.apply_camera("gentle breeze", "fixed"),
        "-W", "640", "-H", "640", "-s", "42",
        "-o", str(job_sd_no_end.dir / "video.webm"),
        "-i", str(job_sd_no_end.dir / "first-frame.png"),
    ]
    assert sd_calls[-1] == expected_sd_no_end
    assert res_sd_no_end["model"] == "video.ltx25"
    assert res_sd_no_end["sound"] is True
    assert not (job_sd_no_end.dir / "last-frame.png").exists()
    assert video.END_FRAME_PROMPT not in res_sd_no_end["prompt"]

    job_sd_end = Job(
        module="video", task="generate",
        params={
            "text": "day turns to night",
            "source": {"upload": src_id},
            "end": {"upload": end_id},
            "aspect": "16:9",
            "fit": "cover",
            "seed": 42,
            "enhance": False,
        },
    )
    res_sd_end = asyncio.run(video.generate(job_sd_end))
    first_path = job_sd_end.dir / "first-frame.png"
    last_path = job_sd_end.dir / "last-frame.png"
    assert first_path.exists() and last_path.exists()
    with Image.open(first_path) as f_im, Image.open(last_path) as l_im:
        assert f_im.size == l_im.size == (832, 448)
    sd_cmd = sd_calls[-1]
    assert sd_cmd[sd_cmd.index("-i") + 1] == str(first_path)
    assert sd_cmd[sd_cmd.index("--end-img") + 1] == str(last_path)
    assert res_sd_end["prompt"].endswith(video.END_FRAME_PROMPT)

    # --- 2) MLX: without end (exact legacy command) vs with end (repeated --image PATH FRAME STRENGTH) ---
    _setup_video_mocks(env_dirs, monkeypatch, "mlx")
    mlx_calls = []

    async def fake_mlx_run(self, cmd, **kwargs):
        mlx_calls.append([str(c) for c in cmd])
        if "--output" in cmd:
            Path(cmd[cmd.index("--output") + 1]).write_bytes(b"raw-mp4")
        elif str(cmd[0]) == str(config.FFMPEG):
            Path(cmd[-1]).write_bytes(b"cropped-mp4")
        return ""

    monkeypatch.setattr(Job, "run", fake_mlx_run)

    job_mlx_no_end = Job(
        module="video", task="generate",
        params={"text": "gentle breeze", "source": {"upload": src_id}, "aspect": "1:1", "seed": 42, "enhance": False},
    )
    asyncio.run(video.generate(job_mlx_no_end))
    expected_mlx_no_end = [
        *[str(c) for c in config.engine_cmd("ltx-2-mlx")], "generate", "--distilled",
        "--model", str(Path(model_file).parent),
        "--prompt", video.apply_camera("gentle breeze", "fixed"),
        "--frames", "121", "--frame-rate", "24", "--seed", "42",
        "--output", str(job_mlx_no_end.dir / "video.mp4"),
        "--width", "640", "--height", "640",
        "--image", str(job_mlx_no_end.dir / "first-frame.png"),
        "--low-ram",
    ]
    assert mlx_calls[-1] == expected_mlx_no_end
    assert not (job_mlx_no_end.dir / "last-frame.png").exists()

    for seconds, last_idx in ((3, "72"), (5, "120"), (8, "192")):
        mlx_calls.clear()
        job_mlx_end = Job(
            module="video", task="generate",
            params={
                "text": "seamless morph",
                "source": {"upload": src_id},
                "end": {"upload": end_id},
                "seconds": seconds,
                "aspect": "1:1",
                "fit": "contain",
                "seed": 7,
                "enhance": False,
            },
        )
        asyncio.run(video.generate(job_mlx_end))
        cmd = mlx_calls[0]
        first_p = str(job_mlx_end.dir / "first-frame.png")
        last_p = str(job_mlx_end.dir / "last-frame.png")
        img_indices = [i for i, tok in enumerate(cmd) if tok == "--image"]
        assert len(img_indices) == 2
        assert cmd[img_indices[0] : img_indices[0] + 4] == ["--image", first_p, "0", "1.0"]
        assert cmd[img_indices[1] : img_indices[1] + 4] == ["--image", last_p, last_idx, "1.0"]
        with Image.open(first_p) as f_im, Image.open(last_p) as l_im:
            assert f_im.size == l_im.size == (640, 640)


def test_video_end_frame_camera_prompt_library_and_no_source(env_dirs, monkeypatch):
    _setup_video_mocks(env_dirs, monkeypatch, "mlx")
    src_id = "aaaaaaaaaaaaaaaa"
    _make_marked_portrait(360, 640, patch=40).save(env_dirs["uploads"] / f"{src_id}.jpg", format="JPEG")
    lib_id = "bbbbbbbbbbbb"
    lib_dir = env_dirs["library"] / lib_id
    lib_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (512, 512), (200, 80, 40)).save(lib_dir / "image.png", format="PNG")

    llm_cameras = []

    async def fake_video_prompt(job, idea, from_image, image_desc="", camera="auto"):
        llm_cameras.append(camera)
        return "A smooth visual transition unfolds with natural lighting and ambient sound."

    monkeypatch.setattr(llm, "video_prompt", fake_video_prompt)

    captured = []

    async def fake_run(self, cmd, **kwargs):
        captured.append([str(c) for c in cmd])
        if "--output" in cmd:
            Path(cmd[cmd.index("--output") + 1]).write_bytes(b"mp4")
        elif str(cmd[0]) == str(config.FFMPEG):
            Path(cmd[-1]).write_bytes(b"mp4")
        return ""

    monkeypatch.setattr(Job, "run", fake_run)

    # 1) With end (from library) and omitted camera -> defaults to auto, appends END_FRAME_PROMPT.
    job_default = Job(
        module="video", task="generate",
        params={"text": "morph softly", "source": {"upload": src_id}, "end": {"library": lib_id, "file": "image.png"}},
    )
    res_default = asyncio.run(video.generate(job_default))
    assert llm_cameras[-1] == "auto"
    assert video.CAMERA_PROMPTS["fixed"] not in res_default["prompt"]
    assert res_default["prompt"].endswith(video.END_FRAME_PROMPT)
    assert (job_default.dir / "last-frame.png").exists()

    # 2) With end and explicit camera="fixed" -> respects user choice AND still appends END_FRAME_PROMPT.
    job_explicit = Job(
        module="video", task="generate",
        params={
            "text": "loop smoothly",
            "source": {"upload": src_id},
            "end": {"upload": src_id},
            "camera": "fixed",
        },
    )
    res_explicit = asyncio.run(video.generate(job_explicit))
    assert llm_cameras[-1] == "fixed"
    assert video.CAMERA_PROMPTS["fixed"] in res_explicit["prompt"]
    assert res_explicit["prompt"].endswith(video.END_FRAME_PROMPT)

    # 3) end without source -> completely ignored.
    captured.clear()
    job_no_src = Job(
        module="video", task="generate",
        params={"text": "clouds drifting", "end": {"upload": src_id}, "enhance": False},
    )
    res_no_src = asyncio.run(video.generate(job_no_src))
    assert "--image" not in captured[0]
    assert not (job_no_src.dir / "last-frame.png").exists()
    assert video.END_FRAME_PROMPT not in res_no_src["prompt"]


def _setup_wan_mocks(env_dirs, monkeypatch):
    wan_dir = env_dirs["models"] / "video" / "wan2.2-5b"
    wan_dir.mkdir(parents=True, exist_ok=True)
    parts = {
        "diffusion": wan_dir / "Wan2.2-TI2V-5B-Q8_0.gguf",
        "vae": wan_dir / "wan2.2_vae.safetensors",
        "t5": wan_dir / "umt5-xxl-encoder-Q8_0.gguf",
        "lora": wan_dir / "Wan22_TI2V_5B_Turbo_lora_rank_64_fp16.safetensors",
    }
    for p in parts.values():
        p.write_bytes(b"stub")
    ltx_file = env_dirs["models"] / "video" / "ltx" / "model.safetensors"
    ltx_file.parent.mkdir(parents=True, exist_ok=True)
    ltx_file.write_bytes(b"stub")

    monkeypatch.setattr(config, "DIFFUSION_ENGINE", "sdcpp")
    monkeypatch.setattr(system, "memory_gb", lambda: 32)
    monkeypatch.setitem(catalog.TASKS, "video.generate", [
        {"model": "video.ltx25", "strength": "", "speed": "", "minTier": "32"},
        {"model": "video.wan5b", "strength": "", "speed": "", "minTier": "32"},
    ])
    monkeypatch.setattr(catalog, "installed", lambda mid: True)
    monkeypatch.setattr(catalog, "part", lambda mid, k: parts[k] if mid == "video.wan5b" else ltx_file)
    return parts


def test_wan5b_sdcpp_command_fallbacks_and_install_check(env_dirs, monkeypatch):
    parts = _setup_wan_mocks(env_dirs, monkeypatch)

    async def fake_probe(path):
        return 5.0

    monkeypatch.setattr(media, "probe_duration", fake_probe)

    sd_calls, ff_cmds = [], []

    async def fake_sdcpp_run(job, args, **kwargs):
        sd_calls.append(([str(a) for a in args], kwargs))
        Path(args[args.index("-o") + 1]).write_bytes(b"webm")

    async def fake_ff_run(self, cmd, **kwargs):
        ff_cmds.append([str(c) for c in cmd])
        Path(cmd[-1]).write_bytes(b"mp4")
        return ""

    monkeypatch.setattr(sdcpp, "run", fake_sdcpp_run)
    monkeypatch.setattr(Job, "run", fake_ff_run)

    # 1) T2V 3s with quoted dialogue -> exact Wan command, 73 frames, -an transcode, no --audio-vae / --sigmas.
    job_t2v = Job(
        module="video", task="generate",
        params={"text": 'actor says "hello"', "model": "video.wan5b", "seconds": 3, "aspect": "1:1", "seed": 42, "enhance": False},
    )
    res_t2v = asyncio.run(video.generate(job_t2v))
    cmd_t2v, kwargs_t2v = sd_calls[-1]
    assert cmd_t2v == [
        *[str(a) for a in sdcpp.base_args()], "-M", "vid_gen",
        "--diffusion-model", str(parts["diffusion"]),
        "--vae", str(parts["vae"]),
        "--t5xxl", str(parts["t5"]),
        "--cfg-scale", "5", "--steps", "20", "--sampling-method", "euler", "--flow-shift", "5",
        "--video-frames", "73", "--fps", "24", "--offload-to-cpu", "--vae-tiling",
        "--lora-model-dir", str(parts["lora"].parent),
        "-p", 'actor says "hello"',
        "-W", "640", "-H", "640", "-s", "42",
        "-o", str(job_t2v.dir / "video.webm"),
    ]
    assert "--audio-vae" not in cmd_t2v
    assert "--sigmas" not in cmd_t2v
    assert "-i" not in cmd_t2v
    assert "--end-img" not in cmd_t2v
    assert kwargs_t2v["steps"] == 20
    assert kwargs_t2v["expected"] == pytest.approx(45.0)
    assert "-an" in ff_cmds[-1]
    assert "-c:a" not in ff_cmds[-1]
    assert res_t2v["model"] == "video.wan5b"
    assert res_t2v["sound"] is False
    assert "<lora:" not in res_t2v["prompt"]

    # 2) I2V with 8s, 720p, end frame, and LLM expansion -> falls back to 5s (121 frames), 480p, ignores end.
    src_id = "3333333333333333"
    end_id = "4444444444444444"
    _make_marked_portrait(360, 640, patch=40).save(env_dirs["uploads"] / f"{src_id}.jpg", format="JPEG")
    Image.new("RGB", (640, 360), (20, 80, 140)).save(env_dirs["uploads"] / f"{end_id}.jpg", format="JPEG")

    async def fake_video_prompt(job, idea, from_image, image_desc="", camera="auto"):
        return f"Expanded shot ({camera}): {idea}"

    monkeypatch.setattr(llm, "video_prompt", fake_video_prompt)
    job_i2v = Job(
        module="video", task="generate",
        params={
            "text": "mist rolls across the valley",
            "model": "video.wan5b",
            "seconds": 8,
            "resolution": "720p",
            "aspect": "16:9",
            "source": {"upload": src_id},
            "end": {"upload": end_id},
            "seed": 99,
            "enhance": True,
        },
    )
    res_i2v = asyncio.run(video.generate(job_i2v))
    cmd_i2v, kwargs_i2v = sd_calls[-1]
    assert cmd_i2v[cmd_i2v.index("--video-frames") + 1] == "121"
    w = int(cmd_i2v[cmd_i2v.index("-W") + 1])
    h = int(cmd_i2v[cmd_i2v.index("-H") + 1])
    assert (w, h) == (832, 448)
    assert w % 32 == 0 and h % 32 == 0
    assert (res_i2v["width"], res_i2v["height"]) == (796, 448)
    assert cmd_i2v[cmd_i2v.index("-i") + 1] == str(job_i2v.dir / "first-frame.png")
    assert "--end-img" not in cmd_i2v
    assert not (job_i2v.dir / "last-frame.png").exists()
    assert video.END_FRAME_PROMPT not in res_i2v["prompt"]
    assert res_i2v["prompt"].startswith("Expanded shot (fixed):")
    assert kwargs_i2v["expected"] == pytest.approx(45.0)
    assert kwargs_i2v["steps"] == 4 and cmd_i2v[cmd_i2v.index("--cfg-scale") + 1] == "1"
    assert "<lora:Wan22_TI2V_5B_Turbo" in cmd_i2v[cmd_i2v.index("-p") + 1]
    assert res_i2v["model"] == "video.wan5b"
    assert res_i2v["sound"] is False

    # 3) Installation check uses the selected model (not hardcoded video.ltx25).
    monkeypatch.setattr(catalog, "installed", lambda mid: mid == "video.ltx25")
    with pytest.raises(video.JobFailed):
        asyncio.run(video.generate(Job(module="video", task="generate", params={"text": "clouds", "model": "video.wan5b"})))

    # 4) Omitting model picks Wan when only Wan is installed.
    monkeypatch.setattr(catalog, "installed", lambda mid: mid == "video.wan5b")
    res_auto = asyncio.run(video.generate(Job(module="video", task="generate", params={"text": "clouds", "enhance": False})))
    assert res_auto["model"] == "video.wan5b"
    assert res_auto["sound"] is False


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_real_ffmpeg_wan_silent_webm_to_mp4(env_dirs, monkeypatch):
    _setup_wan_mocks(env_dirs, monkeypatch)

    async def fake_sdcpp_make_silent_webm(job, args, **kwargs):
        out_webm = Path(args[args.index("-o") + 1])
        w = args[args.index("-W") + 1]
        h = args[args.index("-H") + 1]
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate=24:duration=0.5",
                "-c:v", "libvpx", "-an", str(out_webm),
            ],
            check=True,
        )

    monkeypatch.setattr(sdcpp, "run", fake_sdcpp_make_silent_webm)

    job = Job(
        module="video", task="generate",
        params={"text": "silent waves", "model": "video.wan5b", "aspect": "16:9", "seconds": 3, "enhance": False},
    )
    res = asyncio.run(video.generate(job))
    mp4 = job.dir / "video.mp4"
    assert mp4.exists()
    assert not (job.dir / "video.webm").exists()
    assert res["model"] == "video.wan5b"
    assert res["sound"] is False
    assert (res["width"], res["height"]) == (796, 448)

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,codec_name", "-of", "csv=p=0", str(mp4)],
        check=True, capture_output=True, text=True,
    )
    lines = [line.strip() for line in probe.stdout.splitlines() if line.strip()]
    assert any("video" in line and "h264" in line and "796,448" in line for line in lines), lines
    assert not any("audio" in line for line in lines), lines


def test_mlx_ignores_wan5b_and_stays_ltx(env_dirs, monkeypatch):
    _setup_video_mocks(env_dirs, monkeypatch, "mlx")
    monkeypatch.setitem(catalog.TASKS, "video.generate", [
        {"model": "video.ltx25", "strength": "", "speed": "", "minTier": "32"},
    ])
    mlx_cmds = []

    async def fake_mlx_run(self, cmd, **kwargs):
        mlx_cmds.append([str(c) for c in cmd])
        if "--output" in cmd:
            Path(cmd[cmd.index("--output") + 1]).write_bytes(b"mp4")
        elif str(cmd[0]) == str(config.FFMPEG):
            Path(cmd[-1]).write_bytes(b"mp4")
        return ""

    monkeypatch.setattr(Job, "run", fake_mlx_run)
    job = Job(
        module="video", task="generate",
        params={"text": "morning fog", "model": "video.wan5b", "seconds": 8, "resolution": "720p", "aspect": "1:1", "enhance": False},
    )
    res = asyncio.run(video.generate(job))
    assert res["model"] == "video.ltx25"
    assert res["sound"] is True
    assert mlx_cmds[0][mlx_cmds[0].index("--frames") + 1] == "193"
    assert mlx_cmds[0][mlx_cmds[0].index("--width") + 1] == "960"
