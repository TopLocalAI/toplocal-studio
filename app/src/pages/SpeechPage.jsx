import { useCallback, useEffect, useMemo, useState } from "react";
import { DownloadSimple, Globe, MagicWand, Microphone, Sparkle, Subtitles, TextAa, UserSound, Waveform } from "@phosphor-icons/react";
import { api, fileUrl, formatDuration, saveResult, uploadFile } from "../api";
import { CleanPanel } from "../components/CleanPanel";
import { ErrorMessage } from "../components/ErrorMessage";
import { JobOverlay } from "../components/JobOverlay";
import { ModelGate } from "../components/ModelGate";
import { ModelPicker } from "../components/ModelPicker";
import { PresetBar } from "../components/PresetBar";
import { PromptBox } from "../components/PromptBox";
import { SourcePicker } from "../components/SourcePicker";
import { Toast, useToast } from "../components/Toast";
import { TranscriptEditor } from "../components/TranscriptEditor";
import { Welcome } from "../components/Welcome";
import { ASR_EXAMPLES, TTS_EXAMPLES } from "../examples";
import { useJob } from "../hooks/useJob";
import { useModels } from "../hooks/useModels";
import { useTaskModel } from "../hooks/useTaskModel";
import { t, useLanguage } from "../i18n";
import "../styles/music.css";
import "../styles/speech.css";

const ASR_LANGUAGES = [
  { id: "", name: "自动识别" },
  { id: "zh", name: "普通话" },
  { id: "yue", name: "粤语" },
  { id: "en", name: "英语" },
  { id: "fr", name: "法语" },
  { id: "es", name: "西班牙语" },
  { id: "de", name: "德语" },
  { id: "pt", name: "葡萄牙语" },
  { id: "it", name: "意大利语" },
  { id: "ru", name: "俄语" },
  { id: "ja", name: "日语" },
  { id: "ko", name: "韩语" },
];

const TTS_LANGUAGES = [
  { id: "", name: "自动" },
  { id: "fr", name: "法语" },
  { id: "en", name: "英语" },
  { id: "zh", name: "中文" },
  { id: "es", name: "西班牙语" },
  { id: "de", name: "德语" },
  { id: "pt", name: "葡萄牙语" },
  { id: "it", name: "意大利语" },
  { id: "ru", name: "俄语" },
  { id: "ja", name: "日语" },
  { id: "ko", name: "韩语" },
];

const SENSEVOICE_LANGS = new Set(["", "zh", "en", "yue", "ja", "ko"]);
const MING_LANGS = new Set(["", "zh", "en", "ja", "ko", "de", "fr", "es"]);

const VOICE_DESIGN_EXAMPLES = [
  { label: "纪录片旁白", prompt: "沉稳的中年男声，语速平缓有磁性，适合纪录片旁白" },
  { label: "年轻女主持", prompt: "活泼明快的年轻女声，吐字清晰有活力，像节目主持人" },
  { label: "温柔讲故事", prompt: "温柔缓慢的女声，轻声细语，适合讲睡前故事" },
  { label: "新闻播音", prompt: "标准沉稳的青年男声，清晰干练，像新闻与产品解说" },
];

const FRENCH_ACCENTS = /[àâäæçéèêëîïôœùûüÿÀÂÄÆÇÉÈÊËÎÏÔŒÙÛÜŸ]/;
const FRENCH_WORDS =
  /\b(?:bonjour|bonsoir|merci|avec|dans|pour|vous|nous|sont|mais|cette|très|tout|plus|être|avoir|faire|comme|aussi|bien|chez|entre|sans|sous|vers|depuis|aujourd'hui|voici|voilà|oui|non|les|des|une|aux|du|au|est|pas|qui|que|sur|par)\b|(?:^|[\s(])(?:l'|d'|qu'|c'|j'|n'|s'|m'|t')[a-zàâäæçéèêëîïôœùûüÿ]/gi;

function looksLikeFrench(text) {
  if (!text || text.trim().length < 4) return false;
  if (FRENCH_ACCENTS.test(text)) return true;
  const matches = text.match(FRENCH_WORDS);
  return Boolean(matches && matches.length >= 2);
}

function voiceLanguage(v) {
  return v?.language || (v?.id?.startsWith("fr_") ? "fr" : "zh");
}

function defaultVoiceFor(lang) {
  return lang === "fr" ? "fr_femme_pro" : "zf_xiaoxiao";
}

function matchesMode(task, mode) {
  if (mode === "transcribe") return task === "transcribe" || task === "retime";
  return task === mode;
}

export function SpeechPage({ active = true, features, serviceReady, onModelsChanged }) {
  const [uiLang] = useLanguage();
  const [mode, setMode] = useState("transcribe");
  const [source, setSource] = useState(null);
  const [cleanSource, setCleanSource] = useState(null);
  const [language, setLanguage] = useState("");
  const [precise, setPrecise] = useState(false);
  const [text, setText] = useState("");
  const [voices, setVoices] = useState([]);
  const [customVoice, setCustomVoice] = useState(null);
  const [ttsLanguage, setTtsLanguage] = useState("");
  const [cloneSource, setCloneSource] = useState(null);
  const [designText, setDesignText] = useState("");
  const [current, setCurrent] = useState(null);
  const [recent, setRecent] = useState([]);
  const [error, setError] = useState("");
  const toast = useToast();

  const voice = customVoice ?? defaultVoiceFor(uiLang);

  const { models, tasks } = useModels(onModelsChanged);
  const [asrModel, setAsrModel] = useTaskModel("speech.transcribe", tasks["speech.transcribe"]);
  const [ttsModel, setTtsModel] = useTaskModel("speech.synthesize", tasks["speech.synthesize"]);

  // SenseVoice only supports auto, zh, en, yue, ja, ko.
  const asrOptions = useMemo(
    () => (tasks["speech.transcribe"] || []).filter((o) => SENSEVOICE_LANGS.has(language) || o.model !== "speech.asr-fast"),
    [tasks, language],
  );
  const chosenAsr =
    asrOptions.find((o) => o.model === asrModel?.model) ||
    asrOptions.find((o) => o.supported && o.installed) ||
    asrOptions.find((o) => o.supported) ||
    null;

  const isSenseVoice = chosenAsr?.model === "speech.asr-fast";
  const alignerInstalled = Boolean(models.find((m) => m.id === "speech.aligner")?.installed);
  const stemsInstalled = Boolean(models.find((m) => m.id === "music.stems")?.installed);
  const preciseActive = precise && !isSenseVoice;

  const selectedVoiceObj = voices.find((v) => v.id === voice);
  const isCloneVoice = voice === "clone";
  const isDesignVoice = voice === "design";
  const isFrenchVoice =
    !isCloneVoice && !isDesignVoice && (selectedVoiceObj ? voiceLanguage(selectedVoiceObj) === "fr" : voice.startsWith("fr_"));

  // Voice design runs on Ming 3.0; French presets and cloning run on Qwen3-TTS or Ming 3.0 (not Kokoro).
  const ttsOptions = useMemo(() => {
    const all = tasks["speech.synthesize"] || [];
    if (isDesignVoice) return all.filter((o) => o.model === "speech.ming");
    if (isFrenchVoice || isCloneVoice) return all.filter((o) => o.model !== "speech.tts-fast");
    return all;
  }, [tasks, isDesignVoice, isFrenchVoice, isCloneVoice]);
  const chosenTts =
    ttsOptions.find((o) => o.model === ttsModel?.model) ||
    ttsOptions.find((o) => o.supported && o.installed) ||
    ttsOptions.find((o) => o.supported) ||
    ttsOptions[0] ||
    null;

  const effectiveTtsModel = isDesignVoice ? "speech.ming" : chosenTts?.model;
  const isMingSelected = effectiveTtsModel === "speech.ming";
  const mingInstalled = Boolean(models.find((m) => m.id === "speech.ming")?.installed);
  const ttsReady = isMingSelected
    ? mingInstalled && chosenTts?.supported !== false
    : Boolean(chosenTts?.installed) && chosenTts?.supported !== false;
  const showTtsLanguage = isCloneVoice || isDesignVoice || isMingSelected;

  const voiceGroups = useMemo(() => {
    const zh = voices.filter((v) => voiceLanguage(v) === "zh");
    const fr = voices.filter((v) => voiceLanguage(v) === "fr");
    const groups = [
      { id: "zh", label: t("中文"), items: zh },
      { id: "fr", label: "Français", items: fr },
    ];
    return (uiLang === "fr" ? groups.reverse() : groups).filter((g) => g.items.length > 0);
  }, [voices, uiLang]);

  const orderedTtsLangs = useMemo(() => {
    if (uiLang === "fr") return TTS_LANGUAGES;
    if (uiLang === "zh") {
      return [
        TTS_LANGUAGES[0],
        ...TTS_LANGUAGES.filter((l) => l.id === "zh"),
        ...TTS_LANGUAGES.filter((l) => l.id === "en"),
        ...TTS_LANGUAGES.filter((l) => l.id === "fr"),
        ...TTS_LANGUAGES.filter((l) => !["", "zh", "en", "fr"].includes(l.id)),
      ];
    }
    return [
      TTS_LANGUAGES[0],
      ...TTS_LANGUAGES.filter((l) => l.id === "en"),
      ...TTS_LANGUAGES.filter((l) => l.id === "fr"),
      ...TTS_LANGUAGES.filter((l) => l.id === "zh"),
      ...TTS_LANGUAGES.filter((l) => !["", "zh", "en", "fr"].includes(l.id)),
    ];
  }, [uiLang]);

  const ttsLangOptions = useMemo(
    () => (isMingSelected || isDesignVoice ? orderedTtsLangs.filter((l) => MING_LANGS.has(l.id)) : orderedTtsLangs),
    [orderedTtsLangs, isMingSelected, isDesignVoice],
  );
  const effectiveTtsLanguage = (isMingSelected || isDesignVoice) && !MING_LANGS.has(ttsLanguage) ? "" : ttsLanguage;

  const loadRecent = useCallback(async () => {
    try {
      const { items } = await api.library("speech");
      setRecent(items);
      setCurrent((c) => (c && !items.some((i) => i.id === c.id) ? null : c)); // deleted in the library
    } catch {
      /* not ready */
    }
  }, []);

  useEffect(() => {
    if (!serviceReady || !active) return;
    loadRecent();
    api.voices().then((r) => setVoices(r.voices || [])).catch(() => setVoices([]));
  }, [serviceReady, active, loadRecent]);

  const job = useJob((finished) => {
    if (finished.status === "done") {
      setCurrent(finished);
      loadRecent();
    } else if (finished.status === "error") setError(finished.error || t("处理失败"));
  });

  const run = async () => {
    setError("");
    try {
      if (mode === "transcribe") {
        await job.submit("speech", "transcribe", {
          source,
          sourceName: source?.name,
          language,
          model: chosenAsr?.model,
          precise: preciseActive,
        });
      } else if (mode === "clean") {
        await job.submit("speech", "clean", {
          source: cleanSource,
          sourceName: cleanSource?.name,
        });
      } else {
        const v = isDesignVoice
          ? { design: designText.trim() }
          : isCloneVoice
            ? { clone: cloneSource }
            : { preset: voice };
        await job.submit("speech", "synthesize", {
          text,
          voice: v,
          language: showTtsLanguage ? effectiveTtsLanguage : "",
          model: effectiveTtsModel,
        });
      }
    } catch (e) {
      setError(e.message);
    }
  };

  const handleRetime = async (editedText) => {
    if (!shown?.id) return;
    setError("");
    try {
      await job.submit("speech", "retime", { source: shown.id, text: editedText });
    } catch (e) {
      setError(e.message);
    }
  };

  // Examples only fill in the form (text and voice, or the sample recording); the user
  // starts the job.
  const fillExample = async (ex) => {
    setError("");
    if (mode !== "transcribe") {
      setText(t(ex.prompt));
      setCustomVoice(ex.voice);
      return;
    }
    if (!serviceReady) return;
    try {
      // The sample recording ships with the app; upload it like a user file.
      const blob = await (await fetch(ex.audio)).blob();
      const name = ex.audio.split("/").pop();
      const info = await uploadFile(new File([blob], name, { type: blob.type || "audio/mp4" }));
      setSource({ upload: info.id, preview: "", name });
    } catch (e) {
      setError(e.message);
    }
  };

  const switchToFrenchVoice = () => {
    const preferred = voices.find((v) => v.id === "fr_femme_pro") || voices.find((v) => voiceLanguage(v) === "fr");
    setCustomVoice(preferred?.id || "fr_femme_pro");
  };

  const showFrenchVoiceHint =
    mode === "synthesize" && !isCloneVoice && !isDesignVoice && !isMingSelected && !isFrenchVoice && looksLikeFrench(text);

  const presetValues = useMemo(
    () => ({
      language: mode === "transcribe" ? language : effectiveTtsLanguage,
      ...(mode === "transcribe" ? { precise } : {}),
      ...(voice !== "clone" ? { voice } : {}),
      ...(voice === "design" ? { design: designText } : {}),
      model: mode === "transcribe" ? chosenAsr?.model || "" : effectiveTtsModel || "",
    }),
    [mode, language, effectiveTtsLanguage, precise, voice, designText, chosenAsr?.model, effectiveTtsModel],
  );

  const applyPreset = (v) => {
    if (!v) return;
    if (typeof v.language === "string") {
      if (mode === "transcribe") setLanguage(v.language);
      else setTtsLanguage(v.language);
    }
    if (mode === "transcribe" && typeof v.precise === "boolean") {
      setPrecise(v.precise);
    }
    if (typeof v.voice === "string" && v.voice && v.voice !== "clone") {
      setCustomVoice(v.voice);
    }
    if (typeof v.design === "string") {
      setDesignText(v.design);
    }
    if (typeof v.model === "string" && v.model) {
      if ((tasks["speech.transcribe"] || []).some((o) => o.model === v.model)) setAsrModel(v.model);
      if ((tasks["speech.synthesize"] || []).some((o) => o.model === v.model)) setTtsModel(v.model);
    }
  };

  const save = (file, suffix = "") =>
    saveResult(current.id, file, current.title + suffix).then(toast.show, (e) => setError(e.message));

  const gateModelIds =
    mode === "clean"
      ? ["music.stems"]
      : mode === "transcribe"
        ? [chosenAsr?.model, ...(preciseActive ? ["speech.aligner"] : [])]
        : [effectiveTtsModel];

  const canRun =
    serviceReady &&
    !job.running &&
    (mode === "transcribe"
      ? Boolean(source && chosenAsr?.installed && (!preciseActive || alignerInstalled))
      : mode === "clean"
        ? Boolean(cleanSource && stemsInstalled)
        : Boolean(
            text.trim() &&
              ttsReady &&
              (!isCloneVoice || cloneSource) &&
              (!isDesignVoice || designText.trim()),
          ));

  const shown = current && matchesMode(current.task, mode) ? current : null;
  const recentForMode = recent.filter((r) => matchesMode(r.task, mode));
  const canSaveAsVoice = Boolean(shown?.task === "synthesize" && shown.params?.voice?.design && shown.result?.wav);

  const saveAsMyVoice = () => {
    if (!shown?.id || !shown.result?.wav) return;
    const designLabel = String(shown.params?.voice?.design || "").trim();
    const name = designLabel
      ? designLabel.slice(0, 24) + (designLabel.length > 24 ? "…" : "")
      : shown.title;
    setCloneSource({
      library: shown.id,
      file: shown.result.wav,
      preview: fileUrl(shown.id, shown.result.audio || shown.result.wav),
      name,
    });
    setCustomVoice("clone");
    toast.show(t("已设为克隆音色，可直接用这个声音继续配音"));
  };

  return (
    <div className="studio speech-page">
      <aside className="composer-panel" aria-label={t("语音")}>
        <div className="mode-switch mode-switch-3" role="tablist">
          <button type="button" role="tab" aria-selected={mode === "transcribe"} className={mode === "transcribe" ? "mode-item is-active" : "mode-item"} onClick={() => setMode("transcribe")}>
            <Subtitles size={16} />
            <span>{t("转文字")}</span>
          </button>
          <button type="button" role="tab" aria-selected={mode === "synthesize"} className={mode === "synthesize" ? "mode-item is-active" : "mode-item"} onClick={() => setMode("synthesize")}>
            <Microphone size={16} />
            <span>{t("配音")}</span>
          </button>
          <button type="button" role="tab" aria-selected={mode === "clean"} className={mode === "clean" ? "mode-item is-active" : "mode-item"} onClick={() => setMode("clean")}>
            <Waveform size={16} />
            <span>{t("去配乐")}</span>
          </button>
        </div>

        {mode !== "clean" ? <PresetBar module="speech" values={presetValues} onApply={applyPreset} /> : null}

        {mode === "transcribe" ? (
          <>
            <div className="field-group">
              <span className="field-label">{t("录音或视频")}</span>
              <SourcePicker kind="audio" value={source} onChange={setSource} label={t("上传录音或视频")} />
              <small className="field-hint">{t("支持 mp3、m4a、wav、mp4、mov 等，长度不限")}</small>
            </div>
            <div className="field-group">
              <label htmlFor="asr-lang" className="field-label">{t("语言")}</label>
              <div className="select-wrap">
                <TextAa size={17} />
                <select id="asr-lang" value={language} onChange={(e) => setLanguage(e.target.value)}>
                  {ASR_LANGUAGES.map((l) => (
                    <option key={l.id || "auto"} value={l.id}>{t(l.name)}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="field-group">
              <span className="field-label">{t("模型")}</span>
              <ModelPicker options={asrOptions} value={chosenAsr} onChange={setAsrModel} models={models} />
            </div>
            <div className="field-group">
              <label className={isSenseVoice ? "speech-toggle is-disabled" : "speech-toggle"}>
                <input
                  type="checkbox"
                  checked={preciseActive}
                  disabled={isSenseVoice}
                  onChange={(e) => setPrecise(e.target.checked)}
                />
                <span>
                  <strong>{t("字幕精确对齐")}</strong>
                  <small>
                    {isSenseVoice
                      ? t("极速模型（SenseVoice）不支持精确对齐，请改选标准或高精度模型")
                      : t("按逐词时间生成字幕，断句更贴合说话节奏")}
                  </small>
                </span>
              </label>
            </div>
          </>
        ) : mode === "clean" ? (
          <>
            <p className="clean-intro">{t("保留说话和演唱的人声，去掉配乐和环境音")}</p>
            <div className="field-group">
              <span className="field-label">{t("录音或视频")}</span>
              <SourcePicker kind="audio" value={cleanSource} onChange={setCleanSource} label={t("上传录音或视频")} />
              <small className="field-hint">{t("支持 mp3、m4a、wav、mp4、mov 等，视频会自动替换为人声音轨")}</small>
            </div>
          </>
        ) : (
          <>
            <PromptBox
              id="tts-text"
              label={t("要朗读的文字")}
              value={text}
              onChange={setText}
              maxLength={5000}
              placeholder={t("输入或粘贴一段文字，中英文混排也可以")}
            />

            {showFrenchVoiceHint ? (
              <div className="speech-lang-tip" role="status">
                <span>{t("检测到法语文字，建议改用法语音色，发音更自然")}</span>
                <button type="button" onClick={switchToFrenchVoice}>
                  {t("切换法语音色")}
                </button>
              </div>
            ) : null}

            <div className="field-group">
              <span className="field-label">{t("音色")}</span>
              <div className="voice-groups">
                {voiceGroups.map((group) => (
                  <div key={group.id} className="voice-group">
                    <span className="voice-group-label">{group.label}</span>
                    <div className="voice-group-grid">
                      {group.items.map((v) => (
                        <button
                          key={v.id}
                          type="button"
                          className={voice === v.id ? "voice is-active" : "voice"}
                          title={v.name}
                          onClick={() => setCustomVoice(v.id)}
                        >
                          {v.name.replace(/ · [^·]*$/, v.language === "fr" ? "" : "$&")}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
                <div className="voice-special-row">
                  <button
                    type="button"
                    className={isCloneVoice ? "voice voice-special-btn is-active" : "voice voice-special-btn"}
                    onClick={() => setCustomVoice("clone")}
                  >
                    <UserSound size={15} /> <span>{t("用我的声音")}</span>
                  </button>
                  <button
                    type="button"
                    className={isDesignVoice ? "voice voice-special-btn is-active" : "voice voice-special-btn"}
                    onClick={() => setCustomVoice("design")}
                  >
                    <MagicWand size={15} /> <span>{t("用一句话设计音色")}</span>
                  </button>
                </div>
              </div>
            </div>

            {isCloneVoice ? (
              <div className="field-group">
                <span className="field-label">{t("一段 5–20 秒的清晰录音")}</span>
                <SourcePicker kind="audio" value={cloneSource} onChange={setCloneSource} label={t("上传你的录音")} />
                <small className="field-hint">{t("只用于本次配音，全程在本机处理")}</small>
                <small className="field-hint">{t("只用本人或已获授权的声音")}</small>
              </div>
            ) : null}

            {isDesignVoice ? (
              <div className="field-group">
                <label htmlFor="tts-design" className="field-label">{t("音色描述")}</label>
                <div className="voice-design-card">
                  <textarea
                    id="tts-design"
                    className="voice-design-input"
                    maxLength={200}
                    value={designText}
                    placeholder={t("例如：沉稳的中年男声，语速平缓，适合纪录片旁白")}
                    onChange={(e) => setDesignText(e.target.value)}
                  />
                  <div className="voice-design-bar">
                    <span className="prompt-count">{designText.length} / 200</span>
                  </div>
                </div>
                <div className="voice-design-examples">
                  {VOICE_DESIGN_EXAMPLES.map((ex) => {
                    const full = t(ex.prompt);
                    return (
                      <button
                        key={ex.label}
                        type="button"
                        className={designText.trim() === full ? "chip is-active" : "chip"}
                        title={full}
                        onClick={() => setDesignText(full)}
                      >
                        {t(ex.label)}
                      </button>
                    );
                  })}
                </div>
                <small className="field-hint">{t("用中文、英文或法文描述都可以，满意后可存为我的音色复用")}</small>
              </div>
            ) : null}

            {showTtsLanguage ? (
              <div className="field-group">
                <label htmlFor="tts-lang" className="field-label">{t("朗读语言")}</label>
                <div className="select-wrap">
                  <Globe size={17} />
                  <select id="tts-lang" value={effectiveTtsLanguage} onChange={(e) => setTtsLanguage(e.target.value)}>
                    {ttsLangOptions.map((l) => (
                      <option key={l.id || "auto"} value={l.id}>{t(l.name)}</option>
                    ))}
                  </select>
                </div>
                <small className="field-hint">
                  {isCloneVoice && !isMingSelected
                    ? t("参考录音和要朗读的文字用同一种语言，效果最好")
                    : t("自动模式会按文字内容判断语言")}
                </small>
              </div>
            ) : null}

            <div className="field-group">
              <span className="field-label">{t("模型")}</span>
              <ModelPicker options={ttsOptions} value={chosenTts} onChange={setTtsModel} models={models} />
            </div>
          </>
        )}

        {serviceReady ? <ModelGate modelIds={gateModelIds} onInstalled={onModelsChanged} /> : null}
        <div className="composer-footer">
          <button type="button" className="generate-button" disabled={!canRun} onClick={run}>
            <Sparkle size={20} weight="fill" />
            <span>
              {job.running
                ? t("处理中…")
                : mode === "transcribe"
                  ? t("开始转文字")
                  : mode === "clean"
                    ? t("开始去配乐")
                    : t("生成配音")}
            </span>
          </button>
          <p className="generate-note">
            {!serviceReady
              ? t("正在连接本地引擎")
              : mode === "transcribe"
                ? t("1 小时录音约 2–5 分钟，全部在本机完成")
                : mode === "clean"
                  ? t("1 分钟音视频约 20 秒，全部在本机完成")
                  : t("几秒到几十秒，全部在本机完成")}
          </p>
          <ErrorMessage text={error} />
        </div>
      </aside>

      <main className="studio-stage">
        <div className="result-frame result-text">
          {shown && (shown.task === "transcribe" || shown.task === "retime") ? (
            <TranscriptEditor item={shown} busy={job.running} onRetime={handleRetime} onSave={save} />
          ) : shown?.task === "clean" ? (
            <CleanPanel item={shown} onSave={save} />
          ) : shown?.task === "synthesize" ? (
            <article className="transcript">
              <header>
                <strong>{shown.title}</strong>
                <span>{formatDuration(shown.result.duration)}</span>
              </header>
              {shown.params?.voice?.design ? (
                <small className="voice-design-meta">
                  {t("音色描述")}：{shown.params.voice.design}
                </small>
              ) : null}
              <audio controls src={fileUrl(shown.id, shown.result.audio)} />
              <p>{shown.result.text}</p>
            </article>
          ) : mode === "transcribe" ? (
            <Welcome
              title="录音转文字"
              subtitle="上传录音或视频，得到文字稿和字幕，长度不限，方言也能听懂。"
              examples={ASR_EXAMPLES}
              kind="text"
              onPick={fillExample}
              copyable={false}
            />
          ) : mode === "clean" ? (
            <div className="clean-empty">
              <Waveform size={36} />
              <h2>{t("去配乐")}</h2>
              <p>{t("保留说话和演唱的人声，去掉配乐和环境音")}</p>
              <small>{t("上传音频或视频后，可分别试听并下载纯净人声、人声视频与背景音。")}</small>
            </div>
          ) : (
            <Welcome
              title="文字转语音"
              subtitle="选一个音色把文字读出来，也可以用几秒钟录音克隆你自己的声音。"
              examples={TTS_EXAMPLES}
              kind="text"
              onPick={fillExample}
            />
          )}
          <JobOverlay job={job} />
        </div>
        {shown?.task === "synthesize" ? (
          <div className="song-actions">
            <button type="button" className="button button-secondary" onClick={() => save(shown.result.audio)}>
              <DownloadSimple size={18} /> {t("下载音频")}
            </button>
            {canSaveAsVoice ? (
              <button type="button" className="button button-secondary" onClick={saveAsMyVoice}>
                <UserSound size={18} /> {t("存为我的音色")}
              </button>
            ) : null}
          </div>
        ) : null}
        {recentForMode.length ? (
          <div className="recent-strip recent-strip-flat">
            <button type="button" className={shown ? "recent-item recent-examples" : "recent-item recent-examples is-active"} onClick={() => setCurrent(null)}>
              <strong><Sparkle size={14} weight="fill" /> {mode === "clean" ? t("新建") : t("示例")}</strong>
              <span>{mode === "clean" ? t("去配乐说明") : t("灵感和例子")}</span>
            </button>
            {recentForMode
              .slice(0, 8)
              .map((item) => (
                <button key={item.id} type="button" className={current?.id === item.id ? "recent-item is-active" : "recent-item"} onClick={() => setCurrent(item)}>
                  <strong>{item.title}</strong>
                  <span>{formatDuration(item.result?.duration)}</span>
                </button>
              ))}
          </div>
        ) : null}
      </main>
      <Toast message={toast.message} />
    </div>
  );
}
