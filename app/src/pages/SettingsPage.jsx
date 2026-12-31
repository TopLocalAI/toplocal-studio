import { useEffect, useRef, useState } from "react";
import { ArrowClockwise, CheckCircle, GithubLogo, Globe, Key, Laptop, Moon, Sun, WarningCircle } from "@phosphor-icons/react";
import logo from "../assets/logo.svg";
import { api, openExternal } from "../api";
import { LANGUAGES, t } from "../i18n";
import { MODULES, TIER_NEED } from "../data";
import { formatBytes, isDownloading, useModels } from "../hooks/useModels";
import "../styles/settings.css";

const MODULE_LABEL = { ...Object.fromEntries(MODULES.map((m) => [m.id, m.label])), shared: "通用" };
const REPO_URL = "https://github.com/TopLocalAI/toplocal-studio";
const SITE_URL = "https://localaicreator.com";
const TOKEN_URL = "https://huggingface.co/settings/tokens";

// What one module can do on this machine: ready, needs a download, or needs more memory.
function moduleStatus(moduleId, features, models) {
  const list = features.filter((f) => f.module === moduleId);
  const supported = list.filter((f) => f.supported);
  if (!supported.length) {
    const need = Math.min(...list.map((f) => Number(f.minTier)));
    return { tone: "muted", text: t("需要 {memory} 以上内存", { memory: TIER_NEED[need] }) };
  }
  const missing = [...new Set(supported.filter((f) => !f.ready).flatMap((f) => f.models))]
    .map((id) => models.find((m) => m.id === id))
    .filter((m) => m && !m.installed);
  const limited = list.filter((f) => !f.supported).map((f) => f.name.replace(/^.*·\s*/, ""));
  if (missing.length) {
    return { tone: "warn", text: t("需下载模型 · {size}", { size: formatBytes(missing.reduce((s, m) => s + m.sizeBytes, 0)) }) };
  }
  return { tone: "ok", text: limited.length ? t("可以使用（{features}需更大内存）", { features: limited.join(t("、")) }) : t("可以使用") };
}

function DeviceCard({ system, features, models }) {
  const used = system.diskTotalGb ? 1 - system.diskFreeGb / system.diskTotalGb : 0;
  const lowDisk = system.diskFreeGb < 40;
  return (
    <div className="device-card">
      <div className="device-head">
        <div className="device-icon"><Laptop size={26} /></div>
        <div className="device-title">
          <strong>{system.chip}</strong>
          <span>
            {system.os} {system.osVersion} · {t("{memory} GB 内存", { memory: system.memoryGb })}
            {system.vramGb != null && system.vramGb > 0 ? ` · ${t("{vram} GB 显存", { vram: system.vramGb })}` : ""} ·{" "}
            {system.backend === "metal" ? t("Apple Metal 加速") : t("{backend} 加速", { backend: system.backend.toUpperCase() })}
          </span>
        </div>
      </div>

      <div className="device-meters">
        <div className="meter">
          <div className="meter-label">
            <span>{t("内存")}</span>
            <strong>{t("{n} GB", { n: system.memoryGb })}</strong>
          </div>
          <div className="meter-steps" aria-hidden="true">
            {[16, 24, 48].map((gb) => (
              <i key={gb} className={system.memoryGb >= gb - 2 ? "is-on" : ""} />
            ))}
          </div>
          <small>{t("16 GB 可用音乐、语音、图片；24 GB 起解锁视频和精细修图")}</small>
        </div>
        <div className="meter">
          <div className="meter-label">
            <span>{t("磁盘")}</span>
            <strong>
              {t("剩余 {size} GB", { size: Math.round(system.diskFreeGb) })}
              {system.diskTotalGb ? <em> / {t("共 {size} GB", { size: Math.round(system.diskTotalGb) })}</em> : null}
            </strong>
          </div>
          <div className={lowDisk ? "meter-bar is-low" : "meter-bar"} aria-hidden="true">
            <i style={{ width: `${Math.round(used * 100)}%` }} />
          </div>
          <small>{lowDisk ? t("空间偏少：视频模型约需 31 GB") : t("模型按需下载，全部模型约 65 GB")}</small>
        </div>
      </div>

      <ul className="module-status">
        {MODULES.map((m) => {
          const status = moduleStatus(m.id, features, models);
          const Icon = m.icon;
          return (
            <li key={m.id} className={`is-${status.tone}`}>
              <Icon size={20} />
              <strong>{t(m.label)}</strong>
              <span>
                {status.tone === "ok" ? <CheckCircle size={14} weight="fill" /> : null}
                {status.text}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function SettingsPage({ system, theme, onThemeChange, language, serviceLanguage, onLanguageChange, onRefresh, focus }) {
  const { models, hasHfToken, refresh, download, cancel, remove } = useModels(onRefresh);
  const aboutRef = useRef(null);
  const tokenRef = useRef(null);
  const [version, setVersion] = useState("");

  useEffect(() => {
    if (serviceLanguage) refresh(); // model names and licenses come translated from the service
  }, [serviceLanguage, refresh]);
  useEffect(() => {
    api.health().then((h) => setVersion(h.version)).catch(() => {});
  }, []);
  useEffect(() => {
    if (focus?.section === "about") aboutRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [focus]);
  const [prefs, setPrefs] = useState(null);
  const [token, setToken] = useState("");
  const [modelsDirInput, setModelsDirInput] = useState("");
  const [modelsDirSaving, setModelsDirSaving] = useState(false);
  const [modelsDirError, setModelsDirError] = useState("");
  const [modelsDirSaved, setModelsDirSaved] = useState(false);
  const [confirming, setConfirming] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .settings()
      .then((data) => {
        setPrefs(data);
        setModelsDirInput(data.modelsDir || "");
      })
      .catch(() => setPrefs(null));
  }, []);

  const savePrefs = async (values) => {
    try {
      setPrefs(await api.saveSettings(values));
      refresh();
    } catch (e) {
      setError(e.message);
    }
  };

  const saveModelsDir = async (dir) => {
    setModelsDirError("");
    setModelsDirSaved(false);
    setModelsDirSaving(true);
    try {
      const next = await api.saveSettings({ modelsDir: dir });
      setPrefs(next);
      setModelsDirInput(next.modelsDir || "");
      setModelsDirSaved(true);
      await Promise.all([refresh(), onRefresh?.()]);
    } catch (e) {
      setModelsDirError(e.message);
    } finally {
      setModelsDirSaving(false);
    }
  };

  const handleRefreshAll = async () => {
    await onRefresh?.();
    api
      .settings()
      .then((data) => {
        setPrefs(data);
        setModelsDirInput(data.modelsDir || "");
      })
      .catch(() => {});
  };

  const act = async (fn) => {
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    }
  };

  const installedBytes = models.filter((m) => m.installed).reduce((s, m) => s + m.sizeBytes, 0);

  return (
    <section className="settings-page">
      <header className="page-header">
        <h1>{t("设置")}</h1>
        <button type="button" className="button button-secondary" onClick={handleRefreshAll}>
          <ArrowClockwise size={17} /> {t("重新检测")}
        </button>
      </header>

      <div className="settings-section settings-general">
        <div className="general-item">
          <h2>{t("语言")}</h2>
          <div className="segmented segmented-inline segmented-languages" role="radiogroup" aria-label={t("语言")}>
            {LANGUAGES.map((l) => (
              <button key={l.id} type="button" role="radio" aria-checked={language === l.id} className={language === l.id ? "is-active" : ""} onClick={() => onLanguageChange(l.id)}>
                {l.label}
              </button>
            ))}
          </div>
        </div>
        <div className="general-item">
          <h2>{t("外观")}</h2>
          <div className="segmented segmented-inline" role="radiogroup" aria-label={t("外观")}>
            <button type="button" role="radio" aria-checked={theme === "light"} className={theme === "light" ? "is-active" : ""} onClick={() => onThemeChange("light")}>
              <Sun size={17} /> {t("浅色")}
            </button>
            <button type="button" role="radio" aria-checked={theme === "dark"} className={theme === "dark" ? "is-active" : ""} onClick={() => onThemeChange("dark")}>
              <Moon size={17} /> {t("深色")}
            </button>
          </div>
        </div>
      </div>

      <div className="settings-section">
        <h2>{t("这台电脑")}</h2>
        {system ? (
          <DeviceCard system={system} features={system.features || []} models={models} />
        ) : (
          <p className="empty-note">{t("正在连接本地引擎…")}</p>
        )}
      </div>

      <div className="settings-section">
        <h2>{t("模型下载")}</h2>
        {prefs ? (
          <div className="download-prefs">
            <div className="models-dir-box">
              <label htmlFor="models-dir-input" className="models-dir-label">
                {t("模型存放位置")}
                {modelsDirSaved ? <em className="models-dir-saved"> · {t("已保存")}</em> : null}
              </label>
              {prefs.modelsDirReady === false ? (
                <div className="models-dir-alert" role="alert">
                  <WarningCircle size={18} weight="fill" />
                  <span>{t("磁盘或网络盘未连接：当前模型存放位置不可用。请重新连接后点击“重新检测”，或恢复默认位置。")}</span>
                </div>
              ) : null}
              {prefs.modelsDir ? (
                <div className="models-dir-meta">
                  <span>{t("当前路径")}</span>
                  <code className="models-dir-path">{prefs.modelsDir}</code>
                  {prefs.modelsDirReady === false ? (
                    <span className="models-dir-space is-warn">{t("目录未连接")}</span>
                  ) : (prefs.diskFreeGb ?? system?.diskFreeGb) != null ? (
                    <span className="models-dir-space">
                      {t("可用空间 {size} GB", { size: Math.round(prefs.diskFreeGb ?? system.diskFreeGb) })}
                    </span>
                  ) : null}
                </div>
              ) : null}
              <div className="models-dir-row">
                <input
                  id="models-dir-input"
                  type="text"
                  value={modelsDirInput}
                  placeholder={prefs.defaultModelsDir || t("输入新的绝对路径")}
                  onChange={(e) => {
                    setModelsDirInput(e.target.value);
                    setModelsDirError("");
                    setModelsDirSaved(false);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !modelsDirSaving && modelsDirInput.trim()) {
                      saveModelsDir(modelsDirInput.trim());
                    }
                  }}
                  autoComplete="off"
                />
                <div className="models-dir-actions">
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={
                      modelsDirSaving ||
                      !modelsDirInput.trim() ||
                      (modelsDirInput.trim() === prefs.modelsDir && prefs.modelsDirReady !== false)
                    }
                    onClick={() => saveModelsDir(modelsDirInput.trim())}
                  >
                    {modelsDirSaving ? t("正在保存…") : t("保存")}
                  </button>
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={
                      modelsDirSaving ||
                      (Boolean(prefs.defaultModelsDir) &&
                        prefs.modelsDir === prefs.defaultModelsDir &&
                        prefs.modelsDirReady !== false)
                    }
                    onClick={() => saveModelsDir("")}
                  >
                    {t("恢复默认")}
                  </button>
                </div>
              </div>
              {modelsDirError ? <p className="form-error">{modelsDirError}</p> : null}
              <p className="models-dir-help">
                {t("不会自动移动已下载的模型；可把原文件夹里的内容复制到新位置。")}
                {prefs.defaultModelsDir && prefs.modelsDir && prefs.modelsDir !== prefs.defaultModelsDir
                  ? ` ${t("默认位置：{path}", { path: prefs.defaultModelsDir })}`
                  : ""}
              </p>
            </div>
            <label>
              <span>{t("下载来源")}</span>
              <div className="segmented segmented-inline" role="radiogroup">
                <button type="button" role="radio" aria-checked={prefs.mirror === "huggingface"} className={prefs.mirror === "huggingface" ? "is-active" : ""} onClick={() => savePrefs({ mirror: "huggingface" })}>
                  Hugging Face
                </button>
                <button type="button" role="radio" aria-checked={prefs.mirror === "hf-mirror"} className={prefs.mirror === "hf-mirror" ? "is-active" : ""} onClick={() => savePrefs({ mirror: "hf-mirror" })}>
                  {t("国内镜像")}
                </button>
              </div>
            </label>
            <label ref={tokenRef}>
              <span>
                {t("Hugging Face 访问令牌")}
                {prefs.hasHfToken ? <em className="token-saved"> · {t("已保存")}</em> : null}
              </span>
              <div className="token-row">
                <input
                  type="password"
                  value={token}
                  placeholder={prefs.hasHfToken ? t("已保存，输入新令牌可替换") : "hf_…"}
                  onChange={(e) => setToken(e.target.value)}
                  autoComplete="off"
                />
                <button type="button" className="button button-secondary" disabled={!token} onClick={() => savePrefs({ hfToken: token }).then(() => setToken(""))}>
                  {t("保存")}
                </button>
              </div>
              <small className="token-help">
                {t("只有下表中标着")} <span className="token-tag"><Key size={11} /> {t("需令牌")}</span>{" "}
                {t("的模型需要（{names}），其他模型直接下载。", {
                  names: models.filter((m) => m.needsToken).map((m) => m.name).join(t("、")) || t("当前没有"),
                })}{" "}
                {t("获取方法：登录 Hugging Face，打开模型页面同意许可证，再到")}{" "}
                <button type="button" className="link-button" onClick={() => openExternal(TOKEN_URL)}>Access Tokens</button>{" "}
                {t("创建一个 Read 类型的令牌，粘贴到这里。")}
              </small>
            </label>
          </div>
        ) : null}
        {error ? <p className="form-error">{error}</p> : null}
        <table className="model-table">
          <thead>
            <tr>
              <th>{t("模块")}</th>
              <th>{t("模型")}</th>
              <th>{t("大小")}</th>
              <th>{t("许可证")}</th>
              <th>{t("状态")}</th>
            </tr>
          </thead>
          <tbody>
            {models.map((m) => {
              const d = m.download;
              const busy = isDownloading(m);
              return (
                <tr key={m.id}>
                  <td>{t(MODULE_LABEL[m.module])}</td>
                  <td>
                    {m.name}
                    {m.needsToken ? (
                      <button
                        type="button"
                        className="token-tag"
                        title={t("需要 Hugging Face 令牌：点击打开模型页面同意许可证")}
                        onClick={() => openExternal(m.licensePage)}
                      >
                        <Key size={11} /> {t("需令牌")}
                      </button>
                    ) : null}
                  </td>
                  <td>{formatBytes(m.sizeBytes)}</td>
                  <td className="license-cell">{m.license}</td>
                  <td className="model-status">
                    {m.installed ? (
                      <>
                        <span className="status-ok">
                          <CheckCircle size={16} weight="fill" /> {t("已安装")}
                        </span>
                        {confirming === m.id ? (
                          <>
                            <button type="button" className="link-button is-danger-text" onClick={() => act(() => remove(m.id)).then(() => setConfirming(null))}>
                              {t("确认删除")}
                            </button>
                            <button type="button" className="link-button" onClick={() => setConfirming(null)}>
                              {t("取消")}
                            </button>
                          </>
                        ) : (
                          <button type="button" className="link-button" onClick={() => setConfirming(m.id)}>
                            {t("删除")}
                          </button>
                        )}
                      </>
                    ) : busy ? (
                      <>
                        <span className="mini-progress">
                          <i style={{ width: `${d.totalBytes ? (d.doneBytes / d.totalBytes) * 100 : 0}%` }} />
                        </span>
                        <small>{d.state === "verifying" ? t("校验中") : `${formatBytes(d.doneBytes)} / ${formatBytes(d.totalBytes)}`}</small>
                        <button type="button" className="link-button" onClick={() => act(() => cancel(m.id))}>
                          {t("暂停")}
                        </button>
                      </>
                    ) : (
                      <>
                        {d?.state === "error" ? <small className="status-error" title={d.error}>{t("下载失败")}</small> : null}
                        {m.needsToken && !hasHfToken ? (
                          <button type="button" className="link-button" onClick={() => tokenRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })}>
                            {t("先填写令牌")}
                          </button>
                        ) : (
                          <button type="button" className="link-button" onClick={() => act(() => download(m.id))}>
                            {d?.doneBytes ? t("继续下载") : t("下载")}
                          </button>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p className="settings-note">
          {t("已安装模型共 {size}。所有生成都在本机完成，不上传任何内容。", { size: formatBytes(installedBytes) })}
        </p>
      </div>

      <div className="settings-section" ref={aboutRef}>
        <h2>{t("关于")}</h2>
        <div className="about-card">
          <img src={logo} alt="" width="56" height="56" />
          <div>
            <strong>{t("TopLocal Studio · 本地创作台")}</strong>
            <span>{t("版本 {version} · Apache-2.0 开源 · 非商业项目", { version: version || "—" })}</span>
            <p>{t("图片、视频、音乐、语音都在这台电脑上生成，不需要账号，也不上传任何内容。")}</p>
          </div>
          <div className="about-links">
            <button type="button" className="button button-secondary" onClick={() => openExternal(SITE_URL)}>
              <Globe size={17} /> {t("官网")}
            </button>
            <button type="button" className="button button-secondary" onClick={() => openExternal(REPO_URL)}>
              <GithubLogo size={17} /> {t("开源主页")}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
