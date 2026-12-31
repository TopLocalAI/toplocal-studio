import { useEffect, useRef, useState } from "react";
import { ArrowCounterClockwise, Check, FloppyDisk, PencilSimple, Trash, X } from "@phosphor-icons/react";
import { t } from "../i18n";
import "../styles/presets.css";

const MAX_PRESETS = 20;

function storageKey(module) {
  return `toplocal-presets:${module}`;
}

function clone(value) {
  try {
    return JSON.parse(JSON.stringify(value));
  } catch {
    return value;
  }
}

function loadPresets(module) {
  if (!module) return [];
  try {
    const raw = window.localStorage.getItem(storageKey(module));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((item) => item && typeof item.id === "string" && typeof item.name === "string" && item.values && typeof item.values === "object")
      .slice(0, MAX_PRESETS);
  } catch {
    return [];
  }
}

function persistPresets(module, list) {
  if (!module) return;
  try {
    window.localStorage.setItem(storageKey(module), JSON.stringify(list.slice(0, MAX_PRESETS)));
  } catch {
    /* storage unavailable or quota exceeded */
  }
}

// Compact single-row preset switcher for the top of a composer panel.
// Captures the initial `values` on first mount as the reset-to-defaults target.
export function PresetBar({ module, values, onApply }) {
  const defaultsRef = useRef(null);
  if (defaultsRef.current === null && values !== undefined) {
    defaultsRef.current = clone(values);
  }

  const [presets, setPresets] = useState(() => loadPresets(module));
  const [selectedId, setSelectedId] = useState("");
  const [mode, setMode] = useState("idle"); // "idle" | "save" | "rename" | "delete"
  const [draft, setDraft] = useState("");
  const inputRef = useRef(null);

  useEffect(() => {
    setPresets(loadPresets(module));
    setSelectedId("");
    setMode("idle");
    setDraft("");
  }, [module]);

  useEffect(() => {
    if (mode === "save" || mode === "rename") {
      inputRef.current?.focus();
      inputRef.current?.select();
    }
  }, [mode]);

  const activePreset = presets.find((p) => p.id === selectedId) || null;
  const atLimit = presets.length >= MAX_PRESETS;

  const updateList = (next) => {
    const trimmed = next.slice(0, MAX_PRESETS);
    setPresets(trimmed);
    persistPresets(module, trimmed);
  };

  const handleSelect = (e) => {
    const id = e.target.value;
    setSelectedId(id);
    const found = presets.find((p) => p.id === id);
    if (found) onApply?.(clone(found.values));
  };

  const openSave = () => {
    if (atLimit) return;
    setDraft("");
    setMode("save");
  };

  const openRename = () => {
    if (!activePreset) return;
    setDraft(activePreset.name);
    setMode("rename");
  };

  const cancelMode = () => {
    setMode("idle");
    setDraft("");
  };

  const commitSave = () => {
    const name = draft.trim();
    if (!name || atLimit) return;
    const entry = {
      id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`,
      name,
      values: clone(values ?? {}),
    };
    updateList([...presets, entry]);
    setSelectedId(entry.id);
    setMode("idle");
    setDraft("");
  };

  const commitRename = () => {
    const name = draft.trim();
    if (!name || !activePreset) return;
    updateList(presets.map((p) => (p.id === activePreset.id ? { ...p, name } : p)));
    setMode("idle");
    setDraft("");
  };

  const commitDelete = () => {
    if (!activePreset) return;
    updateList(presets.filter((p) => p.id !== activePreset.id));
    setSelectedId("");
    setMode("idle");
  };

  const handleReset = () => {
    setSelectedId("");
    setMode("idle");
    setDraft("");
    if (defaultsRef.current !== null) {
      onApply?.(clone(defaultsRef.current));
    }
  };

  const onInputKeyDown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      if (mode === "save") commitSave();
      else if (mode === "rename") commitRename();
    } else if (e.key === "Escape") {
      e.preventDefault();
      cancelMode();
    }
  };

  if (mode === "save" || mode === "rename") {
    return (
      <div className="preset-bar" role="region" aria-label={t("预设")}>
        <input
          ref={inputRef}
          type="text"
          className="preset-input"
          maxLength={40}
          value={draft}
          placeholder={t("输入预设名称")}
          aria-label={t("输入预设名称")}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onInputKeyDown}
        />
        <button
          type="button"
          className="preset-btn is-confirm"
          disabled={!draft.trim()}
          title={t("保存")}
          aria-label={t("保存")}
          onClick={mode === "save" ? commitSave : commitRename}
        >
          <Check size={14} weight="bold" />
        </button>
        <button
          type="button"
          className="preset-btn"
          title={t("取消")}
          aria-label={t("取消")}
          onClick={cancelMode}
        >
          <X size={14} />
        </button>
      </div>
    );
  }

  if (mode === "delete" && activePreset) {
    return (
      <div className="preset-bar is-confirming" role="region" aria-label={t("预设")}>
        <span className="preset-confirm-text" title={activePreset.name}>
          {t("删除“{name}”？", { name: activePreset.name })}
        </span>
        <button type="button" className="preset-btn is-danger is-text" onClick={commitDelete}>
          {t("确认删除")}
        </button>
        <button type="button" className="preset-btn is-text" onClick={cancelMode}>
          {t("取消")}
        </button>
      </div>
    );
  }

  return (
    <div className="preset-bar" role="region" aria-label={t("预设")}>
      <select
        className="preset-select"
        value={selectedId}
        aria-label={t("预设")}
        onChange={handleSelect}
      >
        <option value="">{presets.length ? t("选择预设…") : t("预设")}</option>
        {presets.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
      <button
        type="button"
        className={activePreset ? "preset-btn" : "preset-btn is-text"}
        disabled={atLimit}
        title={atLimit ? t("最多保存 {n} 个预设", { n: MAX_PRESETS }) : t("保存当前设置")}
        aria-label={t("保存当前设置")}
        onClick={openSave}
      >
        <FloppyDisk size={14} />
        {activePreset ? null : <span>{t("保存")}</span>}
      </button>
      {activePreset ? (
        <>
          <button
            type="button"
            className="preset-btn"
            title={t("重命名")}
            aria-label={t("重命名")}
            onClick={openRename}
          >
            <PencilSimple size={14} />
          </button>
          <button
            type="button"
            className="preset-btn"
            title={t("删除")}
            aria-label={t("删除")}
            onClick={() => setMode("delete")}
          >
            <Trash size={14} />
          </button>
        </>
      ) : null}
      <button
        type="button"
        className="preset-btn"
        title={t("恢复默认")}
        aria-label={t("恢复默认")}
        onClick={handleReset}
      >
        <ArrowCounterClockwise size={14} />
      </button>
    </div>
  );
}
