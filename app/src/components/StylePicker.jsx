import { useMemo, useState } from "react";
import { CaretDown, CaretUp, MagnifyingGlass, X } from "@phosphor-icons/react";
import { MUSIC_GENRE_ORDER, MUSIC_MAX_STYLES, MUSIC_STYLE_GROUPS, MUSIC_VOCAL_STYLES } from "../data";
import { getLanguage, t } from "../i18n";
import "../styles/music.css";

function normalize(text) {
  return String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

export function StylePicker({ value = [], onChange, hideVocal = false, language, max = MUSIC_MAX_STYLES }) {
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState(false);
  const lang = language || getLanguage();

  const visibleValue = useMemo(
    () => (hideVocal ? value.filter((s) => !MUSIC_VOCAL_STYLES.includes(s)) : value),
    [value, hideVocal],
  );
  const count = visibleValue.length;
  const hasVocal = visibleValue.some((s) => MUSIC_VOCAL_STYLES.includes(s));

  const orderedGenres = MUSIC_GENRE_ORDER[lang] || MUSIC_GENRE_ORDER.en;
  const filteredGenres = useMemo(() => {
    const q = normalize(query.trim());
    if (!q) return orderedGenres;
    return orderedGenres.filter((key) => normalize(t(key)).includes(q) || normalize(key).includes(q));
  }, [orderedGenres, query]);

  const toggle = (item, group) => {
    if (value.includes(item)) {
      onChange(value.filter((s) => s !== item));
      return;
    }
    if (group.single) {
      const without = value.filter((s) => !group.items.includes(s));
      const base = hideVocal ? without.filter((s) => !MUSIC_VOCAL_STYLES.includes(s)) : without;
      if (base.length >= max) return;
      onChange([...base, item]);
      return;
    }
    // When instrumental mode hides a previously selected vocal, drop it before hitting max.
    const base = hideVocal && value.length >= max ? value.filter((s) => !MUSIC_VOCAL_STYLES.includes(s)) : value;
    if (count >= max) return;
    onChange([...base, item].slice(0, max));
  };

  return (
    <div className="field-group style-picker">
      <div className="style-picker-head">
        <span className="field-label">{t("风格")}</span>
        <span className="style-picker-count">
          {count} / {max}
        </span>
      </div>

      {MUSIC_STYLE_GROUPS.map((group) => {
        if (hideVocal && group.id === "vocal") return null;
        const isGenre = group.id === "genre";
        const all = isGenre ? filteredGenres : group.items;
        const searching = isGenre && Boolean(query.trim());
        const collapsed = isGenre && group.collapsible && !expanded && !searching;
        // Two rows show about six genres: bring a picked one that would be hidden to the front.
        const buried = collapsed ? all.filter((g, i) => i >= 6 && value.includes(g)) : [];
        const items = buried.length ? [...buried, ...all.filter((g) => !buried.includes(g))] : all;

        return (
          <div key={group.id} className="style-group">
            <div className="style-group-head">
              <span className="style-group-label">
                {t(group.label)}
                {group.single ? <em>{t("单选")}</em> : null}
              </span>
              {isGenre && !searching ? (
                <button
                  type="button"
                  className="style-expand-btn"
                  aria-expanded={expanded}
                  onClick={() => setExpanded((e) => !e)}
                >
                  {expanded ? (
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

            {group.searchable ? (
              <div className="style-search">
                <MagnifyingGlass size={13} />
                <input
                  type="text"
                  value={query}
                  placeholder={t("搜索曲风…")}
                  aria-label={t("搜索曲风…")}
                  onChange={(e) => setQuery(e.target.value)}
                />
                {query ? (
                  <button type="button" className="style-search-clear" aria-label={t("清空")} onClick={() => setQuery("")}>
                    <X size={12} />
                  </button>
                ) : null}
              </div>
            ) : null}

            <div className={collapsed ? "style-chips style-chips-compact is-collapsed" : "style-chips style-chips-compact"}>
              {items.length ? (
                items.map((item) => {
                  const active = value.includes(item);
                  const disabled = !active && count >= max && !(group.single && hasVocal);
                  return (
                    <button
                      key={item}
                      type="button"
                      className={active ? "chip is-active" : "chip"}
                      aria-pressed={active}
                      disabled={disabled}
                      onClick={() => toggle(item, group)}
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
        );
      })}
    </div>
  );
}
