import { useEffect, useMemo, useRef } from "react";
import { Pause, Play, SkipBack, SkipForward, SpeakerHigh } from "@phosphor-icons/react";
import { formatDuration } from "../api";
import { t } from "../i18n";
import { VisualPreview } from "./VisualPreview";

const SECTION_NAMES = {
  verse: "主歌", chorus: "副歌", "pre-chorus": "导歌", bridge: "桥段",
  intro: "前奏", outro: "尾声", instrumental: "间奏", hook: "副歌",
  couplet: "主歌", refrain: "副歌", "pré-refrain": "导歌", pont: "桥段",
};

// Lyrics with the model's [Verse]/[Chorus] tags shown as localized section labels.
function Lyrics({ text }) {
  return (
    <div className="quiet-lyrics">
      {text.split("\n").map((line, i) => {
        const tag = line.trim().match(/^\[([^\]]+)\]$/);
        if (tag) {
          const key = tag[1].toLowerCase().replace(/\s+\d+$/, "");
          return <span key={i} className="lyric-tag">{SECTION_NAMES[key] ? t(SECTION_NAMES[key]) : tag[1]}</span>;
        }
        return line.trim() ? <p key={i}>{line}</p> : <br key={i} />;
      })}
    </div>
  );
}

// Deterministic pseudo-waveform per song so the bar looks like "this song", not random noise.
export function waveformBars(seed, count = 96) {
  let x = 0;
  for (const ch of seed) x = (x * 31 + ch.charCodeAt(0)) >>> 0;
  return Array.from({ length: count }, (_, i) => {
    x = (x * 1103515245 + 12345) >>> 0;
    const base = 0.35 + 0.35 * Math.sin(i / 7) ** 2;
    return Math.max(0.12, Math.min(1, base + ((x % 1000) / 1000 - 0.5) * 0.5));
  });
}

function Waveform({ seed, currentTime, duration, onSeek, highlightRange }) {
  const heights = useMemo(() => waveformBars(seed || "empty"), [seed]);
  const ref = useRef(null);
  const played = duration ? currentTime / duration : 0;
  const rangeStyle = useMemo(() => {
    if (!highlightRange || !duration || duration <= 0) return null;
    const lo = Math.max(0, Math.min(1, highlightRange[0] / duration));
    const hi = Math.max(lo, Math.min(1, highlightRange[1] / duration));
    if (hi <= lo) return null;
    return { left: `${lo * 100}%`, width: `${(hi - lo) * 100}%` };
  }, [highlightRange, duration]);

  return (
    <div
      ref={ref}
      className="quiet-wave"
      role="slider"
      tabIndex={0}
      aria-label={t("播放进度")}
      aria-valuemin={0}
      aria-valuemax={Math.round(duration)}
      aria-valuenow={Math.round(currentTime)}
      onClick={(e) => {
        const r = ref.current.getBoundingClientRect();
        onSeek(((e.clientX - r.left) / r.width) * duration);
      }}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") onSeek(currentTime + 5);
        if (e.key === "ArrowLeft") onSeek(currentTime - 5);
      }}
    >
      {rangeStyle ? <span className="quiet-wave-range" style={rangeStyle} aria-hidden="true" /> : null}
      {heights.map((h, i) => (
        <i key={i} style={{ height: `${h * 100}%` }} className={i / heights.length < played ? "is-played" : ""} />
      ))}
    </div>
  );
}

export function MusicPlayer({ song, player, overlay, empty, visual, onPlay, compare = null, highlightRange = null }) {
  const duration = player.duration || song?.result?.duration || 0;
  const lyrics = song?.result?.lyrics && song.result.lyrics !== "[instrumental]" ? song.result.lyrics : "";
  const range = compare?.range || song?.result?.range || null;

  const togglePlay = () => {
    if (!player.isPlaying) onPlay?.();
    player.toggle();
  };

  // Space toggles playback when focus is not in a text field.
  useEffect(() => {
    const onKey = (e) => {
      if (e.code !== "Space" || ["TEXTAREA", "INPUT", "SELECT", "BUTTON"].includes(e.target.tagName)) return;
      e.preventDefault();
      if (!player.isPlaying) onPlay?.();
      player.toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [player, onPlay]);

  return (
    <section className="quiet-player" aria-label={t("播放器")}>
      {song ? (
        <>
          <header className="quiet-header">
            <div className="quiet-header-main">
              <h2>{song.title || t("未命名")}</h2>
              <p>
                {formatDuration(duration)} · {song.result?.engine === "chinese" ? t("中文精唱") : t("标准")} · {t("本机生成")}
                {range ? ` · ${t("重做区间 {start}–{end}", { start: formatDuration(range[0]), end: formatDuration(range[1]) })}` : ""}
              </p>
            </div>
            {compare ? (
              <div className="ab-switch" role="radiogroup" aria-label={t("版本对比")}>
                <button
                  type="button"
                  role="radio"
                  aria-checked={compare.active === "original"}
                  className={compare.active === "original" ? "is-active" : ""}
                  onClick={() => compare.onChange("original")}
                >
                  {t("原版")}
                </button>
                <button
                  type="button"
                  role="radio"
                  aria-checked={compare.active === "new"}
                  className={compare.active === "new" ? "is-active" : ""}
                  onClick={() => compare.onChange("new")}
                >
                  {t("新版")}
                </button>
              </div>
            ) : null}
          </header>
          {visual ? (
            <div className={lyrics ? "player-media has-lyrics" : "player-media"}>
              <VisualPreview {...visual} analyserRef={player.analyserRef} isPlaying={player.isPlaying} />
              {lyrics ? <Lyrics text={lyrics} /> : null}
            </div>
          ) : null}
          <Waveform
            seed={song.id}
            currentTime={player.currentTime}
            duration={duration}
            onSeek={player.seek}
            highlightRange={highlightRange}
          />
          <div className="quiet-controls">
            <button type="button" className="quiet-play" aria-label={player.isPlaying ? t("暂停") : t("播放")} onClick={togglePlay}>
              {player.isPlaying ? <Pause size={20} weight="fill" /> : <Play size={20} weight="fill" />}
            </button>
            <button type="button" className="icon-button" aria-label={t("后退 10 秒")} onClick={() => player.skip(-10)}>
              <SkipBack size={16} weight="fill" />
            </button>
            <button type="button" className="icon-button" aria-label={t("前进 10 秒")} onClick={() => player.skip(10)}>
              <SkipForward size={16} weight="fill" />
            </button>
            <span className="quiet-time">
              {formatDuration(player.currentTime)} / {formatDuration(duration)}
            </span>
            <SpeakerHigh size={17} className="quiet-volume-icon" />
            <input
              className="volume-range"
              type="range"
              min="0"
              max="1"
              step="0.01"
              value={player.volume}
              aria-label={t("音量")}
              onChange={(e) => player.setVolume(Number(e.target.value))}
            />
          </div>
          {lyrics && !visual ? <Lyrics text={lyrics} /> : null}
        </>
      ) : (
        empty
      )}
      {overlay}
    </section>
  );
}
