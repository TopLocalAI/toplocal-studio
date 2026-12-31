import { DownloadSimple, FilmStrip, SpeakerHigh, Waveform } from "@phosphor-icons/react";
import { fileUrl, formatDuration } from "../api";
import { t } from "../i18n";
import "../styles/speech.css";

// Result panel for speech/clean: plays isolated voice (video when source had video) and background track.
export function CleanPanel({ item, onSave }) {
  const r = item?.result || {};
  const hasVideo = Boolean(r.video);

  return (
    <article className="clean-panel">
      <header className="clean-panel-head">
        <strong>{item.title}</strong>
        <span>{formatDuration(r.duration)}</span>
      </header>

      <section className="clean-track-card">
        <div className="clean-track-head">
          <span className="clean-track-label">
            {hasVideo ? <FilmStrip size={16} /> : <Waveform size={16} />}
            <strong>{hasVideo ? t("人声视频") : t("人声")}</strong>
          </span>
          <div className="clean-track-downloads">
            {hasVideo ? (
              <button
                type="button"
                className="button button-secondary clean-dl-btn"
                onClick={() => onSave?.(r.video, t(" 人声"))}
              >
                <DownloadSimple size={15} /> {t("下载人声视频")}
              </button>
            ) : null}
            {r.audio ? (
              <button
                type="button"
                className="button button-secondary clean-dl-btn"
                onClick={() => onSave?.(r.audio, t(" 人声"))}
              >
                <DownloadSimple size={15} /> {t("下载人声（M4A）")}
              </button>
            ) : null}
            {r.wav ? (
              <button
                type="button"
                className="button button-secondary clean-dl-btn"
                onClick={() => onSave?.(r.wav, t(" 人声"))}
              >
                <DownloadSimple size={15} /> {t("下载人声（WAV）")}
              </button>
            ) : null}
          </div>
        </div>
        {hasVideo ? (
          <video className="clean-video" controls playsInline src={fileUrl(item.id, r.video)} />
        ) : r.audio ? (
          <audio controls src={fileUrl(item.id, r.audio)} />
        ) : null}
      </section>

      {r.background ? (
        <section className="clean-track-card">
          <div className="clean-track-head">
            <span className="clean-track-label">
              <SpeakerHigh size={16} />
              <strong>{t("背景音")}</strong>
            </span>
            <div className="clean-track-downloads">
              <button
                type="button"
                className="button button-secondary clean-dl-btn"
                onClick={() => onSave?.(r.background, t(" 背景音"))}
              >
                <DownloadSimple size={15} /> {t("下载背景音（WAV）")}
              </button>
            </div>
          </div>
          <audio controls src={fileUrl(item.id, r.background)} />
        </section>
      ) : null}
    </article>
  );
}
