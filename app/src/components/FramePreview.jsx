import { ArrowRight } from "@phosphor-icons/react";
import { t } from "../i18n";
import "../styles/video.css";

const MAX_HEIGHT = 220;
const MAX_PAIR_HEIGHT = 160;

function targetDimensions(aspect, sourceSize) {
  if (aspect === "source") {
    if (sourceSize?.width > 0 && sourceSize?.height > 0) {
      return [sourceSize.width, sourceSize.height];
    }
    return [16, 9];
  }
  const parts = String(aspect || "16:9").split(":").map(Number);
  if (parts.length === 2 && parts[0] > 0 && parts[1] > 0) return parts;
  return [16, 9];
}

function FrameBox({ src, canvasStyle, isCover, alt, onNaturalSize }) {
  return (
    <div
      className={isCover ? "frame-preview-canvas is-cover" : "frame-preview-canvas is-contain"}
      style={canvasStyle}
    >
      {!isCover ? <img className="frame-preview-bg" src={src} alt="" aria-hidden="true" /> : null}
      <img
        className="frame-preview-fg"
        src={src}
        alt={alt}
        onLoad={(e) => {
          const w = e.currentTarget.naturalWidth;
          const h = e.currentTarget.naturalHeight;
          if (w && h) onNaturalSize?.({ width: w, height: h });
        }}
      />
    </div>
  );
}

// Live CSS preview of how the uploaded first (and optional end) frame fits into the chosen video canvas.
export function FramePreview({ src, endSrc, aspect = "source", fit = "contain", sourceSize, onNaturalSize, onEndNaturalSize }) {
  if (!src) return null;

  const [rw, rh] = targetDimensions(aspect, sourceSize);
  const ratio = rw / rh;
  const firstCover = aspect !== "source" && fit === "cover";

  if (endSrc) {
    const pairStyle = {
      aspectRatio: `${rw} / ${rh}`,
      width: `min(100%, ${Math.max(44, Math.round(MAX_PAIR_HEIGHT * ratio))}px)`,
    };
    return (
      <div className="frame-preview is-pair" aria-label={t("首尾帧预览")}>
        <div className="frame-preview-item">
          <FrameBox src={src} canvasStyle={pairStyle} isCover={firstCover} alt={t("首帧")} onNaturalSize={onNaturalSize} />
          <span className="frame-preview-caption">{t("首帧")}</span>
        </div>
        <ArrowRight size={14} className="frame-preview-arrow" aria-hidden="true" />
        <div className="frame-preview-item">
          <FrameBox src={endSrc} canvasStyle={pairStyle} isCover={fit === "cover"} alt={t("尾帧")} onNaturalSize={onEndNaturalSize} />
          <span className="frame-preview-caption">{t("尾帧")}</span>
        </div>
      </div>
    );
  }

  const canvasStyle = {
    aspectRatio: `${rw} / ${rh}`,
    width: `min(100%, ${Math.max(48, Math.round(MAX_HEIGHT * ratio))}px)`,
  };

  return (
    <div className="frame-preview" aria-label={t("画面预览")}>
      <FrameBox src={src} canvasStyle={canvasStyle} isCover={firstCover} alt={t("画面预览")} onNaturalSize={onNaturalSize} />
    </div>
  );
}
