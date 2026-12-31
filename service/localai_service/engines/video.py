"""Video module: LTX-2.5 distilled (with sound) and Wan2.2 5B Turbo (silent, sdcpp-only).
LTX runs as int4 through ltx-2-mlx on Apple Silicon and as GGUF through stable-diffusion.cpp
elsewhere; Wan2.2 5B runs through stable-diffusion.cpp on cards with ~10 GB VRAM.
Needs the 24–32 GB memory class; below that it is not offered.
"""
import asyncio
import json
import math
import random
import time

from PIL import Image, ImageFilter, ImageOps

from .. import catalog, config, system, uploads
from ..i18n import tr
from ..jobs import Job, JobCancelled, JobFailed
from . import llm, media, sdcpp

PIXELS = {"480p": 832 * 480, "720p": 1280 * 704}
# 64-aligned engine sizes so neither ltx-2-mlx nor sdcpp silently rounds or crops the frame.
ENGINE_SIZES = {
    "480p": {"9:16": (448, 832), "16:9": (832, 448), "1:1": (640, 640), "4:5": (576, 704)},
    "720p": {"9:16": (704, 1280), "16:9": (1280, 704), "1:1": (960, 960), "4:5": (832, 1024)},
}
ASPECT_RATIOS = {"9:16": 9 / 16, "16:9": 16 / 9, "1:1": 1.0, "4:5": 4 / 5}
CAMERA_PROMPTS = {
    "fixed": (
        "Static locked-off tripod shot, the camera does not move, and the framing stays identical from "
        "start to end. The subject stays in place facing the same direction, kept fully in frame "
        "without cropping the top or head."
    ),
    "subtle": (
        "Very gentle, subtle natural camera drift with minimal motion, keeping the framing steady and "
        "the subject comfortably inside the frame from start to end."
    ),
    "push-in": (
        "Slow, very gentle camera push-in with small range, keeping the subject centered and the top "
        "and head completely inside the frame throughout."
    ),
    "pull-out": (
        "Slow, smooth camera pull-out gently widening the view, keeping the subject centered and "
        "cleanly framed from start to end."
    ),
    "auto": "",
}
END_FRAME_PROMPT = (
    "Smoothly and naturally transition from the first frame to the final frame "
    "in one continuous shot with no cuts."
)
LTX = "video.ltx25"
WAN = "video.wan5b"
SECONDS = {3: 73, 5: 121, 8: 193}  # LTX frame counts are 8k + 1
WAN_SECONDS = {3: 73, 5: 121}  # Wan 24 fps frame counts are 4k + 1
STAGES = [  # stdout marker -> (progress, label); labels are tr() keys
    ("[Loading text encoder", 5, "正在加载模型"),
    ("[Encoding prompt", 10, "正在理解描述"),
    ("[Loading transformer", 14, "正在加载视频模型"),
    ("[estimate] denoising", 18, "正在生成画面与声音"),
    ("[Loading decoders", 82, "正在解码视频"),
    ("[Decoding video", 86, "正在合成视频与声音"),
]
# Sigma schedule of the LTX-2 distilled checkpoints (8 steps, no CFG).
DISTILLED_SIGMAS = "1.0,0.99375,0.9875,0.98125,0.975,0.909375,0.725,0.421875,0.0"


def _source_description(ref) -> str:
    """What an image from the library was generated from (text + styles), if known."""
    if not isinstance(ref, dict) or not ref.get("library"):
        return ""
    try:
        meta = json.loads((config.LIBRARY_DIR / str(ref["library"]) / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    params = meta.get("params") or {}
    styles = "、".join(params.get("styles") or [])
    return (str(params.get("text", "")) + (f"（风格：{styles}）" if styles else ""))[:300]


def plan(aspect: str | None, ratio: float | None = None, resolution: str = "480p") -> tuple[int, int, int, int]:
    """Return (engine_w, engine_h, out_w, out_h): 64-aligned engine frame and largest centered even crop."""
    res = resolution if resolution in ENGINE_SIZES else "480p"
    if aspect == "source" and ratio and ratio > 0:
        target = max(0.4, min(2.5, float(ratio)))
        budget = PIXELS[res]
        best = None
        for w in range(256, 2048, 64):
            for h in range(256, 2048, 64):
                area = w * h
                if 0.85 * budget <= area <= 1.05 * budget:
                    score = (abs(math.log((w / h) / target)), -area)
                    if best is None or score < best[0]:
                        best = (score, w, h)
        _, engine_w, engine_h = best
    else:
        key = aspect if aspect in ASPECT_RATIOS else "16:9"
        engine_w, engine_h = ENGINE_SIZES[res][key]
        target = ASPECT_RATIOS[key]
    if engine_w / engine_h > target:
        out_h = engine_h - (engine_h % 2)
        out_w = min(engine_w, max(2, int(round(out_h * target / 2)) * 2))
    else:
        out_w = engine_w - (engine_w % 2)
        out_h = min(engine_h, max(2, int(round(out_w / target / 2)) * 2))
    return engine_w, engine_h, out_w, out_h


def compose_first_frame(im: Image.Image, engine_w: int, engine_h: int, out_w: int, out_h: int,
                        fit: str = "contain") -> tuple[Image.Image, Image.Image]:
    """Place the source image into the centered out box with blurred edge fill; return (first_frame, poster)."""
    blur_radius = max(12, min(engine_w, engine_h) // 24)
    canvas = ImageOps.fit(im, (engine_w, engine_h), method=Image.LANCZOS).filter(
        ImageFilter.GaussianBlur(radius=blur_radius)
    )
    ox, oy = (engine_w - out_w) // 2, (engine_h - out_h) // 2
    if fit == "cover":
        fg = ImageOps.fit(im, (out_w, out_h), method=Image.LANCZOS)
        canvas.paste(fg, (ox, oy))
    else:
        scale = min(out_w / im.width, out_h / im.height)
        fw = max(1, min(out_w, round(im.width * scale)))
        fh = max(1, min(out_h, round(im.height * scale)))
        fg = im.resize((fw, fh), Image.LANCZOS)
        canvas.paste(fg, (ox + (out_w - fw) // 2, oy + (out_h - fh) // 2))
    poster = canvas.crop((ox, oy, ox + out_w, oy + out_h))
    return canvas, poster


def _append_instruction(prompt: str, suffix: str) -> str:
    if not suffix:
        return prompt
    text = prompt.strip()
    if not text:
        return suffix
    sep = " " if text.endswith((".", "!", "?", "。", "！", "？")) else ". "
    return f"{text}{sep}{suffix}"


def apply_camera(prompt: str, camera: str) -> str:
    """Append the deterministic English camera framing instruction for non-auto camera modes."""
    return _append_instruction(prompt, CAMERA_PROMPTS.get(camera, ""))


async def generate(job: Job) -> dict:
    p = job.params
    text = str(p.get("text", "")).strip()
    if not text:
        raise JobFailed(tr("请描述想看到的画面和动作"))
    mem = system.memory_gb()
    if system.tier(mem) == "16":
        raise JobFailed(tr("视频生成需要 24 GB 以上内存，这台电脑暂不支持"))
    model_id = catalog.task_model("video.generate", p.get("model"), mem)
    if not catalog.installed(model_id):
        raise JobFailed(tr("视频模型未安装，请在设置里下载"))
    wan = model_id == WAN and config.DIFFUSION_ENGINE == "sdcpp"
    raw_seconds = int(p.get("seconds") or 5)
    valid_seconds = WAN_SECONDS if wan else SECONDS
    seconds = raw_seconds if raw_seconds in valid_seconds else 5
    resolution = "480p" if wan else (p.get("resolution") if p.get("resolution") in PIXELS else "480p")
    seed = int(p.get("seed") or random.randint(1, 2**31 - 1))
    has_source = bool(p.get("source"))
    has_end = has_source and bool(p.get("end")) and not wan
    aspect = p.get("aspect") if p.get("aspect") in (*ASPECT_RATIOS, "source") else ("source" if has_source else "16:9")
    fit = p.get("fit") if p.get("fit") in ("contain", "cover") else "contain"
    # Two keyframes may differ in composition, so default to auto camera unless the user chose one.
    default_camera = "fixed" if (has_source and not has_end) else "auto"
    camera = p.get("camera") if p.get("camera") in CAMERA_PROMPTS else default_camera
    job.title = text[:16]
    job.params = {**p, "seed": seed, "model": model_id}
    job.dir.mkdir(parents=True, exist_ok=True)

    ratio, first, last = None, None, None
    src_im = None
    if has_source:
        src_im = uploads.open_image(uploads.resolve(p["source"]))
        ratio = src_im.width / src_im.height
        job.set_title("动起来 · {text}", text=text[:12])
    engine_w, engine_h, out_w, out_h = plan(aspect, ratio, resolution)
    if src_im is not None:
        try:
            first_im, poster_im = compose_first_frame(src_im, engine_w, engine_h, out_w, out_h, fit=fit)
            first = job.dir / "first-frame.png"
            first_im.save(first)
            poster_im.save(job.dir / "poster.png")
        finally:
            src_im.close()
    if has_end:
        end_im = uploads.open_image(uploads.resolve(p["end"]))
        try:
            last_im, _ = compose_first_frame(end_im, engine_w, engine_h, out_w, out_h, fit=fit)
            last = job.dir / "last-frame.png"
            last_im.save(last)
        finally:
            end_im.close()

    prompt = text
    if p.get("enhance", True) and catalog.installed("llm.writer"):
        job.update(2, tr("正在补充镜头描述"))
        try:
            prompt = await llm.video_prompt(job, text, has_source, _source_description(p.get("source")), camera=camera)
        except JobCancelled:
            raise
        except Exception:
            prompt = text
    prompt = apply_camera(prompt, camera)
    if last:
        prompt = _append_instruction(prompt, END_FRAME_PROMPT)
    (job.dir / "prompt.txt").write_text(prompt, encoding="utf-8")

    job.save()
    out = job.dir / "video.mp4"
    if config.DIFFUSION_ENGINE == "sdcpp":
        if wan:
            await _generate_wan(job, prompt, seconds, engine_w, engine_h, out_w, out_h, seed, first)
        else:
            await _generate_sdcpp(job, prompt, seconds, engine_w, engine_h, out_w, out_h, seed, first, last)
    else:
        model = catalog.model_path(model_id)
        await _generate_mlx(job, model, prompt, seconds, engine_w, engine_h, out_w, out_h, seed, first, mem, last)
    if not out.exists():
        raise JobFailed(tr("生成完成，但没有找到视频"))
    return {"video": "video.mp4", "duration": await media.probe_duration(out), "width": out_w, "height": out_h,
            "poster": "poster.png" if first else None, "prompt": prompt, "model": model_id, "sound": not wan}


async def _transcode_webm(job: Job, raw, width: int, height: int, out_w: int, out_h: int, *, sound: bool) -> None:
    if not raw.exists():
        raise JobFailed(tr("生成完成，但没有找到视频"))
    job.update(92, tr("正在合成视频与声音" if sound else "正在导出视频"))
    crop = ["-vf", f"crop={out_w}:{out_h}"] if (out_w, out_h) != (width, height) else []
    audio = ["-c:a", "aac", "-b:a", "192k"] if sound else ["-an"]
    await job.run([config.FFMPEG, "-y", "-v", "error", "-i", raw, *crop,
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                   *audio, "-movflags", "+faststart", job.dir / "video.mp4"],
                  log_name="ffmpeg.log")
    raw.unlink(missing_ok=True)


async def _generate_wan(job: Job, prompt, seconds, width, height, out_w, out_h, seed, first) -> None:
    raw = job.dir / "video.webm"
    lora = catalog.part(WAN, "lora")
    # The 4-step Turbo LoRA breaks text-only video into a mosaic at every step count, shift and size
    # tested, while photo-to-video is clean, so text-only runs the base model with its normal settings.
    steps, cfg = (4, 1) if first else (20, 5)
    turbo = f"<lora:{lora.stem}:1>" if first else ""
    args = [*sdcpp.base_args(), "-M", "vid_gen", "--diffusion-model", catalog.part(WAN, "diffusion"),
            "--vae", catalog.part(WAN, "vae"), "--t5xxl", catalog.part(WAN, "t5"),
            "--cfg-scale", cfg, "--steps", steps, "--sampling-method", "euler", "--flow-shift", "5",
            "--video-frames", WAN_SECONDS[seconds], "--fps", 24, "--offload-to-cpu", "--vae-tiling",
            "--lora-model-dir", lora.parent, "-p", f"{prompt}{turbo}",
            "-W", width, "-H", height, "-s", seed, "-o", raw]
    if first:
        args += ["-i", first]
    expected = (45 if first else 75) * (seconds / 5)
    await sdcpp.run(job, args, steps=steps, expected=expected, span=(18, 85), label="正在生成画面",
                    decode_label="正在解码视频", log_name="wan.log")
    await _transcode_webm(job, raw, width, height, out_w, out_h, sound=False)


async def _generate_sdcpp(job: Job, prompt, seconds, width, height, out_w, out_h, seed, first, last=None) -> None:
    raw = job.dir / "video.webm"
    args = [*sdcpp.base_args(), "-M", "vid_gen", "--diffusion-model", catalog.part(LTX, "diffusion"),
            "--llm", catalog.part(LTX, "llm"), "--vae", catalog.part(LTX, "vae"),
            "--audio-vae", catalog.part(LTX, "audioVae"), "--cfg-scale", "1.0", "--steps", 8,
            "--sampling-method", "euler", "--sigmas", DISTILLED_SIGMAS, "--video-frames", SECONDS[seconds],
            # Weights wait in RAM so the VAE decode has the GPU to itself, and 384×384-pixel tiles
            # keep that decode within a few GB: with the defaults a 720p clip needed ~20 GB.
            "--fps", 24, "--offload-to-cpu", "--vae-tiling", "--vae-tile-size", "384x384", "--temporal-tiling",
            "-p", prompt, "-W", width, "-H", height, "-s", seed,
            "-o", raw]
    if first:
        args += ["-i", first]
    if last:
        args += ["--end-img", last]
    expected = 240 * (seconds / 5) * (width * height / PIXELS["480p"]) ** 1.2
    await sdcpp.run(job, args, steps=8, expected=expected, span=(18, 85), label="正在生成画面与声音",
                    decode_label="正在解码视频", log_name="ltx.log")
    await _transcode_webm(job, raw, width, height, out_w, out_h, sound=True)


async def _generate_mlx(job: Job, model, prompt, seconds, width, height, out_w, out_h, seed, first, mem,
                        last=None) -> None:
    out = job.dir / "video.mp4"
    frames = SECONDS[seconds]
    cmd = [*config.engine_cmd("ltx-2-mlx"), "generate", "--distilled", "--model", model.parent, "--prompt", prompt,
           "--frames", frames, "--frame-rate", "24", "--seed", seed, "--output", out,
           "--width", width, "--height", height]
    if first and last:
        cmd += ["--image", first, "0", "1.0", "--image", last, str(frames - 1), "1.0"]
    elif first:
        cmd += ["--image", first]
    env = {}
    if system.tier(mem) == "32":
        cmd.append("--low-ram")
        env["LTX2_VAE_DECODE_BUDGET_GB"] = str(max(8, int(mem * 0.4)))

    base = 90 * (seconds / 5) * (width * height / PIXELS["480p"]) ** 1.2
    expected = base * (1.5 if first else 1.0)
    start = time.time()

    def on_line(line: str) -> None:
        for marker, prog, label in STAGES:
            if line.startswith(marker):
                job.update(prog, tr(label))

    async def tick():
        while True:
            await asyncio.sleep(1)
            if 18 <= job.progress < 82:  # denoising has no step output: interpolate by time
                frac = min(0.95, (time.time() - start) / (expected * 0.8))
                job.update(18 + 64 * frac, tr("正在生成画面与声音"))

    ticker = asyncio.create_task(tick())
    try:
        await job.run(cmd, log_name="ltx.log", on_line=on_line, env=env)
    finally:
        ticker.cancel()
    if out.exists() and (out_w, out_h) != (width, height):
        job.update(95, tr("正在合成视频与声音"))
        await media.crop_video(job, out, out_w, out_h)
