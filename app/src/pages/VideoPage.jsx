import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowsClockwise, CaretDown, CaretRight, DownloadSimple, ImageSquare, Lock, MonitorPlay, Sparkle, TextT, Timer, X } from "@phosphor-icons/react";
import { api, fileUrl, saveResult } from "../api";
import { AspectPicker } from "../components/AspectPicker";
import { FramePreview } from "../components/FramePreview";
import { JobOverlay } from "../components/JobOverlay";
import { SourcePicker } from "../components/SourcePicker";
import { ModelGate } from "../components/ModelGate";
import { ModelPicker } from "../components/ModelPicker";
import { PresetBar } from "../components/PresetBar";
import { PromptBox } from "../components/PromptBox";
import { ErrorMessage } from "../components/ErrorMessage";
import { Welcome } from "../components/Welcome";
import { VIDEO_EXAMPLES } from "../examples";
import { useModels } from "../hooks/useModels";
import { useTaskModel } from "../hooks/useTaskModel";
import { Toast, useToast } from "../components/Toast";
import { useJob } from "../hooks/useJob";
import { t } from "../i18n";
import "../styles/video.css";

const LTX_MODEL = "video.ltx25";
const WAN_MODEL = "video.wan5b";
const SECONDS = [3, 5, 8];
const WAN_SECONDS = [3, 5];

const BASE_ASPECTS = [
  { id: "9:16", label: "9:16", hint: "TikTok、Reels、Shorts" },
  { id: "16:9", label: "16:9", hint: "YouTube、电视" },
  { id: "1:1", label: "1:1", hint: "社交平台" },
  { id: "4:5", label: "4:5", hint: "Instagram" },
];
const IMAGE_ASPECTS = [{ id: "source", label: "原图", hint: "保持原图比例" }, ...BASE_ASPECTS];
const VALID_ASPECT_IDS = new Set(IMAGE_ASPECTS.map((a) => a.id));

const FITS = [
  { id: "contain", label: "完整保留" },
  { id: "cover", label: "铺满裁剪" },
];

const CAMERAS = [
  { id: "fixed", label: "固定机位" },
  { id: "subtle", label: "轻微运动" },
  { id: "push-in", label: "缓慢推近" },
  { id: "pull-out", label: "缓慢拉远" },
  { id: "auto", label: "自动" },
];
const VALID_CAMERA_IDS = new Set(CAMERAS.map((c) => c.id));

function estimate(seconds, resolution, withImage, isWan = false) {
  if (isWan) {
    const s = Math.round((60 * (seconds / 5) * (withImage ? 1.2 : 1)) / 5) * 5;
    return s < 60 ? t("约 {s} 秒", { s }) : t("约 {m} 分钟", { m: Math.round(s / 60) });
  }
  const base = 90 * (seconds / 5) * (resolution === "720p" ? 2.8 : 1);
  const s = Math.round(base * (withImage ? 1.5 : 1));
  return s < 90 ? t("约 {s} 秒", { s }) : t("约 {m} 分钟", { m: Math.round(s / 60) });
}

function ratioDiffers(aspect, sourceSize) {
  if (aspect === "source") return false;
  if (!sourceSize?.width || !sourceSize?.height) return true;
  const [tw, th] = aspect.split(":").map(Number);
  if (!tw || !th) return false;
  const target = tw / th;
  const src = sourceSize.width / sourceSize.height;
  return Math.abs(src - target) / target >= 0.03;
}

function endRatioDiffers(aspect, sourceRatio, endSize) {
  const target = aspect === "source"
    ? sourceRatio
    : (() => {
        const [tw, th] = String(aspect || "").split(":").map(Number);
        return tw > 0 && th > 0 ? tw / th : null;
      })();
  if (!target) return false;
  if (!endSize?.width || !endSize?.height) return true;
  return Math.abs(endSize.width / endSize.height - target) / target >= 0.03;
}

// Keyboard-accessible radio group helper for fit and camera selectors.
function RadioOptions({ options, value, onChange, label, className, itemClassName }) {
  const refs = useRef([]);
  const activeIndex = options.findIndex((o) => o.id === value);

  const move = (nextIndex) => {
    const target = options[nextIndex];
    if (!target) return;
    onChange(target.id);
    refs.current[nextIndex]?.focus();
  };

  const onKeyDown = (e, index) => {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      move((index + 1) % options.length);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      move((index - 1 + options.length) % options.length);
    } else if (e.key === "Home") {
      e.preventDefault();
      move(0);
    } else if (e.key === "End") {
      e.preventDefault();
      move(options.length - 1);
    }
  };

  return (
    <div className={className} role="radiogroup" aria-label={label}>
      {options.map((opt, index) => {
        const selected = opt.id === value;
        return (
          <button
            key={opt.id}
            ref={(el) => { refs.current[index] = el; }}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selected || (activeIndex === -1 && index === 0) ? 0 : -1}
            className={[itemClassName, selected ? "is-active" : ""].filter(Boolean).join(" ")}
            onClick={() => onChange(opt.id)}
            onKeyDown={(e) => onKeyDown(e, index)}
          >
            {t(opt.label)}
          </button>
        );
      })}
    </div>
  );
}

export function VideoPage({ active = true, features, serviceReady, system, initialSource, onSourceUsed, onModelsChanged }) {
  const [mode, setMode] = useState(initialSource ? "image" : "text");
  const [text, setText] = useState("");
  const [source, setSource] = useState(initialSource || null);
  const [endSource, setEndSource] = useState(null);
  const [endOpen, setEndOpen] = useState(false);
  const [measuredSize, setMeasuredSize] = useState(null);
  const [measuredEndSize, setMeasuredEndSize] = useState(null);
  const [aspectByMode, setAspectByMode] = useState({ text: "16:9", image: "source" });
  const [fit, setFit] = useState("contain");
  // image: null means untouched, so it defaults to auto with an end frame and fixed without one.
  const [cameraByMode, setCameraByMode] = useState({ text: "auto", image: null });
  const [seconds, setSeconds] = useState(5);
  const [resolution, setResolution] = useState("480p");
  const [enhance, setEnhance] = useState(true);
  const [current, setCurrent] = useState(null);
  const [recent, setRecent] = useState([]);
  const [error, setError] = useState("");
  const toast = useToast();

  const feature = features.find((f) => f.id === "video.create");
  const supported = feature?.supported;
  const { models, tasks } = useModels(onModelsChanged);
  const videoOptions = tasks["video.generate"] || [];
  const [model, setModel] = useTaskModel("video.generate", tasks["video.generate"]);
  const isWan = model?.model === WAN_MODEL;
  const hasWanOption = videoOptions.some((o) => o.model === WAN_MODEL && o.supported);
  const availableSeconds = isWan ? WAN_SECONDS : SECONDS;
  const effectiveSeconds = availableSeconds.includes(seconds) ? seconds : 5;
  const effectiveResolution = isWan ? "480p" : resolution;
  const activeEnd = isWan ? null : endSource;
  const ready = Boolean(model?.installed);
  const writerReady = Boolean(models.find((m) => m.id === "llm.writer")?.installed);

  const aspect = aspectByMode[mode];
  const setAspect = (v) => setAspectByMode((prev) => ({ ...prev, [mode]: v }));
  const defaultImageCamera = activeEnd ? "auto" : "fixed";
  const camera = mode === "image" ? (cameraByMode.image ?? defaultImageCamera) : cameraByMode.text;
  const setCamera = (v) => setCameraByMode((prev) => ({ ...prev, [mode]: v }));

  useEffect(() => {
    if (initialSource) {
      setMode("image");
      setSource(initialSource);
      setEndSource(null);
      setEndOpen(false);
      onSourceUsed?.();
    }
  }, [initialSource, onSourceUsed]);

  useEffect(() => {
    if (!isWan) return;
    if (!WAN_SECONDS.includes(seconds)) setSeconds(5);
    if (resolution !== "480p") setResolution("480p");
  }, [isWan, seconds, resolution]);

  useEffect(() => {
    setMeasuredSize(null);
  }, [source?.preview]);

  useEffect(() => {
    setMeasuredEndSize(null);
  }, [endSource?.preview]);

  const loadRecent = useCallback(async () => {
    try {
      const { items } = await api.library("video");
      setRecent(items);
      setCurrent((c) => (c && !items.some((i) => i.id === c.id) ? null : c)); // deleted in the library
    } catch {
      /* not ready */
    }
  }, []);

  useEffect(() => {
    if (serviceReady && active) loadRecent();
  }, [serviceReady, active, loadRecent]);

  const job = useJob((finished) => {
    if (finished.status === "done") {
      setCurrent(finished);
      loadRecent();
    } else if (finished.status === "error") setError(finished.error || t("生成失败"));
  });

  const run = async (overrides = {}) => {
    setError("");
    const isImage = mode === "image";
    const targetAspect = isImage ? aspect : aspect === "source" ? "16:9" : aspect;
    const targetSource = isImage ? source : null;
    const targetEnd = isImage && targetSource && !isWan ? endSource : null;
    try {
      await job.submit("video", "generate", {
        text,
        seconds: effectiveSeconds,
        resolution: effectiveResolution,
        enhance,
        aspect: targetAspect,
        fit: isImage ? fit : "contain",
        camera,
        source: targetSource,
        ...(targetEnd ? { end: targetEnd } : {}),
        model: model?.model,
        ...overrides,
      });
    } catch (e) {
      setError(e.message);
    }
  };

  // Examples only fill in the form; the user starts the generation.
  const fillExample = (ex) => {
    setMode("text");
    setText(t(ex.prompt));
    setError("");
  };

  const applyPreset = (v) => {
    if (!v || typeof v !== "object") return;
    const requestedModel = v.model && videoOptions.some((o) => o.model === v.model && o.supported)
      ? v.model
      : null;
    if (requestedModel) setModel(requestedModel);
    const nextIsWan = (requestedModel || model?.model) === WAN_MODEL;
    if (VALID_ASPECT_IDS.has(v.aspect)) {
      const nextAspect = mode === "text" && v.aspect === "source" ? "16:9" : v.aspect;
      setAspect(nextAspect);
    }
    if (v.fit === "contain" || v.fit === "cover") setFit(v.fit);
    if (VALID_CAMERA_IDS.has(v.camera)) setCamera(v.camera);
    const rawSec = Number(v.seconds);
    if (SECONDS.includes(rawSec)) {
      setSeconds(nextIsWan && !WAN_SECONDS.includes(rawSec) ? 5 : rawSec);
    }
    if (v.resolution === "480p" || v.resolution === "720p") {
      setResolution(nextIsWan ? "480p" : v.resolution);
    }
    if (typeof v.enhance === "boolean") setEnhance(v.enhance);
  };

  if (feature && !supported) {
    return (
      <section className="placeholder-page">
        <div className="placeholder-card">
          <Lock size={44} weight="duotone" />
          <h1>{t("这台电脑暂不支持视频生成")}</h1>
          <p>
            {t("视频模型运行时需要约 16–21 GB 内存，需要 24 GB 以上内存的电脑（本机 {memory} GB）。", { memory: system?.memoryGb ?? "?" })}{" "}
            {t("图片、音乐、语音功能都可以正常使用。")}
          </p>
        </div>
      </section>
    );
  }

  const sourceSize = source?.width && source?.height ? { width: source.width, height: source.height } : measuredSize;
  const endSize = activeEnd?.width && activeEnd?.height ? { width: activeEnd.width, height: activeEnd.height } : measuredEndSize;
  const sourceRatio = sourceSize?.width && sourceSize?.height ? sourceSize.width / sourceSize.height : null;
  const sourceHint = sourceSize
    ? t("原图比例（{w}×{h}）", { w: sourceSize.width, h: sourceSize.height })
    : t("保持原图比例");
  const showFit = mode === "image" && Boolean(source) && (
    ratioDiffers(aspect, sourceSize) || (Boolean(activeEnd) && endRatioDiffers(aspect, sourceRatio, endSize))
  );
  const showQuickPreview = !(effectiveSeconds === 3 && effectiveResolution === "480p");
  const lowVram720 = !isWan && effectiveResolution === "720p" && typeof system?.vramGb === "number" && system.vramGb < 30;
  const lowVramWan = model?.model === LTX_MODEL && hasWanOption && typeof system?.vramGb === "number" && system.vramGb < 20;
  const canRun = serviceReady && ready && !job.running && text.trim() && (mode === "text" || source);

  return (
    <div className="studio video-page">
      <aside className="composer-panel" aria-label={t("视频创作")}>
        <div className="mode-switch mode-switch-2" role="tablist">
          <button type="button" role="tab" aria-selected={mode === "text"} className={mode === "text" ? "mode-item is-active" : "mode-item"} onClick={() => setMode("text")}>
            <TextT size={17} />
            <span>{t("文字生成")}</span>
          </button>
          <button type="button" role="tab" aria-selected={mode === "image"} className={mode === "image" ? "mode-item is-active" : "mode-item"} onClick={() => setMode("image")}>
            <ImageSquare size={17} />
            <span>{t("图片生成")}</span>
          </button>
        </div>

        <PresetBar
          module="video"
          values={{
            aspect,
            fit,
            camera,
            seconds: effectiveSeconds,
            resolution: effectiveResolution,
            enhance,
            model: model?.model || "",
          }}
          onApply={applyPreset}
        />

        {mode === "image" ? (
          <div className="field-group">
            <span className="field-label">{t("第一帧画面")}</span>
            <SourcePicker compact value={source} onChange={setSource} label={t("上传一张图片")} />
            {!isWan ? (
              <div className="video-end-box">
                <div className="video-end-head">
                  <button
                    type="button"
                    className="video-end-toggle"
                    aria-expanded={endOpen}
                    onClick={() => setEndOpen((v) => !v)}
                  >
                    {endOpen ? <CaretDown size={14} /> : <CaretRight size={14} />}
                    <span>{t("加一张结尾画面（可选）")}</span>
                    {endSource ? <em className="video-end-badge">{t("已添加")}</em> : null}
                  </button>
                  {endSource && !endOpen ? (
                    <button
                      type="button"
                      className="video-end-clear"
                      onClick={() => setEndSource(null)}
                      title={t("移除结尾画面")}
                      aria-label={t("移除结尾画面")}
                    >
                      <X size={14} />
                    </button>
                  ) : null}
                </div>
                {endOpen ? (
                  <div className="video-end-body">
                    {source && !endSource ? (
                      <button
                        type="button"
                        className="video-loop-btn"
                        onClick={() => setEndSource({ ...source })}
                      >
                        <ArrowsClockwise size={14} />
                        <span>{t("用同一张图，做成循环")}</span>
                      </button>
                    ) : null}
                    <SourcePicker compact value={endSource} onChange={setEndSource} label={t("上传结尾图片")} />
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : null}

        <div className="field-group">
          <span className="field-label">{t("画面比例")}</span>
          <AspectPicker
            options={mode === "image" ? IMAGE_ASPECTS : BASE_ASPECTS}
            value={aspect}
            onChange={setAspect}
            label={t("画面比例")}
            sourceRatio={sourceRatio}
            sourceHint={sourceHint}
          />
          {mode === "image" && source ? (
            <FramePreview
              src={source.preview}
              endSrc={activeEnd?.preview}
              aspect={aspect}
              fit={fit}
              sourceSize={sourceSize}
              onNaturalSize={setMeasuredSize}
              onEndNaturalSize={setMeasuredEndSize}
            />
          ) : null}
        </div>

        {showFit ? (
          <div className="field-group">
            <span className="field-label">{t("画面填充")}</span>
            <RadioOptions
              options={FITS}
              value={fit}
              onChange={setFit}
              label={t("画面填充")}
              className="segmented video-fit-picker"
            />
          </div>
        ) : null}

        <PromptBox
          id="video-text"
          label={mode === "image" ? t("想让它怎么动") : t("描述画面和动作")}
          value={text}
          onChange={setText}
          maxLength={500}
          placeholder={mode === "image" ? t("例如：云雾缓缓流动，树叶随风轻摆") : t("例如：一只橘猫在窗台上伸懒腰，窗外下着小雨")}
          hint={isWan ? undefined : t("想让人物说话，把台词放在引号里，支持法语等语言")}
          polish={{ ready: writerReady, params: { target: "video", fromImage: mode === "image", camera } }}
          onError={setError}
        />
        <label className="check-row">
          <input type="checkbox" checked={enhance} onChange={(e) => setEnhance(e.target.checked)} />
          {t("自动补充画面细节描述（推荐）")}
        </label>

        <div className="field-group">
          <span className="field-label">{t("镜头")}</span>
          <RadioOptions
            options={CAMERAS}
            value={camera}
            onChange={setCamera}
            label={t("镜头")}
            className="video-camera-group"
            itemClassName="video-camera-option"
          />
          {camera === "push-in" ? (
            <p className="video-warn-hint" role="status">{t("人物可能超出画面")}</p>
          ) : null}
        </div>

        <div className={isWan ? "" : "field-row"}>
          <div className="field-group">
            <label htmlFor="video-seconds" className="field-label">{t("时长")}</label>
            <div className="select-wrap">
              <Timer size={17} />
              <select id="video-seconds" value={effectiveSeconds} onChange={(e) => setSeconds(Number(e.target.value))}>
                {availableSeconds.map((s) => (
                  <option key={s} value={s}>{t("{s} 秒", { s })}</option>
                ))}
              </select>
            </div>
          </div>
          {!isWan ? (
            <div className="field-group">
              <label htmlFor="video-resolution" className="field-label">{t("清晰度")}</label>
              <div className="select-wrap">
                <MonitorPlay size={17} />
                <select id="video-resolution" value={effectiveResolution} onChange={(e) => setResolution(e.target.value)}>
                  <option value="480p">{t("标清 480p")}</option>
                  <option value="720p">{t("高清 720p（慢约 3 倍）")}</option>
                </select>
              </div>
            </div>
          ) : null}
        </div>

        {lowVram720 ? (
          <p className="video-warn-hint video-vram-hint" role="status">
            {t("720p 视频需要约 28 GB 显存，本机 {vram} GB，建议用 480p。", { vram: system.vramGb })}
          </p>
        ) : null}

        <div className="field-group">
          <span className="field-label">{t("模型")}</span>
          <ModelPicker options={tasks["video.generate"]} value={model} onChange={setModel} models={models} />
          {isWan ? (
            <p className="video-info-hint" role="status">
              {t("成片无声，可在语音和音乐页配音配乐")}
            </p>
          ) : null}
          {lowVramWan ? (
            <div className="video-warn-hint video-wan-suggest" role="status">
              <span>{t("这台电脑显存 {vram} GB，Wan2.2 5B 更合适", { vram: system.vramGb })}</span>
              <button type="button" className="video-wan-switch" onClick={() => setModel(WAN_MODEL)}>
                {t("切换到 Wan2.2 5B")}
              </button>
            </div>
          ) : null}
        </div>

        {serviceReady ? <ModelGate modelIds={[model?.model]} onInstalled={onModelsChanged} /> : null}
        <div className="composer-footer">
          <div className="video-footer-actions">
            <button type="button" className="generate-button" disabled={!canRun} onClick={() => run()}>
              <Sparkle size={20} weight="fill" />
              <span>{job.running ? t("正在生成…") : t("生成视频")}</span>
            </button>
            {showQuickPreview ? (
              <button
                type="button"
                className="button button-secondary video-quick-preview"
                disabled={!canRun}
                onClick={() => run({ seconds: 3, resolution: "480p" })}
              >
                {t("快速预览（3 秒 480p）")}
              </button>
            ) : null}
          </div>
          <p className="generate-note">
            {!serviceReady
              ? t("正在连接本地引擎")
              : !ready
                ? t("先下载所选模型")
                : isWan
                  ? t("预计{estimate}，全部在本机完成", { estimate: estimate(effectiveSeconds, effectiveResolution, mode === "image", true) })
                  : t("预计{estimate}，带声音，全部在本机完成", { estimate: estimate(effectiveSeconds, effectiveResolution, mode === "image", false) })}
          </p>
          <ErrorMessage text={error} />
        </div>
      </aside>

      <main className="studio-stage">
        <div className="result-frame">
          {current?.result?.video ? (
            <video key={current.id} className="result-video" src={fileUrl(current.id, current.result.video)} controls loop playsInline />
          ) : (
            <Welcome
              title="让画面动起来"
              subtitle="用一句话或一张图片，生成几秒钟带声音的短视频。"
              examples={VIDEO_EXAMPLES}
              kind="video"
              onPick={fillExample}
            />
          )}
          <JobOverlay job={job} />
        </div>
        {current ? (
          <div className="song-actions">
            <button type="button" className="button button-secondary" onClick={() => saveResult(current.id, current.result.video, current.title).then(toast.show, (e) => setError(e.message))}>
              <DownloadSimple size={18} /> {t("下载视频")}
            </button>
          </div>
        ) : null}
        {recent.length ? (
          <div className="thumb-strip">
            <button type="button" className={current ? "thumb thumb-wide thumb-examples" : "thumb thumb-wide thumb-examples is-active"} onClick={() => setCurrent(null)} title={t("示例")}>
              <Sparkle size={20} weight="fill" />
              <span>{t("示例")}</span>
            </button>
            {recent.slice(0, 12).map((item) => (
              <button key={item.id} type="button" className={current?.id === item.id ? "thumb thumb-wide is-active" : "thumb thumb-wide"} onClick={() => setCurrent(item)} title={item.title}>
                <video src={`${fileUrl(item.id, item.result.video)}#t=0.5`} preload="metadata" muted playsInline />
              </button>
            ))}
          </div>
        ) : null}
      </main>
      <Toast message={toast.message} />
    </div>
  );
}
