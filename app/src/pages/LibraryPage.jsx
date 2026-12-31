import { useCallback, useEffect, useState } from "react";
import {
  ArrowSquareOut,
  DownloadSimple,
  FileText,
  FilmStrip,
  MusicNotes,
  MusicNotesPlus,
  SlidersHorizontal,
  Trash,
  Waveform,
} from "@phosphor-icons/react";
import { api, fileUrl, formatDuration, saveResult } from "../api";
import { Toast, useToast } from "../components/Toast";
import { MODULES, STEM_TRACKS } from "../data";
import { getLanguage, t } from "../i18n";
import "../styles/music.css";
import "../styles/speech.css";

const FILTERS = [{ id: "", label: "全部" }, ...MODULES.map((m) => ({ id: m.id, label: m.label }))];

function mainFile(item) {
  const r = item.result || {};
  return r.video || r.image || r.audio || r.text || null;
}

export function LibraryPage({ onOpenModule }) {
  const [filter, setFilter] = useState("");
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const toast = useToast();
  const [confirming, setConfirming] = useState(null);

  const load = useCallback(async () => {
    try {
      setItems((await api.library(filter || undefined)).items);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  // Two-step delete: the first click arms the button, the second deletes.
  const remove = async (item) => {
    if (confirming !== item.id) {
      setConfirming(item.id);
      return;
    }
    setConfirming(null);
    try {
      await api.remove(item.id);
      load();
    } catch (e) {
      setError(e.message);
    }
  };

  const openStemsInMusic = (item) => {
    window.dispatchEvent(new CustomEvent("toplocal:open-stems", { detail: item }));
    onOpenModule?.("music");
  };

  const openAccompanyInMusic = (item) => {
    window.dispatchEvent(new CustomEvent("toplocal:open-accompany", { detail: item }));
    onOpenModule?.("music");
  };

  const lang = getLanguage();
  const locale = lang === "fr" ? "fr-FR" : lang === "en" ? "en-US" : "zh-CN";

  return (
    <section className="library-page">
      <header className="page-header">
        <h1>{t("我的作品")}</h1>
        <div className="filter-tabs" role="tablist">
          {FILTERS.map((f) => (
            <button
              key={f.id || "all"}
              type="button"
              role="tab"
              aria-selected={filter === f.id}
              className={filter === f.id ? "is-active" : ""}
              onClick={() => setFilter(f.id)}
            >
              {t(f.label)}
            </button>
          ))}
        </div>
      </header>
      {error ? <p className="form-error">{error}</p> : null}
      {items.length === 0 && !error ? <p className="empty-note">{t("还没有作品，去生成一个吧。")}</p> : null}
      <div className="library-grid">
        {items.map((item) => {
          const isStems = item.module === "music" && item.task === "stems" && Boolean(item.result?.stems);
          const isAccompany = item.module === "music" && item.task === "accompany";
          const isClean = item.module === "speech" && item.task === "clean";
          const isTranscript = item.module === "speech" && (item.task === "transcribe" || item.task === "retime");
          const isSong = item.module === "music" && (item.task === "generate" || item.task === "repaint");
          const stems = isStems ? item.result.stems : null;
          const availableStems = stems ? STEM_TRACKS.filter((tr) => Boolean(stems[tr.id])) : [];
          const previewStem = stems?.accompaniment || (availableStems[0] ? stems[availableStems[0].id] : null);
          const file = mainFile(item);
          const isVideo = Boolean(item.result?.video);
          return (
            <article key={item.id} className="library-card">
              <div className="library-thumb">
                {isClean && isVideo ? (
                  <video src={fileUrl(item.id, item.result.video)} controls preload="metadata" playsInline />
                ) : isVideo ? (
                  <video src={`${fileUrl(item.id, file)}#t=0.5`} preload="metadata" muted playsInline />
                ) : item.result?.image ? (
                  <img src={fileUrl(item.id, file)} alt={item.title} />
                ) : isStems ? (
                  <SlidersHorizontal size={34} />
                ) : isAccompany ? (
                  <MusicNotesPlus size={34} />
                ) : isSong ? (
                  <MusicNotes size={34} />
                ) : isTranscript ? (
                  <FileText size={34} />
                ) : item.module === "speech" ? (
                  <Waveform size={34} />
                ) : (
                  <MusicNotes size={34} />
                )}
                {isVideo && !isClean ? <FilmStrip size={18} className="library-badge" /> : null}
                {isStems ? <span className="library-stems-badge">{t("分轨")}</span> : null}
                {isAccompany ? <span className="library-stems-badge">{t("配伴奏")}</span> : null}
                {isClean ? <span className="library-stems-badge">{t("去配乐")}</span> : null}
              </div>
              <div className="library-meta">
                <strong title={item.title}>{item.title || t("未命名")}</strong>
                <span>
                  {new Date(item.created * 1000).toLocaleString(locale, { dateStyle: "short", timeStyle: "short" })}
                  {item.result?.duration ? ` · ${formatDuration(item.result.duration)}` : ""}
                </span>
              </div>
              {isStems && previewStem ? (
                <div className="library-stems-audio">
                  <small>{stems.accompaniment ? t("伴奏") : t(availableStems[0]?.label || "分轨")}</small>
                  <audio controls preload="none" src={fileUrl(item.id, previewStem)} />
                </div>
              ) : null}
              {isStems && availableStems.length ? (
                <div className="library-stems-downloads">
                  {availableStems.map((track) => (
                    <button
                      key={track.id}
                      type="button"
                      className="library-stem-chip"
                      title={`${t("下载")} ${t(track.label)}`}
                      onClick={() =>
                        saveResult(item.id, stems[track.id], `${item.title || t("未命名")} - ${t(track.label)}`).then(
                          toast.show,
                          (e) => setError(e.message),
                        )
                      }
                    >
                      <DownloadSimple size={12} />
                      <span>{t(track.label)}</span>
                    </button>
                  ))}
                </div>
              ) : null}
              {isClean ? (
                <>
                  {!isVideo && item.result?.audio ? (
                    <div className="library-stems-audio">
                      <small>{t("人声")}</small>
                      <audio controls preload="none" src={fileUrl(item.id, item.result.audio)} />
                    </div>
                  ) : null}
                  {item.result?.background ? (
                    <div className="library-stems-audio">
                      <small>{t("背景音")}</small>
                      <audio controls preload="none" src={fileUrl(item.id, item.result.background)} />
                    </div>
                  ) : null}
                  <div className="library-stems-downloads">
                    {item.result?.video ? (
                      <button
                        type="button"
                        className="library-stem-chip"
                        title={`${t("下载")} ${t("人声视频")}`}
                        onClick={() =>
                          saveResult(item.id, item.result.video, `${item.title || t("未命名")} - ${t("人声")}`).then(
                            toast.show,
                            (e) => setError(e.message),
                          )
                        }
                      >
                        <DownloadSimple size={12} />
                        <span>{t("人声视频")}</span>
                      </button>
                    ) : null}
                    {item.result?.audio ? (
                      <button
                        type="button"
                        className="library-stem-chip"
                        title={`${t("下载")} ${t("人声")}`}
                        onClick={() =>
                          saveResult(item.id, item.result.audio, `${item.title || t("未命名")} - ${t("人声")}`).then(
                            toast.show,
                            (e) => setError(e.message),
                          )
                        }
                      >
                        <DownloadSimple size={12} />
                        <span>{t("人声")}</span>
                      </button>
                    ) : null}
                    {item.result?.background ? (
                      <button
                        type="button"
                        className="library-stem-chip"
                        title={`${t("下载")} ${t("背景音")}`}
                        onClick={() =>
                          saveResult(item.id, item.result.background, `${item.title || t("未命名")} - ${t("背景音")}`).then(
                            toast.show,
                            (e) => setError(e.message),
                          )
                        }
                      >
                        <DownloadSimple size={12} />
                        <span>{t("背景音")}</span>
                      </button>
                    ) : null}
                  </div>
                </>
              ) : null}
              {isAccompany ? (
                <>
                  {item.result?.audio ? (
                    <div className="library-stems-audio">
                      <small>{t("合成版")}</small>
                      <audio controls preload="none" src={fileUrl(item.id, item.result.audio)} />
                    </div>
                  ) : null}
                  {item.result?.accompaniment ? (
                    <div className="library-stems-audio">
                      <small>{t("伴奏")}</small>
                      <audio controls preload="none" src={fileUrl(item.id, item.result.accompaniment)} />
                    </div>
                  ) : null}
                  <div className="library-stems-downloads">
                    {item.result?.audio ? (
                      <button
                        type="button"
                        className="library-stem-chip"
                        title={`${t("下载")} ${t("合成版")}`}
                        onClick={() =>
                          saveResult(item.id, item.result.audio, `${item.title || t("未命名")} - ${t("合成版")}`).then(
                            toast.show,
                            (e) => setError(e.message),
                          )
                        }
                      >
                        <DownloadSimple size={12} />
                        <span>{t("合成版")}</span>
                      </button>
                    ) : null}
                    {item.result?.accompaniment ? (
                      <button
                        type="button"
                        className="library-stem-chip"
                        title={`${t("下载")} ${t("伴奏")}`}
                        onClick={() =>
                          saveResult(item.id, item.result.accompaniment, `${item.title || t("未命名")} - ${t("伴奏")}`).then(
                            toast.show,
                            (e) => setError(e.message),
                          )
                        }
                      >
                        <DownloadSimple size={12} />
                        <span>{t("伴奏")}</span>
                      </button>
                    ) : null}
                  </div>
                </>
              ) : null}
              {!isStems && !isClean && !isAccompany && item.result?.audio && !isVideo ? (
                <audio controls preload="none" src={fileUrl(item.id, file)} />
              ) : null}
              <div className="library-actions">
                {isStems && onOpenModule ? (
                  <button
                    type="button"
                    className="icon-button"
                    title={t("在音乐页打开")}
                    onClick={() => openStemsInMusic(item)}
                  >
                    <ArrowSquareOut size={17} />
                  </button>
                ) : null}
                {isAccompany && onOpenModule ? (
                  <button
                    type="button"
                    className="icon-button"
                    title={t("在音乐页打开")}
                    onClick={() => openAccompanyInMusic(item)}
                  >
                    <ArrowSquareOut size={17} />
                  </button>
                ) : null}
                {!isStems && !isClean && !isAccompany && file ? (
                  <button
                    type="button"
                    className="icon-button"
                    title={t("下载")}
                    onClick={() => saveResult(item.id, file, item.title).then(toast.show, (e) => setError(e.message))}
                  >
                    <DownloadSimple size={18} />
                  </button>
                ) : null}
                {confirming === item.id ? (
                  <>
                    <button type="button" className="icon-button is-danger" onClick={() => remove(item)}>
                      <Trash size={16} />
                      <span>{t("确认删除")}</span>
                    </button>
                    <button type="button" className="icon-button" onClick={() => setConfirming(null)} title={t("取消")}>
                      {t("取消")}
                    </button>
                  </>
                ) : (
                  <button type="button" className="icon-button" onClick={() => remove(item)} title={t("删除")}>
                    <Trash size={18} />
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
      <Toast message={toast.message} />
    </section>
  );
}
