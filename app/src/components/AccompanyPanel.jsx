import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowsClockwise,
  CaretDown,
  CaretUp,
  Check,
  DownloadSimple,
  MagnifyingGlass,
  MusicNotesPlus,
  Pause,
  Play,
  Sparkle,
  X,
} from "@phosphor-icons/react";
import { fileUrl, formatDuration } from "../api";
import { MUSIC_GENRE_ORDER, MUSIC_MAX_STYLES, MUSIC_STYLE_GROUPS } from "../data";
import { getLanguage, t } from "../i18n";
import { ErrorMessage } from "./ErrorMessage";
import { ModelGate } from "./ModelGate";
import { SourcePicker } from "./SourcePicker";
import "../styles/music.css";

const STYLE_TEXT_MAX = 200;
const INSTRUMENT_ITEMS = MUSIC_STYLE_GROUPS.find((g) => g.id === "instrument")?.items || [];
const PART_OPTIONS = [
  { id: "drums", label: "鼓" },
  { id: "bass", label: "贝斯" },
  { id: "other", label: "其他乐器" },
];

function normalize(text) {
  return String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export function AccompanyPanel({
  source,
  onSourceChange,
  styles = [],
  onStylesChange,
  styleText = "",
  onStyleTextChange,
  parts = ["drums", "bass", "other"],
  onPartsChange,
  resultItem = null,
  language,
  job,
  running,
  magentaInstalled,
  serviceReady,
  onModelsChanged,
  onStart,
  onDownload,
  onClose,
  onPlayStart,
  stopSignal = 0,
  error = "",
}) {
  const audioRef = useRef(null);
  const [playingId, setPlayingId] = useState(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [genresExpanded, setGenresExpanded] = useState(false);
  const [genreQuery, setGenreQuery] = useState("");

  const lang = language || getLanguage();
  const orderedGenres = MUSIC_GENRE_ORDER[lang] || MUSIC_GENRE_ORDER.en;
  const filteredGenres = useMemo(() => {
    const q = normalize(genreQuery.trim());
    if (!q) return orderedGenres;
    return orderedGenres.filter((key) => normalize(t(key)).includes(q) || normalize(key).includes(q));
  }, [orderedGenres, genreQuery]);

  const stopAudio = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = "";
      audioRef.current = null;
    }
    setPlayingId(null);
    setCurrentTime(0);
    setDuration(0);
  };

  useEffect(() => {
    stopAudio();
  }, [resultItem?.id, stopSignal]);

  useEffect(() => stopAudio, []);

  const toggleStyle = (item) => {
    if (running) return;
    if (styles.includes(item)) {
      onStylesChange?.(styles.filter((s) => s !== item));
      return;
    }
    if (styles.length >= MUSIC_MAX_STYLES) return;
    onStylesChange?.([...styles, item]);
  };

  const togglePart = (partId) => {
    if (running) return;
    if (parts.includes(partId)) {
      onPartsChange?.(parts.filter((p) => p !== partId));
    } else {
      onPartsChange?.([...parts, partId]);
    }
  };

  const toggleTrack = (trackId, filename) => {
    if (!resultItem || !filename) return;
    if (playingId === trackId && audioRef.current) {
      if (audioRef.current.paused) {
        onPlayStart?.();
        audioRef.current.play().catch(() => {});
      } else {
        audioRef.current.pause();
        setPlayingId(null);
      }
      return;
    }

    stopAudio();
    const audio = new Audio(fileUrl(resultItem.id, filename));
    audio.preload = "metadata";
    audioRef.current = audio;

    audio.addEventListener("timeupdate", () => setCurrentTime(audio.currentTime || 0));
    audio.addEventListener("loadedmetadata", () => setDuration(Number.isFinite(audio.duration) ? audio.duration : 0));
    audio.addEventListener("ended", () => {
      setPlayingId(null);
      setCurrentTime(0);
    });

    onPlayStart?.();
    setPlayingId(trackId);
    audio.play().catch(() => setPlayingId(null));
  };

  const seekTrack = (e, trackId) => {
    if (playingId !== trackId || !audioRef.current || !duration) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    audioRef.current.currentTime = ratio * duration;
    setCurrentTime(audioRef.current.currentTime);
  };

  const searching = Boolean(genreQuery.trim());
  const collapsed = !genresExpanded && !searching;
  const buriedGenres = collapsed ? filteredGenres.filter((g, i) => i >= 6 && styles.includes(g)) : [];
  const visibleGenres = buriedGenres.length
    ? [...buriedGenres, ...filteredGenres.filter((g) => !buriedGenres.includes(g))]
    : filteredGenres;

  const tracks = useMemo(() => {
    if (!resultItem?.result) return [];
    const list = [];
    if (resultItem.result.audio) {
      list.push({ id: "mix", label: "合成版", file: resultItem.result.audio });
    }
    if (resultItem.result.accompaniment) {
      list.push({ id: "accompaniment", label: "伴奏", file: resultItem.result.accompaniment });
    }
    return list;
  }, [resultItem]);

  const baseTitle = resultItem?.title || source?.name || t("配伴奏");
  const retrySource = source || resultItem?.params?.source || null;
  const progress = Math.max(0, Math.min(100, Math.round(job?.job?.progress || 0)));

  return (
    <section className="accompany-panel" aria-label={t("给我的录音配伴奏")}>
      <header className="stems-header">
        <div className="stems-title">
          <MusicNotesPlus size={16} />
          <strong>{t("给我的录音配伴奏")}</strong>
          {resultItem?.title || source?.name ? <span>{resultItem?.title || source?.name}</span> : null}
        </div>
        {onClose ? (
          <button type="button" className="icon-button stems-close" aria-label={t("关闭")} onClick={onClose}>
            <X size={15} />
          </button>
        ) : null}
      </header>

      {serviceReady && !magentaInstalled ? (
        <div className="stems-gate">
          <ModelGate modelIds={["music.magenta"]} onInstalled={onModelsChanged} />
        </div>
      ) : null}

      <div className="stems-import">
        <SourcePicker
          kind="audio"
          value={source}
          onChange={onSourceChange}
          label={t("选择人声或乐器录音")}
        />
        <p className="accompany-tip">{t("有清楚节拍的人声或吉他录音效果最好")}</p>
      </div>

      <div className="accompany-styles">
        <div className="style-picker-head">
          <span className="repaint-sub-label">{t("曲风")}</span>
          <span className="style-picker-count">
            {styles.length} / {MUSIC_MAX_STYLES}
          </span>
        </div>

        <div className="style-group">
          <div className="style-group-head">
            <div className="style-search accompany-style-search">
              <MagnifyingGlass size={13} />
              <input
                type="text"
                value={genreQuery}
                disabled={running}
                placeholder={t("搜索曲风…")}
                aria-label={t("搜索曲风…")}
                onChange={(e) => setGenreQuery(e.target.value)}
              />
              {genreQuery ? (
                <button
                  type="button"
                  className="style-search-clear"
                  aria-label={t("清空")}
                  onClick={() => setGenreQuery("")}
                >
                  <X size={12} />
                </button>
              ) : null}
            </div>
            {!searching ? (
              <button
                type="button"
                className="style-expand-btn"
                aria-expanded={genresExpanded}
                onClick={() => setGenresExpanded((v) => !v)}
              >
                {genresExpanded ? (
                  <>
                    <span>{t("收起")}</span>
                    <CaretUp size={12} />
                  </>
                ) : (
                  <>
                    <span>{t("展开全部")}</span>
                    <CaretDown size={12} />
                  </>
                )}
              </button>
            ) : null}
          </div>

          <div
            className={
              collapsed
                ? "style-chips style-chips-compact accompany-chips is-collapsed"
                : "style-chips style-chips-compact accompany-chips"
            }
          >
            {visibleGenres.length ? (
              visibleGenres.map((item) => {
                const active = styles.includes(item);
                const disabled = running || (!active && styles.length >= MUSIC_MAX_STYLES);
                return (
                  <button
                    key={item}
                    type="button"
                    className={active ? "chip is-active" : "chip"}
                    aria-pressed={active}
                    disabled={disabled}
                    onClick={() => toggleStyle(item)}
                  >
                    {t(item)}
                  </button>
                );
              })
            ) : (
              <span className="style-empty">{t("没有匹配的曲风")}</span>
            )}
          </div>
        </div>

        <div className="style-group">
          <span className="style-group-label">{t("乐器")}</span>
          <div className="style-chips style-chips-compact accompany-chips">
            {INSTRUMENT_ITEMS.map((item) => {
              const active = styles.includes(item);
              const disabled = running || (!active && styles.length >= MUSIC_MAX_STYLES);
              return (
                <button
                  key={item}
                  type="button"
                  className={active ? "chip is-active" : "chip"}
                  aria-pressed={active}
                  disabled={disabled}
                  onClick={() => toggleStyle(item)}
                >
                  {t(item)}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <div className="accompany-field">
        <label htmlFor="accompany-style-text" className="repaint-sub-label">
          {t("伴奏风格描述（可选）")}
        </label>
        <div className="arrangement-card">
          <textarea
            id="accompany-style-text"
            className="accompany-style-input"
            maxLength={STYLE_TEXT_MAX}
            value={styleText}
            disabled={running}
            placeholder={t("例如：温暖木吉他与轻快爵士鼓，100 BPM，轻松律动")}
            onChange={(e) => onStyleTextChange?.(e.target.value)}
          />
          <div className="arrangement-bar">
            <span className="prompt-count">
              {styleText.length} / {STYLE_TEXT_MAX}
            </span>
          </div>
        </div>
      </div>

      <div className="accompany-parts-row">
        <span className="repaint-sub-label">{t("伴奏声部")}</span>
        <div className="accompany-parts" role="group" aria-label={t("伴奏声部")}>
          {PART_OPTIONS.map((part) => {
            const checked = parts.includes(part.id);
            return (
              <button
                key={part.id}
                type="button"
                role="checkbox"
                aria-checked={checked}
                disabled={running}
                className={checked ? "accompany-part-check is-checked" : "accompany-part-check"}
                onClick={() => togglePart(part.id)}
              >
                <span className="accompany-part-box" aria-hidden="true">
                  {checked ? <Check size={11} weight="bold" /> : null}
                </span>
                <span>{t(part.label)}</span>
              </button>
            );
          })}
        </div>
        {parts.length === 0 ? <p className="repaint-validation">{t("请至少选择一种伴奏乐器")}</p> : null}
      </div>

      {running ? (
        <div className="stems-progress">
          <div className="stems-progress-row">
            <span>{job?.job?.label || t("正在生成伴奏…")}</span>
            <small>{progress}%</small>
            <button type="button" className="link-button" onClick={job?.cancel}>
              {t("取消")}
            </button>
          </div>
          <div className="export-progress">
            <span style={{ width: `${progress}%` }} />
          </div>
        </div>
      ) : null}

      <div className="accompany-footer">
        <button
          type="button"
          className="button button-primary repaint-submit-btn"
          disabled={!serviceReady || !magentaInstalled || running || !source || parts.length === 0}
          onClick={() => onStart?.(source)}
        >
          <Sparkle size={15} weight="fill" />
          <span>{running ? t("正在配伴奏…") : t("生成伴奏")}</span>
        </button>
      </div>

      {tracks.length ? (
        <div className="accompany-results">
          <ul className="stems-list">
            {tracks.map((track) => {
              const isPlaying = playingId === track.id;
              const trackDuration = isPlaying && duration ? duration : resultItem?.result?.duration || 0;
              const pct = isPlaying && duration ? (currentTime / duration) * 100 : 0;

              return (
                <li key={track.id} className={isPlaying ? "stem-row is-playing" : "stem-row"}>
                  <button
                    type="button"
                    className="stem-play-btn"
                    aria-label={isPlaying ? t("暂停") : t("播放")}
                    onClick={() => toggleTrack(track.id, track.file)}
                  >
                    {isPlaying ? <Pause size={14} weight="fill" /> : <Play size={14} weight="fill" />}
                  </button>
                  <span className="stem-name">{t(track.label)}</span>
                  <div className="stem-bar" onClick={(e) => seekTrack(e, track.id)} role="presentation">
                    <i style={{ width: `${pct}%` }} />
                  </div>
                  <span className="stem-time">
                    {isPlaying ? `${formatDuration(currentTime)} / ` : ""}
                    {formatDuration(trackDuration)}
                  </span>
                  <button
                    type="button"
                    className="icon-button stem-dl-btn"
                    title={t("下载")}
                    aria-label={`${t("下载")} ${t(track.label)}`}
                    onClick={() => onDownload?.(resultItem.id, track.file, `${baseTitle} - ${t(track.label)}`)}
                  >
                    <DownloadSimple size={15} />
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="accompany-result-actions">
            <button
              type="button"
              className="button button-secondary accompany-retry-btn"
              disabled={!serviceReady || !magentaInstalled || running || !retrySource || parts.length === 0}
              onClick={() => onStart?.(retrySource)}
            >
              <ArrowsClockwise size={15} />
              <span>{t("再来一次")}</span>
            </button>
          </div>
        </div>
      ) : null}

      <ErrorMessage text={error} />
    </section>
  );
}
