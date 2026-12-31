import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CaretDown,
  ChatCircleDots,
  DownloadSimple,
  FileText,
  FilmStrip,
  MusicNotes,
  MusicNotesPlus,
  Scissors,
  SlidersHorizontal,
  Sparkle,
  Timer,
  UploadSimple,
} from "@phosphor-icons/react";
import { api, fileUrl, formatDuration, saveResult } from "../api";
import { AccompanyPanel } from "../components/AccompanyPanel";
import { ModelGate } from "../components/ModelGate";
import { ModelPicker } from "../components/ModelPicker";
import { PresetBar } from "../components/PresetBar";
import { PromptBox } from "../components/PromptBox";
import { RepaintPanel } from "../components/RepaintPanel";
import { StylePicker } from "../components/StylePicker";
import { StemsPanel } from "../components/StemsPanel";
import { ErrorMessage } from "../components/ErrorMessage";
import { Welcome } from "../components/Welcome";
import { MUSIC_EXAMPLES } from "../examples";
import { useModels } from "../hooks/useModels";
import { useTaskModel } from "../hooks/useTaskModel";
import { Toast, useToast } from "../components/Toast";
import { ExportDialog } from "../components/ExportDialog";
import { JobOverlay } from "../components/JobOverlay";
import { MusicPlayer } from "../components/MusicPlayer";
import {
  defaultMusicStyles,
  MUSIC_MAX_STYLES,
  MUSIC_MODES,
  MUSIC_VOCAL_STYLES,
  VISUAL_STYLES,
} from "../data";
import { useAudioPlayer } from "../hooks/useAudioPlayer";
import { useJob } from "../hooks/useJob";
import { t, useLanguage } from "../i18n";
import "../styles/music.css";

const MODE_ICONS = { prompt: ChatCircleDots, lyrics: FileText, instrumental: MusicNotes };
const DURATIONS = [60, 120, 180, 240];
const LYRICS_LANGUAGES = [
  { id: "", label: "自动", translate: true },
  { id: "zh", label: "中文" },
  { id: "en", label: "English" },
  { id: "fr", label: "Français" },
];
const ARRANGEMENT_MAX = 300;

function estimate(engine, mode, duration, text) {
  if (engine === "chinese" && mode !== "instrumental") {
    const lines = text.split("\n").filter((l) => l.trim() && !l.trim().startsWith("[")).length;
    return 25 + 7 * Math.max(mode === "prompt" ? 20 : 8, lines);
  }
  return 15 + 0.65 * duration + (mode === "prompt" ? 15 : 0);
}

export function MusicPage({ active = true, features, serviceReady, onModelsChanged }) {
  const [uiLang] = useLanguage();
  const [mode, setMode] = useState("prompt");
  // Unedited modes fall back to the default text in the current UI language.
  const [texts, setTexts] = useState({});
  const [arrangement, setArrangement] = useState("");
  const [customStyles, setCustomStyles] = useState(null);
  const [language, setLanguage] = useState("");
  const [duration, setDuration] = useState(120);
  const [visual, setVisual] = useState("flow");
  const [song, setSong] = useState(null);
  const [recent, setRecent] = useState([]);
  const [stemsItems, setStemsItems] = useState([]);
  const [stemsOpen, setStemsOpen] = useState(false);
  const [stemsDismissedId, setStemsDismissedId] = useState(null);
  const [importStemsOpen, setImportStemsOpen] = useState(false);
  const [importSource, setImportSource] = useState(null);
  const [activeStemsItem, setActiveStemsItem] = useState(null);
  const [stemsError, setStemsError] = useState("");
  const [stopStemsSignal, setStopStemsSignal] = useState(0);
  const stemsTargetRef = useRef(null);
  const [accompanyItems, setAccompanyItems] = useState([]);
  const [accompanyOpen, setAccompanyOpen] = useState(false);
  const [accompanySource, setAccompanySource] = useState(null);
  const [accompanyStyles, setAccompanyStyles] = useState([]);
  const [accompanyStyleText, setAccompanyStyleText] = useState("");
  const [accompanyParts, setAccompanyParts] = useState(["drums", "bass", "other"]);
  const [activeAccompanyItem, setActiveAccompanyItem] = useState(null);
  const [accompanyError, setAccompanyError] = useState("");
  const [toolsMenuOpen, setToolsMenuOpen] = useState(false);
  const toolsMenuRef = useRef(null);
  const [repaintOpen, setRepaintOpen] = useState(false);
  const [repaintError, setRepaintError] = useState("");
  const [repaintRange, setRepaintRange] = useState(null);
  const [compareMode, setCompareMode] = useState("new");
  const [exportState, setExportState] = useState({ open: false });
  const [error, setError] = useState("");
  const toast = useToast();

  const styles = customStyles ?? defaultMusicStyles(uiLang);

  const save = async (id, file, title) => {
    try {
      toast.show(await saveResult(id, file, title));
    } catch (e) {
      setError(e.message);
    }
  };

  const feature = (id) => features.find((f) => f.id === id);
  const writerReady = feature("music.writer")?.ready;
  const { models, tasks } = useModels(onModelsChanged);
  const stemsInstalled = Boolean(models.find((m) => m.id === "music.stems")?.installed);
  const aceInstalled = Boolean(models.find((m) => m.id === "music.ace")?.installed);
  const magentaInstalled = Boolean(models.find((m) => m.id === "music.magenta")?.installed);

  // YuE2 only sings Chinese/English: hide it for instrumentals and French lyrics,
  // temporarily falling back to ACE-Step without overwriting the user's saved model.
  const allowYue2 = mode !== "instrumental" && language !== "fr";
  const options = (tasks["music.generate"] || []).filter((o) => allowYue2 || o.model !== "music.yue2");
  const [model, setModel] = useTaskModel("music.generate", tasks["music.generate"]);
  const chosen =
    options.find((o) => o.model === model?.model) ||
    options.find((o) => o.model === "music.ace" && o.supported) ||
    options.find((o) => o.supported) ||
    null;

  const modeInfo = MUSIC_MODES.find((m) => m.id === mode);
  const text = texts[mode] ?? t(modeInfo.defaultValue);
  const effectiveEngine = chosen?.model === "music.yue2" ? "chinese" : "standard";

  const loadRecent = useCallback(async () => {
    try {
      const { items } = await api.library("music");
      const songs = items.filter((i) => i.task === "generate" || i.task === "repaint");
      const stems = items.filter((i) => i.task === "stems" && i.result?.stems);
      const accompanies = items.filter((i) => i.task === "accompany" && i.result?.audio);
      setRecent(songs);
      setStemsItems(stems);
      setAccompanyItems(accompanies);
      setSong((c) => (c && !songs.some((i) => i.id === c.id) ? null : c)); // deleted in the library
      setActiveStemsItem((c) => (c && !stems.some((i) => i.id === c.id) ? null : c));
      setActiveAccompanyItem((c) => (c && !accompanies.some((i) => i.id === c.id) ? null : c));
      return { songs, stems, accompanies };
    } catch {
      /* service not ready yet */
      return null;
    }
  }, []);

  useEffect(() => {
    if (serviceReady && active) loadRecent();
  }, [serviceReady, active, loadRecent]);

  useEffect(() => {
    if (!toolsMenuOpen) return undefined;
    const onPointerDown = (e) => {
      if (toolsMenuRef.current && !toolsMenuRef.current.contains(e.target)) {
        setToolsMenuOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === "Escape") setToolsMenuOpen(false);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [toolsMenuOpen]);

  // Allow LibraryPage to re-open any stems or accompany result directly in MusicPage.
  useEffect(() => {
    const onOpenStems = async (e) => {
      const item = e.detail;
      if (!item?.id) return;
      const loaded = await loadRecent();
      const sourceSongId = item.params?.source?.library;
      const matchedSong = sourceSongId ? (loaded?.songs || recent).find((s) => s.id === sourceSongId) : null;
      setStemsError("");
      setAccompanyOpen(false);
      setActiveAccompanyItem(null);
      setToolsMenuOpen(false);
      setRepaintOpen(false);
      setRepaintRange(null);
      setCompareMode("new");
      if (matchedSong) {
        setImportStemsOpen(false);
        setActiveStemsItem(null);
        setSong(matchedSong);
        setStemsOpen(true);
      } else {
        setSong(null);
        setImportStemsOpen(true);
        setActiveStemsItem(item);
        setStemsOpen(false);
      }
    };
    const onOpenAccompany = async (e) => {
      const item = e.detail;
      if (!item?.id) return;
      await loadRecent();
      setSong(null);
      setImportStemsOpen(false);
      setActiveStemsItem(null);
      setStemsOpen(false);
      setRepaintOpen(false);
      setRepaintRange(null);
      setToolsMenuOpen(false);
      setAccompanyError("");
      if (Array.isArray(item.params?.styles)) setAccompanyStyles(item.params.styles.slice(0, MUSIC_MAX_STYLES));
      if (typeof item.params?.style === "string") setAccompanyStyleText(item.params.style.slice(0, 200));
      if (Array.isArray(item.params?.parts) && item.params.parts.length) setAccompanyParts(item.params.parts);
      setActiveAccompanyItem(item);
      setAccompanyOpen(true);
    };
    window.addEventListener("toplocal:open-stems", onOpenStems);
    window.addEventListener("toplocal:open-accompany", onOpenAccompany);
    return () => {
      window.removeEventListener("toplocal:open-stems", onOpenStems);
      window.removeEventListener("toplocal:open-accompany", onOpenAccompany);
    };
  }, [loadRecent, recent]);

  const generation = useJob((finished) => {
    if (finished.status === "done") {
      setImportStemsOpen(false);
      setActiveStemsItem(null);
      setStemsOpen(false);
      setAccompanyOpen(false);
      setActiveAccompanyItem(null);
      setToolsMenuOpen(false);
      setRepaintOpen(false);
      setRepaintRange(null);
      setRepaintError("");
      setCompareMode("new");
      setSong(finished);
      loadRecent();
    } else if (finished.status === "error") {
      setError(finished.error || t("生成失败"));
    }
  });

  const repaintJob = useJob((finished) => {
    if (finished.status === "done") {
      setRepaintError("");
      setRepaintOpen(false);
      setRepaintRange(null);
      setImportStemsOpen(false);
      setActiveStemsItem(null);
      setStemsOpen(false);
      setAccompanyOpen(false);
      setActiveAccompanyItem(null);
      setToolsMenuOpen(false);
      setCompareMode("new");
      setSong(finished);
      loadRecent();
    } else if (finished.status === "error") {
      setRepaintError(finished.error || t("重做失败"));
    }
  });

  const stemsJob = useJob((finished) => {
    const target = stemsTargetRef.current;
    stemsTargetRef.current = null;
    if (finished.status === "done") {
      setStemsError("");
      setAccompanyOpen(false);
      setActiveAccompanyItem(null);
      setRepaintOpen(false);
      setRepaintRange(null);
      if (target?.type === "import") {
        setActiveStemsItem(finished);
      } else {
        setStemsOpen(true);
      }
      loadRecent();
    } else if (finished.status === "error") {
      setStemsError(finished.error || t("分轨失败"));
    }
  });

  const accompanyJob = useJob((finished) => {
    if (finished.status === "done") {
      setAccompanyError("");
      setImportStemsOpen(false);
      setActiveStemsItem(null);
      setStemsOpen(false);
      setRepaintOpen(false);
      setRepaintRange(null);
      setActiveAccompanyItem(finished);
      setAccompanyOpen(true);
      loadRecent();
    } else if (finished.status === "error") {
      setAccompanyError(finished.error || t("配伴奏失败"));
    }
  });

  const exporter = useJob((finished) =>
    setExportState((s) => ({ ...s, status: finished.status, progress: 100, label: finished.error || "", result: finished })),
  );

  useEffect(() => {
    if (exporter.job && exportState.open && exporter.running) {
      setExportState((s) => ({ ...s, progress: Math.round(exporter.job.progress), label: exporter.job.label }));
    }
  }, [exporter.job, exporter.running, exportState.open]);

  const parentSong = useMemo(
    () => (song?.task === "repaint" && song.result?.parent ? recent.find((s) => s.id === song.result.parent) || null : null),
    [song, recent],
  );
  const activeCompare = parentSong && !repaintOpen ? compareMode : "new";
  const displaySong = activeCompare === "original" && parentSong ? parentSong : song;

  const audioSrc = useMemo(() => (displaySong?.result?.audio ? fileUrl(displaySong.id, displaySong.result.audio) : ""), [displaySong]);
  const player = useAudioPlayer(audioSrc, 0);

  const pauseMainPlayer = useCallback(() => {
    if (player.isPlaying) player.pause();
  }, [player]);

  const stopStemPlayback = useCallback(() => {
    setStopStemsSignal((n) => n + 1);
  }, []);

  const switchCompare = (nextMode) => {
    if (nextMode === compareMode || !parentSong) return;
    stopStemPlayback();
    player.preservePosition();
    setCompareMode(nextMode);
  };

  const blocked = !chosen?.installed || (mode === "prompt" && !writerReady);
  const blockedReason = !serviceReady
    ? t("正在连接本地引擎")
    : !chosen?.installed
      ? t("先下载所选模型")
      : mode === "prompt" && !writerReady
        ? t("一句话写歌需要先下载写作助手")
        : "";

  const start = async () => {
    setError("");
    const submitStyles = (mode === "instrumental" ? styles.filter((s) => !MUSIC_VOCAL_STYLES.includes(s)) : styles).slice(
      0,
      MUSIC_MAX_STYLES,
    );
    try {
      await generation.submit("music", "generate", {
        mode,
        text,
        styles: submitStyles,
        arrangement: mode === "lyrics" ? arrangement.trim() : "",
        language: mode === "instrumental" ? "" : language,
        duration,
        engine: effectiveEngine,
        model: chosen?.model,
      });
    } catch (e) {
      setError(e.message);
    }
  };

  // Examples only fill in the form; the user starts the generation.
  const fillExample = (ex) => {
    setMode(ex.mode);
    setTexts((prev) => ({ ...prev, [ex.mode]: t(ex.prompt) }));
    if (ex.styles.length) setCustomStyles(ex.styles.slice(0, MUSIC_MAX_STYLES));
    setError("");
  };

  const startExport = async () => {
    const target = displaySong || song;
    if (!target) return;
    setExportState({ open: true, status: "running", progress: 0, label: t("正在准备"), result: null });
    try {
      await exporter.submit("music", "export-video", { source: target.id, visual });
    } catch (e) {
      setExportState({ open: true, status: "error", progress: 0, label: e.message });
    }
  };

  const selectSong = (nextSong) => {
    setSong(nextSong);
    setImportStemsOpen(false);
    setActiveStemsItem(null);
    setStemsOpen(false);
    setStemsDismissedId(null);
    setStemsError("");
    setAccompanyOpen(false);
    setActiveAccompanyItem(null);
    setAccompanyError("");
    setToolsMenuOpen(false);
    setRepaintOpen(false);
    setRepaintRange(null);
    setRepaintError("");
    setCompareMode("new");
  };

  const openRepaint = () => {
    if (!song) return;
    if (repaintOpen) {
      setRepaintOpen(false);
      setRepaintRange(null);
      return;
    }
    const target = compareMode === "original" && parentSong ? parentSong : song;
    if (target !== song) {
      setSong(target);
      setCompareMode("new");
    }
    setImportStemsOpen(false);
    setActiveStemsItem(null);
    setStemsOpen(false);
    setStemsDismissedId(target.id);
    setAccompanyOpen(false);
    setActiveAccompanyItem(null);
    setToolsMenuOpen(false);
    setRepaintError("");
    setRepaintOpen(true);
  };

  const startRepaint = async ({ start: s, end: e, lyrics: editedLyrics }) => {
    if (!song || !aceInstalled || repaintJob.running) return;
    const file = song.result?.wav || song.result?.audio;
    if (!file) return;
    setRepaintError("");
    player.pause();
    try {
      await repaintJob.submit("music", "repaint", {
        source: { library: song.id, file },
        sourceName: song.title || "",
        start: s,
        end: e,
        lyrics: editedLyrics,
      });
    } catch (err) {
      setRepaintError(err.message);
    }
  };

  const songStems = useMemo(
    () => (song ? stemsItems.find((s) => s.params?.source?.library === song.id) || null : null),
    [song, stemsItems],
  );

  // Standalone stems (from uploaded audio) appear in the recent strip so users can reopen them.
  const standaloneStems = useMemo(() => {
    const songIds = new Set(recent.map((s) => s.id));
    return stemsItems.filter((s) => !s.params?.source?.library || !songIds.has(s.params.source.library));
  }, [recent, stemsItems]);

  const startSongStems = async () => {
    if (!song) return;
    setStemsError("");
    setRepaintOpen(false);
    setRepaintRange(null);
    setAccompanyOpen(false);
    setActiveAccompanyItem(null);
    setToolsMenuOpen(false);
    setImportStemsOpen(false);
    setActiveStemsItem(null);
    setStemsDismissedId(null);
    setStemsOpen(true);
    if (!stemsInstalled || stemsJob.running) return;
    const file = song.result?.wav || song.result?.audio;
    if (!file) return;
    stemsTargetRef.current = { type: "song", songId: song.id };
    try {
      await stemsJob.submit("music", "stems", {
        source: { library: song.id, file },
        sourceName: song.title || "",
      });
    } catch (e) {
      stemsTargetRef.current = null;
      setStemsError(e.message);
    }
  };

  const startImportStems = async () => {
    if (!importSource?.upload || !stemsInstalled || stemsJob.running) return;
    setStemsError("");
    stemsTargetRef.current = { type: "import" };
    try {
      await stemsJob.submit("music", "stems", {
        source: { upload: importSource.upload },
        sourceName: importSource.name || "",
      });
    } catch (e) {
      stemsTargetRef.current = null;
      setStemsError(e.message);
    }
  };

  const openImportStems = () => {
    setToolsMenuOpen(false);
    setImportStemsOpen((open) => {
      if (!open) {
        setRepaintOpen(false);
        setRepaintRange(null);
        setAccompanyOpen(false);
        setActiveAccompanyItem(null);
        setStemsOpen(false);
      } else {
        setActiveStemsItem(null);
      }
      return !open;
    });
    setStemsError("");
  };

  const openStandaloneStems = (item) => {
    setSong(null);
    setImportStemsOpen(true);
    setActiveStemsItem(item);
    setStemsOpen(false);
    setAccompanyOpen(false);
    setActiveAccompanyItem(null);
    setToolsMenuOpen(false);
    setRepaintOpen(false);
    setRepaintRange(null);
    setStemsError("");
  };

  const openAccompany = () => {
    setToolsMenuOpen(false);
    setAccompanyOpen((open) => {
      if (!open) {
        setImportStemsOpen(false);
        setActiveStemsItem(null);
        setStemsOpen(false);
        if (song) setStemsDismissedId(song.id);
        setRepaintOpen(false);
        setRepaintRange(null);
      } else {
        setActiveAccompanyItem(null);
      }
      return !open;
    });
    setAccompanyError("");
  };

  const openAccompanyItem = (item) => {
    setSong(null);
    setImportStemsOpen(false);
    setActiveStemsItem(null);
    setStemsOpen(false);
    setRepaintOpen(false);
    setRepaintRange(null);
    setToolsMenuOpen(false);
    setAccompanyError("");
    if (Array.isArray(item.params?.styles)) setAccompanyStyles(item.params.styles.slice(0, MUSIC_MAX_STYLES));
    if (typeof item.params?.style === "string") setAccompanyStyleText(item.params.style.slice(0, 200));
    if (Array.isArray(item.params?.parts) && item.params.parts.length) setAccompanyParts(item.params.parts);
    setActiveAccompanyItem(item);
    setAccompanyOpen(true);
  };

  const startAccompany = async (overrideSource) => {
    const src = overrideSource || accompanySource;
    if (!src || !magentaInstalled || accompanyJob.running || !accompanyParts.length) return;
    const sourceRef = src.upload ? { upload: src.upload } : src.library ? { library: src.library, file: src.file } : src;
    setAccompanyError("");
    pauseMainPlayer();
    stopStemPlayback();
    try {
      await accompanyJob.submit("music", "accompany", {
        source: sourceRef,
        sourceName: src.name || activeAccompanyItem?.params?.sourceName || "",
        style: accompanyStyleText.trim().slice(0, 200),
        styles: accompanyStyles.slice(0, MUSIC_MAX_STYLES),
        parts: accompanyParts,
      });
    } catch (e) {
      setAccompanyError(e.message);
    }
  };

  const runningForSong = stemsJob.running && stemsTargetRef.current?.type === "song" && stemsTargetRef.current?.songId === song?.id;
  const runningForImport = stemsJob.running && stemsTargetRef.current?.type === "import";
  const showRepaint = Boolean(song && repaintOpen && !importStemsOpen && !accompanyOpen);
  const showSongStems = Boolean(
    song && !importStemsOpen && !accompanyOpen && !repaintOpen && (stemsOpen || runningForSong || (songStems && stemsDismissedId !== song.id)),
  );
  const showImportStems = Boolean(importStemsOpen && !accompanyOpen);
  const showAccompany = Boolean(accompanyOpen);
  const highlightRange = showRepaint && repaintRange ? repaintRange : song?.result?.range || null;

  const presetValues = useMemo(
    () => ({
      styles,
      duration,
      language,
      model: chosen?.model || "",
      arrangement,
    }),
    [styles, duration, language, chosen?.model, arrangement],
  );

  const applyPreset = (v) => {
    if (!v) return;
    if (Array.isArray(v.styles)) setCustomStyles(v.styles.slice(0, MUSIC_MAX_STYLES));
    if (typeof v.duration === "number" && DURATIONS.includes(v.duration)) setDuration(v.duration);
    if (typeof v.language === "string") setLanguage(v.language);
    if (typeof v.model === "string" && v.model) setModel(v.model);
    if (typeof v.arrangement === "string") setArrangement(v.arrangement.slice(0, ARRANGEMENT_MAX));
  };

  const expected = Math.round(estimate(effectiveEngine, mode, duration, text));

  return (
    <div className="studio music-page">
      <aside className="composer-panel" aria-label={t("歌曲创作")}>
        <div className="mode-switch" role="tablist" aria-label={t("创作方式")}>
          {MUSIC_MODES.map((m) => {
            const Icon = MODE_ICONS[m.id];
            return (
              <button
                key={m.id}
                type="button"
                role="tab"
                aria-selected={mode === m.id}
                className={mode === m.id ? "mode-item is-active" : "mode-item"}
                onClick={() => setMode(m.id)}
              >
                <Icon size={16} />
                <span>{t(m.label)}</span>
              </button>
            );
          })}
        </div>

        <PresetBar module="music" values={presetValues} onApply={applyPreset} />

        <PromptBox
          id="song-text"
          label={t(modeInfo.inputLabel)}
          value={text}
          onChange={(v) => setTexts((prev) => ({ ...prev, [mode]: v }))}
          maxLength={modeInfo.maxLength}
          placeholder={t(modeInfo.placeholder)}
          tall={mode === "lyrics"}
          polish={mode === "lyrics" ? null : { ready: writerReady, params: { target: "music" } }}
          onError={setError}
        />

        {mode === "lyrics" ? (
          <div className="field-group">
            <label htmlFor="song-arrangement" className="field-label">{t("编曲描述（可选）")}</label>
            <div className="arrangement-card">
              <textarea
                id="song-arrangement"
                className="arrangement-input"
                maxLength={ARRANGEMENT_MAX}
                value={arrangement}
                placeholder={t("例如：中速 95 BPM，吉他与温暖鼓点，深夜氛围，沙哑男声")}
                onChange={(e) => setArrangement(e.target.value)}
              />
              <div className="arrangement-bar">
                <span className="prompt-count">
                  {arrangement.length} / {ARRANGEMENT_MAX}
                </span>
              </div>
            </div>
          </div>
        ) : null}

        <StylePicker
          value={styles}
          onChange={setCustomStyles}
          hideVocal={mode === "instrumental"}
          language={uiLang}
          max={MUSIC_MAX_STYLES}
        />

        {mode !== "instrumental" ? (
          <div className="field-group music-lang-row">
            <span className="field-label">{t("歌词语言")}</span>
            <div className="music-lang-pills" role="radiogroup" aria-label={t("歌词语言")}>
              {LYRICS_LANGUAGES.map((l) => (
                <button
                  key={l.id || "auto"}
                  type="button"
                  role="radio"
                  aria-checked={language === l.id}
                  className={language === l.id ? "is-active" : ""}
                  onClick={() => setLanguage(l.id)}
                >
                  {l.translate ? t(l.label) : l.label}
                </button>
              ))}
            </div>
          </div>
        ) : null}

        <div className={effectiveEngine === "standard" ? "field-row" : ""}>
          <div className="field-group">
            <span className="field-label">{t("模型")}</span>
            <ModelPicker compact={effectiveEngine === "standard"} options={options} value={chosen} onChange={setModel} models={models} />
          </div>
          {effectiveEngine === "standard" ? (
            <div className="field-group">
              <label htmlFor="song-duration" className="field-label">{t("时长")}</label>
              <div className="select-wrap">
                <Timer size={17} />
                <select id="song-duration" value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
                  {DURATIONS.map((d) => (
                    <option key={d} value={d}>{t("{n} 分钟", { n: d / 60 })}</option>
                  ))}
                </select>
              </div>
            </div>
          ) : null}
        </div>

        {serviceReady ? <ModelGate modelIds={[chosen?.model, mode === "prompt" ? "llm.writer" : null]} onInstalled={onModelsChanged} /> : null}
        <div className="composer-footer">
          <button
            type="button"
            className="generate-button"
            disabled={!serviceReady || generation.running || blocked || !text.trim()}
            onClick={start}
          >
            <Sparkle size={20} weight="fill" />
            <span>{generation.running ? t("正在生成…") : t("生成歌曲")}</span>
          </button>
          <p className="generate-note">
            {blockedReason || t("预计约 {time}，全部在本机完成", { time: formatDuration(expected) })}
          </p>
          <ErrorMessage text={error} />
        </div>
      </aside>

      <main className="studio-stage">
        <MusicPlayer
          song={displaySong}
          player={player}
          onPlay={stopStemPlayback}
          compare={parentSong && !showRepaint ? { active: activeCompare, onChange: switchCompare, range: song.result?.range } : null}
          highlightRange={highlightRange}
          overlay={<JobOverlay job={generation} />}
          visual={{ visuals: VISUAL_STYLES, visual, onVisualChange: setVisual }}
          empty={
            <Welcome
              title="写一首歌"
              subtitle="一句话、自己的歌词或纯音乐，都能生成完整的歌曲。"
              examples={MUSIC_EXAMPLES}
              kind="music"
              onPick={fillExample}
            />
          }
        />

        {song ? (
          <div className="song-actions">
            <button
              type="button"
              className="button button-secondary"
              disabled={!displaySong}
              onClick={() => save(displaySong.id, displaySong.result.audio, displaySong.title)}
            >
              <DownloadSimple size={18} /> {t("下载音频")}
            </button>
            <button type="button" className="button button-secondary" disabled={!displaySong} onClick={startExport}>
              <FilmStrip size={18} /> {t("导出动效视频")}
            </button>
            <button
              type="button"
              className={repaintOpen ? "button button-secondary is-active-action" : "button button-secondary"}
              disabled={!song}
              onClick={openRepaint}
            >
              <Scissors size={18} /> {repaintJob.running ? t("正在重做…") : t("重做一段")}
            </button>
            <button
              type="button"
              className="button button-secondary"
              disabled={!song || runningForSong}
              onClick={
                songStems
                  ? () => {
                      setRepaintOpen(false);
                      setRepaintRange(null);
                      setImportStemsOpen(false);
                      setAccompanyOpen(false);
                      setActiveAccompanyItem(null);
                      setToolsMenuOpen(false);
                      setStemsDismissedId(null);
                      setStemsOpen(true);
                    }
                  : startSongStems
              }
            >
              <SlidersHorizontal size={18} /> {runningForSong ? t("正在分轨…") : t("分轨")}
            </button>
            <div className="audio-tools-menu stems-import-inline" ref={toolsMenuRef}>
              <button
                type="button"
                className={
                  toolsMenuOpen || showImportStems || showAccompany
                    ? "stems-import-trigger is-active"
                    : "stems-import-trigger"
                }
                aria-haspopup="menu"
                aria-expanded={toolsMenuOpen}
                onClick={() => setToolsMenuOpen((v) => !v)}
              >
                <UploadSimple size={15} />
                <span>{t("处理本地音频")}</span>
                <CaretDown size={13} />
              </button>
              {toolsMenuOpen ? (
                <div className="audio-tools-dropdown" role="menu">
                  <button
                    type="button"
                    role="menuitem"
                    className={showImportStems ? "is-active" : ""}
                    onClick={openImportStems}
                  >
                    <SlidersHorizontal size={15} />
                    <span>{t("导入歌曲分轨")}</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className={showAccompany ? "is-active" : ""}
                    onClick={openAccompany}
                  >
                    <MusicNotesPlus size={15} />
                    <span>{t("给我的录音配伴奏")}</span>
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        ) : (
          <div className="stems-import-bar">
            <button
              type="button"
              className={showImportStems ? "stems-import-trigger is-active" : "stems-import-trigger"}
              onClick={openImportStems}
            >
              <SlidersHorizontal size={15} /> {t("导入自己的歌分轨")}
            </button>
            <button
              type="button"
              className={showAccompany ? "stems-import-trigger is-active" : "stems-import-trigger"}
              onClick={openAccompany}
            >
              <MusicNotesPlus size={15} /> {t("给我的录音配伴奏")}
            </button>
          </div>
        )}

        {showRepaint ? (
          <RepaintPanel
            song={song}
            duration={player.duration || song.result?.duration || 0}
            currentTime={player.currentTime}
            isRangePlaying={player.isRangePlaying}
            onRangeChange={setRepaintRange}
            onPreviewRange={(s, e) => {
              stopStemPlayback();
              player.playRange(s, e);
            }}
            onStopPreview={player.pause}
            job={repaintJob}
            running={repaintJob.running}
            aceInstalled={aceInstalled}
            serviceReady={serviceReady}
            onModelsChanged={onModelsChanged}
            onStart={startRepaint}
            onClose={() => {
              setRepaintOpen(false);
              setRepaintRange(null);
            }}
            error={repaintError}
          />
        ) : null}

        {showSongStems ? (
          <StemsPanel
            stemsItem={songStems}
            title={song.title || t("未命名")}
            job={stemsJob}
            running={runningForSong}
            stemsInstalled={stemsInstalled}
            serviceReady={serviceReady}
            onModelsChanged={onModelsChanged}
            onStart={startSongStems}
            onDownload={save}
            onClose={() => {
              setStemsOpen(false);
              setStemsDismissedId(song.id);
            }}
            onPlayStart={pauseMainPlayer}
            stopSignal={stopStemsSignal}
            error={stemsError}
          />
        ) : null}

        {showImportStems ? (
          <StemsPanel
            importMode
            importSource={importSource}
            onImportSourceChange={(val) => {
              setImportSource(val);
              if (val) setActiveStemsItem(null);
            }}
            stemsItem={activeStemsItem}
            title={activeStemsItem?.title || importSource?.name || ""}
            job={stemsJob}
            running={runningForImport}
            stemsInstalled={stemsInstalled}
            serviceReady={serviceReady}
            onModelsChanged={onModelsChanged}
            onStart={startImportStems}
            onDownload={save}
            onClose={() => {
              setImportStemsOpen(false);
              setActiveStemsItem(null);
            }}
            onPlayStart={pauseMainPlayer}
            stopSignal={stopStemsSignal}
            error={stemsError}
          />
        ) : null}

        {showAccompany ? (
          <AccompanyPanel
            source={accompanySource}
            onSourceChange={(val) => {
              setAccompanySource(val);
              if (val) setActiveAccompanyItem(null);
            }}
            styles={accompanyStyles}
            onStylesChange={setAccompanyStyles}
            styleText={accompanyStyleText}
            onStyleTextChange={setAccompanyStyleText}
            parts={accompanyParts}
            onPartsChange={setAccompanyParts}
            resultItem={activeAccompanyItem}
            language={uiLang}
            job={accompanyJob}
            running={accompanyJob.running}
            magentaInstalled={magentaInstalled}
            serviceReady={serviceReady}
            onModelsChanged={onModelsChanged}
            onStart={startAccompany}
            onDownload={save}
            onClose={() => {
              setAccompanyOpen(false);
              setActiveAccompanyItem(null);
            }}
            onPlayStart={pauseMainPlayer}
            stopSignal={stopStemsSignal}
            error={accompanyError}
          />
        ) : null}

        {recent.length || standaloneStems.length || accompanyItems.length ? (
          <div className="recent-strip recent-strip-flat" aria-label={t("最近生成")}>
            <button
              type="button"
              className={song || activeStemsItem || activeAccompanyItem ? "recent-item recent-examples" : "recent-item recent-examples is-active"}
              onClick={() => selectSong(null)}
            >
              <strong><Sparkle size={14} weight="fill" /> {t("示例")}</strong>
              <span>{t("灵感和例子")}</span>
            </button>
            {recent.slice(0, 8).map((item) => (
              <button key={item.id} type="button" className={song?.id === item.id ? "recent-item is-active" : "recent-item"} onClick={() => selectSong(item)}>
                <strong>{item.title || t("未命名")}</strong>
                <span>{formatDuration(item.result?.duration)}</span>
              </button>
            ))}
            {standaloneStems.slice(0, 4).map((item) => (
              <button
                key={item.id}
                type="button"
                className={activeStemsItem?.id === item.id ? "recent-item recent-item-stems is-active" : "recent-item recent-item-stems"}
                onClick={() => openStandaloneStems(item)}
              >
                <strong><SlidersHorizontal size={13} /> {item.title || t("分轨")}</strong>
                <span>{t("分轨")}{item.result?.duration ? ` · ${formatDuration(item.result.duration)}` : ""}</span>
              </button>
            ))}
            {accompanyItems.slice(0, 4).map((item) => (
              <button
                key={item.id}
                type="button"
                className={activeAccompanyItem?.id === item.id ? "recent-item recent-item-stems is-active" : "recent-item recent-item-stems"}
                onClick={() => openAccompanyItem(item)}
              >
                <strong><MusicNotesPlus size={13} /> {item.title || t("配伴奏")}</strong>
                <span>{t("配伴奏")}{item.result?.duration ? ` · ${formatDuration(item.result.duration)}` : ""}</span>
              </button>
            ))}
          </div>
        ) : null}
      </main>

      <Toast message={toast.message} />

      <ExportDialog
        visuals={VISUAL_STYLES}
        visual={visual}
        onVisualChange={setVisual}
        onStart={startExport}
        exportState={{ ...exportState, progress: exportState.progress || 0 }}
        onClose={() => setExportState({ open: false })}
        onDownloadVideo={() => {
          const r = exportState.result;
          if (r?.result?.video) save(r.id, r.result.video, r.title);
        }}
      />
    </div>
  );
}
