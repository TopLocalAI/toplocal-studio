import { useEffect, useState } from "react";
import { ArrowCounterClockwise, ArrowsClockwise, DownloadSimple } from "@phosphor-icons/react";
import { fileUrl, formatDuration } from "../api";
import { t } from "../i18n";
import "../styles/speech.css";

// Editable transcript view: loads full transcript.txt via /files and submits speech/retime on save.
export function TranscriptEditor({ item, busy = false, onRetime, onSave }) {
  const [loaded, setLoaded] = useState(item?.result?.preview || "");
  const [draft, setDraft] = useState(item?.result?.preview || "");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!item?.id || !item?.result?.text) {
      setLoaded("");
      setDraft("");
      setLoading(false);
      return undefined;
    }
    let cancelled = false;
    const fallback = item.result.preview || "";
    setLoaded(fallback);
    setDraft(fallback);
    setLoading(true);
    fetch(fileUrl(item.id, item.result.text))
      .then((res) => (res.ok ? res.text() : Promise.reject(new Error("fetch failed"))))
      .then((full) => {
        if (cancelled) return;
        const normalized = full.replace(/\r\n/g, "\n").trimEnd();
        setLoaded(normalized);
        setDraft(normalized);
      })
      .catch(() => {
        /* fall back to preview */
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [item?.id, item?.result?.text, item?.result?.preview]);

  const dirty = draft.trim() !== loaded.trim();
  const canRetime = !busy && !loading && Boolean(draft.trim());

  return (
    <article className="transcript transcript-editor">
      <header className="transcript-editor-head">
        <div className="transcript-editor-title">
          <strong>{item.title}</strong>
          <div className="transcript-badges">
            {item.result?.precise ? <span className="speech-badge">{t("精确对齐")}</span> : null}
            {item.task === "retime" ? <span className="speech-badge">{t("已改稿")}</span> : null}
            {dirty ? <span className="speech-badge is-dirty">{t("已修改")}</span> : null}
          </div>
        </div>
        <span>{t("{duration} 录音", { duration: formatDuration(item.result?.duration) })}</span>
      </header>

      <textarea
        className="transcript-textarea"
        aria-label={t("编辑文字稿")}
        value={draft}
        disabled={busy}
        placeholder={loading ? t("正在加载全文…") : t("在此编辑文字稿")}
        onChange={(e) => setDraft(e.target.value)}
      />

      <p className="transcript-editor-hint">
        {t("可直接修改错别字或按回车手动断行，改完点“更新字幕”即可重新对齐时间轴")}
      </p>

      <div className="transcript-editor-actions">
        <button
          type="button"
          className="button button-primary"
          disabled={!canRetime}
          onClick={() => onRetime?.(draft)}
        >
          <ArrowsClockwise size={17} /> {t("更新字幕")}
        </button>
        {dirty ? (
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={() => setDraft(loaded)}
          >
            <ArrowCounterClockwise size={16} /> {t("还原")}
          </button>
        ) : null}
        <div className="transcript-editor-downloads">
          <button type="button" className="button button-secondary" onClick={() => onSave?.(item.result.text)}>
            <DownloadSimple size={17} /> {t("下载文字稿（TXT）")}
          </button>
          <button type="button" className="button button-secondary" onClick={() => onSave?.(item.result.srt, t(" 字幕"))}>
            <DownloadSimple size={17} /> {t("下载字幕（SRT）")}
          </button>
        </div>
      </div>
    </article>
  );
}
