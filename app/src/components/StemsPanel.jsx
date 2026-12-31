import { useEffect, useRef, useState } from "react";
import { DownloadSimple, Pause, Play, SlidersHorizontal, X } from "@phosphor-icons/react";
import { fileUrl, formatDuration } from "../api";
import { STEM_TRACKS } from "../data";
import { t } from "../i18n";
import { ErrorMessage } from "./ErrorMessage";
import { ModelGate } from "./ModelGate";
import { SourcePicker } from "./SourcePicker";
import "../styles/music.css";

export function StemsPanel({
  stemsItem,
  title,
  job,
  running,
  stemsInstalled,
  serviceReady,
  onModelsChanged,
  onStart,
  onDownload,
  onClose,
  importMode = false,
  importSource = null,
  onImportSourceChange,
  onPlayStart,
  stopSignal = 0,
  error = "",
}) {
  const audioRef = useRef(null);
  const [playingId, setPlayingId] = useState(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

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
  }, [stemsItem?.id, stopSignal]);

  useEffect(() => stopAudio, []);

  const toggleTrack = (trackId, filename) => {
    if (!stemsItem) return;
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
    const audio = new Audio(fileUrl(stemsItem.id, filename));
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

  const stems = stemsItem?.result?.stems || null;
  const availableTracks = stems ? STEM_TRACKS.filter((tr) => Boolean(stems[tr.id])) : [];
  const baseTitle = stemsItem?.title || title || t("分轨");
  const progress = Math.max(0, Math.min(100, Math.round(job?.job?.progress || 0)));

  return (
    <section className="stems-panel" aria-label={t("分轨")}>
      <header className="stems-header">
        <div className="stems-title">
          <SlidersHorizontal size={16} />
          <strong>{importMode ? t("导入歌曲分轨") : t("音轨分离")}</strong>
          {title ? <span>{title}</span> : null}
        </div>
        {onClose ? (
          <button type="button" className="icon-button stems-close" aria-label={t("关闭")} onClick={onClose}>
            <X size={15} />
          </button>
        ) : null}
      </header>

      {importMode ? (
        <div className="stems-import">
          <SourcePicker
            kind="audio"
            value={importSource}
            onChange={onImportSourceChange}
            label={t("选择本地歌曲或音频")}
          />
          {stemsInstalled ? (
            <button
              type="button"
              className="button button-primary stems-run-btn"
              disabled={!serviceReady || running || !importSource}
              onClick={onStart}
            >
              {running ? t("正在分轨…") : t("开始分轨")}
            </button>
          ) : null}
        </div>
      ) : null}

      {serviceReady && !stemsInstalled ? (
        <div className="stems-gate">
          <ModelGate modelIds={["music.stems"]} onInstalled={onModelsChanged} />
        </div>
      ) : null}

      {!importMode && stemsInstalled && !stems && !running ? (
        <div className="stems-ready-row">
          <span>{t("将歌曲分离为伴奏、人声、鼓、贝斯和其他 5 条音轨")}</span>
          <button type="button" className="button button-primary stems-run-btn" disabled={!serviceReady} onClick={onStart}>
            {t("开始分轨")}
          </button>
        </div>
      ) : null}

      {running ? (
        <div className="stems-progress">
          <div className="stems-progress-row">
            <span>{job?.job?.label || t("正在分离音轨…")}</span>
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

      {availableTracks.length ? (
        <ul className="stems-list">
          {availableTracks.map((track) => {
            const filename = stems[track.id];
            const isPlaying = playingId === track.id;
            const trackDuration = isPlaying && duration ? duration : stemsItem?.result?.duration || 0;
            const pct = isPlaying && duration ? (currentTime / duration) * 100 : 0;

            return (
              <li key={track.id} className={isPlaying ? "stem-row is-playing" : "stem-row"}>
                <button
                  type="button"
                  className="stem-play-btn"
                  aria-label={isPlaying ? t("暂停") : t("播放")}
                  onClick={() => toggleTrack(track.id, filename)}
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
                  onClick={() => onDownload?.(stemsItem.id, filename, `${baseTitle} - ${t(track.label)}`)}
                >
                  <DownloadSimple size={15} />
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}

      <ErrorMessage text={error} />
    </section>
  );
}
