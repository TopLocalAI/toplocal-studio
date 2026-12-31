import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, Scissors, Sparkle, X } from "@phosphor-icons/react";
import { formatDuration } from "../api";
import { t } from "../i18n";
import { ErrorMessage } from "./ErrorMessage";
import { ModelGate } from "./ModelGate";
import { waveformBars } from "./MusicPlayer";
import "../styles/music.css";

const MIN_SPAN = 3;
const MAX_SPAN = 60;
function round1(v) {
  return Math.round(v * 10) / 10;
}

function fmtSec(v) {
  if (!Number.isFinite(v)) return "";
  const r = round1(v);
  return Number.isInteger(r) ? String(r) : r.toFixed(1);
}

function defaultRange(maxDur) {
  if (maxDur <= 0) return [0, 0];
  if (maxDur < MIN_SPAN) return [0, maxDur];
  if (maxDur >= 30) return [10, 25];
  if (maxDur >= 14) {
    const s = Math.round(maxDur * 0.25);
    return [s, Math.min(maxDur, s + 10)];
  }
  const e = Math.min(maxDur, Math.max(MIN_SPAN, round1(maxDur * 0.6)));
  return [0, e];
}

export function RepaintPanel({
  song,
  duration,
  currentTime,
  isRangePlaying,
  onRangeChange,
  onPreviewRange,
  onStopPreview,
  job,
  running,
  aceInstalled,
  serviceReady,
  onModelsChanged,
  onStart,
  onClose,
  error = "",
}) {
  const maxDur = useMemo(() => {
    const raw = duration || song?.result?.duration || 0;
    return raw > 0 ? Math.floor(raw * 100) / 100 : 0;
  }, [duration, song]);

  const isInstrumental = !song?.result?.lyrics || song.result.lyrics === "[instrumental]";
  const heights = useMemo(() => waveformBars(song?.id || "empty", 96), [song?.id]);

  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(0);
  const [startInput, setStartInput] = useState("0");
  const [endInput, setEndInput] = useState("0");
  const [lyrics, setLyrics] = useState("");

  const initSongRef = useRef(null);
  const trackRef = useRef(null);
  const dragRef = useRef(null);

  // Reset range and editable lyrics when switching to a different song or once duration loads.
  useEffect(() => {
    if (!song?.id) return;
    if (initSongRef.current !== song.id || (end === 0 && maxDur > 0)) {
      initSongRef.current = song.id;
      const [s, e] = defaultRange(maxDur);
      setStart(s);
      setEnd(e);
      setStartInput(fmtSec(s));
      setEndInput(fmtSec(e));
      setLyrics(isInstrumental ? "" : song.result?.lyrics || "");
    }
  }, [song?.id, maxDur, isInstrumental, song?.result?.lyrics, end]);

  useEffect(() => {
    onRangeChange?.(maxDur > 0 ? [start, end] : null);
  }, [start, end, maxDur, onRangeChange]);

  const applyRange = (nextStart, nextEnd) => {
    const s = round1(Math.max(0, Math.min(nextStart, maxDur)));
    const e = round1(Math.max(0, Math.min(nextEnd, maxDur)));
    setStart(s);
    setEnd(e);
    setStartInput(fmtSec(s));
    setEndInput(fmtSec(e));
  };

  const rangeError = useMemo(() => {
    if (maxDur < MIN_SPAN) return t("音频时长不足 3 秒，无法选段重做");
    if (!Number.isFinite(start) || !Number.isFinite(end)) return t("请指定有效的重做起止时间");
    if (start < 0) return t("开始时间不能小于 0 秒");
    if (end > maxDur + 0.01) return t("结束时间不能超过歌曲总时长");
    if (end <= start) return t("结束时间必须大于开始时间");
    const span = end - start;
    if (span < MIN_SPAN - 0.001) return t("选段时长不能少于 3 秒");
    if (span > MAX_SPAN + 0.001) return t("选段时长不能超过 60 秒");
    return "";
  }, [start, end, maxDur]);

  const span = Math.max(0, round1(end - start));

  const timeFromClientX = (clientX) => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || maxDur <= 0) return 0;
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return ratio * maxDur;
  };

  const startDrag = (mode, e) => {
    if (maxDur < MIN_SPAN || running) return;
    e.preventDefault();
    e.stopPropagation();
    trackRef.current?.setPointerCapture?.(e.pointerId);
    dragRef.current = {
      mode,
      originX: e.clientX,
      originStart: start,
      originEnd: end,
    };
  };

  const onPointerMove = (e) => {
    const drag = dragRef.current;
    if (!drag || maxDur <= 0) return;
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return;

    if (drag.mode === "move") {
      const deltaSec = ((e.clientX - drag.originX) / rect.width) * maxDur;
      const len = drag.originEnd - drag.originStart;
      const nextS = Math.max(0, Math.min(maxDur - len, drag.originStart + deltaSec));
      applyRange(nextS, nextS + len);
      return;
    }

    const xSec = timeFromClientX(e.clientX);
    if (drag.mode === "start") {
      const minS = Math.max(0, drag.originEnd - MAX_SPAN);
      const maxS = Math.max(0, drag.originEnd - MIN_SPAN);
      applyRange(Math.max(minS, Math.min(maxS, xSec)), drag.originEnd);
    } else if (drag.mode === "end") {
      const minE = Math.min(maxDur, drag.originStart + MIN_SPAN);
      const maxE = Math.min(maxDur, drag.originStart + MAX_SPAN);
      applyRange(drag.originStart, Math.max(minE, Math.min(maxE, xSec)));
    }
  };

  const endDrag = () => {
    dragRef.current = null;
  };

  const onTrackClick = (e) => {
    if (maxDur < MIN_SPAN || running || dragRef.current) return;
    const xSec = timeFromClientX(e.clientX);
    const distS = Math.abs(xSec - start);
    const distE = Math.abs(xSec - end);
    if (distS <= distE) {
      const minS = Math.max(0, end - MAX_SPAN);
      const maxS = Math.max(0, end - MIN_SPAN);
      applyRange(Math.max(minS, Math.min(maxS, xSec)), end);
    } else {
      const minE = Math.min(maxDur, start + MIN_SPAN);
      const maxE = Math.min(maxDur, start + MAX_SPAN);
      applyRange(start, Math.max(minE, Math.min(maxE, xSec)));
    }
  };

  const nudgeHandle = (which, e) => {
    const step = e.shiftKey ? 2 : 0.5;
    let delta = 0;
    if (e.key === "ArrowLeft") delta = -step;
    else if (e.key === "ArrowRight") delta = step;
    else return;
    e.preventDefault();
    if (which === "start") {
      const minS = Math.max(0, end - MAX_SPAN);
      const maxS = Math.max(0, end - MIN_SPAN);
      applyRange(Math.max(minS, Math.min(maxS, start + delta)), end);
    } else {
      const minE = Math.min(maxDur, start + MIN_SPAN);
      const maxE = Math.min(maxDur, start + MAX_SPAN);
      applyRange(start, Math.max(minE, Math.min(maxE, end + delta)));
    }
  };

  const handleStartInput = (val) => {
    setStartInput(val);
    const n = Number(val);
    if (val.trim() !== "" && Number.isFinite(n)) setStart(n);
  };

  const handleEndInput = (val) => {
    setEndInput(val);
    const n = Number(val);
    if (val.trim() !== "" && Number.isFinite(n)) setEnd(n);
  };

  const leftPct = maxDur > 0 ? Math.max(0, Math.min(100, (start / maxDur) * 100)) : 0;
  const rightPct = maxDur > 0 ? Math.max(leftPct, Math.min(100, (end / maxDur) * 100)) : 0;
  const playPct = maxDur > 0 ? Math.max(0, Math.min(100, (currentTime / maxDur) * 100)) : 0;
  const progress = Math.max(0, Math.min(100, Math.round(job?.job?.progress || 0)));

  return (
    <section className="repaint-panel" aria-label={t("重做一段")}>
      <header className="stems-header">
        <div className="stems-title">
          <Scissors size={16} />
          <strong>{t("重做一段")}</strong>
          {song?.title ? <span>{song.title}</span> : null}
        </div>
        {onClose ? (
          <button type="button" className="icon-button stems-close" aria-label={t("关闭")} onClick={onClose}>
            <X size={15} />
          </button>
        ) : null}
      </header>

      {serviceReady && !aceInstalled ? (
        <div className="stems-gate">
          <ModelGate modelIds={["music.ace"]} onInstalled={onModelsChanged} />
        </div>
      ) : null}

      <div className="repaint-range-section">
        <div
          ref={trackRef}
          className="repaint-wave-track"
          onClick={onTrackClick}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
        >
          <div className="repaint-wave-bars" aria-hidden="true">
            {heights.map((h, i) => {
              const pct = (i / heights.length) * 100;
              const inRange = pct >= leftPct && pct <= rightPct;
              return <i key={i} style={{ height: `${h * 100}%` }} className={inRange ? "is-selected" : ""} />;
            })}
          </div>
          <div className="repaint-mask is-left" style={{ width: `${leftPct}%` }} aria-hidden="true" />
          <div className="repaint-mask is-right" style={{ width: `${100 - rightPct}%` }} aria-hidden="true" />
          <div
            className="repaint-selection"
            style={{ left: `${leftPct}%`, width: `${Math.max(0, rightPct - leftPct)}%` }}
            onPointerDown={(e) => startDrag("move", e)}
            onClick={(e) => e.stopPropagation()}
          />
          <button
            type="button"
            className="repaint-handle is-start"
            style={{ left: `${leftPct}%` }}
            role="slider"
            aria-label={t("选段开始时间")}
            aria-valuemin={0}
            aria-valuemax={Math.round(maxDur)}
            aria-valuenow={round1(start)}
            disabled={running}
            onPointerDown={(e) => startDrag("start", e)}
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => nudgeHandle("start", e)}
          />
          <button
            type="button"
            className="repaint-handle is-end"
            style={{ left: `${rightPct}%` }}
            role="slider"
            aria-label={t("选段结束时间")}
            aria-valuemin={0}
            aria-valuemax={Math.round(maxDur)}
            aria-valuenow={round1(end)}
            disabled={running}
            onPointerDown={(e) => startDrag("end", e)}
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => nudgeHandle("end", e)}
          />
          {maxDur > 0 ? <span className="repaint-playhead" style={{ left: `${playPct}%` }} aria-hidden="true" /> : null}
        </div>

        <div className="repaint-time-row">
          <div className="repaint-sec-inputs">
            <label className="repaint-sec-field">
              <span>{t("开始")}</span>
              <input
                type="number"
                step="0.5"
                min="0"
                max={fmtSec(maxDur)}
                value={startInput}
                disabled={running}
                onChange={(e) => handleStartInput(e.target.value)}
                onBlur={() => setStartInput(fmtSec(start))}
              />
              <em>{t("秒")}</em>
            </label>
            <label className="repaint-sec-field">
              <span>{t("结束")}</span>
              <input
                type="number"
                step="0.5"
                min="0"
                max={fmtSec(maxDur)}
                value={endInput}
                disabled={running}
                onChange={(e) => handleEndInput(e.target.value)}
                onBlur={() => setEndInput(fmtSec(end))}
              />
              <em>{t("秒")}</em>
            </label>
            <span className={rangeError ? "repaint-span is-invalid" : "repaint-span"}>
              {t("已选 {sec} 秒", { sec: fmtSec(span) })}
              {maxDur > 0 ? ` / ${formatDuration(maxDur)}` : ""}
            </span>
          </div>

          <button
            type="button"
            className="button button-secondary repaint-preview-btn"
            disabled={Boolean(rangeError) || maxDur <= 0}
            onClick={() => (isRangePlaying ? onStopPreview?.() : onPreviewRange?.(start, end))}
          >
            {isRangePlaying ? <Pause size={14} weight="fill" /> : <Play size={14} weight="fill" />}
            <span>{isRangePlaying ? t("停止试听") : t("试听选段")}</span>
          </button>
        </div>

        {rangeError ? <p className="repaint-validation">{rangeError}</p> : null}
      </div>

      {isInstrumental ? (
        <p className="repaint-instrumental-note">{t("纯音乐将保持纯器乐风格重做所选段落")}</p>
      ) : (
        <div className="repaint-lyrics-group">
          <label htmlFor="repaint-lyrics-input" className="repaint-sub-label">
            {t("整首歌词（改哪句就唱哪句）")}
          </label>
          <textarea
            id="repaint-lyrics-input"
            className="repaint-lyrics-input"
            value={lyrics}
            disabled={running}
            onChange={(e) => setLyrics(e.target.value)}
          />
        </div>
      )}

      {running ? (
        <div className="stems-progress">
          <div className="stems-progress-row">
            <span>{job?.job?.label || t("正在重做选段…")}</span>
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

      <div className="repaint-footer">
        <p className="repaint-hint">{t("先试听，让选段正好盖住要改的那几句。每次生成都不同，不满意可以再来一次")}</p>

        <button
          type="button"
          className="button button-primary repaint-submit-btn"
          disabled={!serviceReady || !aceInstalled || running || Boolean(rangeError)}
          onClick={() =>
            onStart?.({
              start: round1(start),
              end: round1(end),
              lyrics: isInstrumental ? "[instrumental]" : lyrics,
            })
          }
        >
          <Sparkle size={15} weight="fill" />
          <span>{running ? t("正在重做…") : t("生成重做版本")}</span>
        </button>
      </div>

      <ErrorMessage text={error} />
    </section>
  );
}
