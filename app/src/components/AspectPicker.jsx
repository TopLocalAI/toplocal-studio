import { useRef } from "react";
import { t } from "../i18n";
import "../styles/video.css";

// The ratio's outline inside a 16 px box.
function AspectGlyph({ ratio, sourceRatio }) {
  if (ratio === "source") {
    const r = sourceRatio && Number.isFinite(sourceRatio) && sourceRatio > 0 ? sourceRatio : null;
    const style = r
      ? r >= 1
        ? { width: 16, height: Math.max(7, Math.round(16 / r)) }
        : { width: Math.max(7, Math.round(16 * r)), height: 16 }
      : { width: 14, height: 14 };
    return <i className="aspect-glyph is-source" style={style} aria-hidden="true" />;
  }
  const [w, h] = ratio.split(":").map(Number);
  const style = w >= h ? { width: 16, height: (16 * h) / w } : { width: (16 * w) / h, height: 16 };
  return <i className="aspect-glyph" style={style} aria-hidden="true" />;
}

// Radio group of aspect ratios with small proportion glyphs and full keyboard support.
export function AspectPicker({ options, value, onChange, label, sourceRatio, sourceHint }) {
  const buttons = useRef([]);
  const items = options.map((opt) =>
    typeof opt === "string"
      ? { id: opt, label: opt, hint: "" }
      : { id: opt.id, label: opt.label || opt.id, hint: opt.hint || "" },
  );
  const activeIndex = items.findIndex((item) => item.id === value);
  const activeItem = activeIndex >= 0 ? items[activeIndex] : null;

  const move = (nextIndex) => {
    const target = items[nextIndex];
    if (!target) return;
    onChange(target.id);
    buttons.current[nextIndex]?.focus();
  };

  const handleKeyDown = (e, index) => {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      move((index + 1) % items.length);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      move((index - 1 + items.length) % items.length);
    } else if (e.key === "Home") {
      e.preventDefault();
      move(0);
    } else if (e.key === "End") {
      e.preventDefault();
      move(items.length - 1);
    }
  };

  const hintText = activeItem
    ? activeItem.id === "source" && sourceHint
      ? sourceHint
      : activeItem.hint
        ? t(activeItem.hint)
        : ""
    : "";

  return (
    <div className="aspect-picker-wrap">
      <div
        className="segmented aspect-picker"
        role="radiogroup"
        aria-label={label || t("画面比例")}
        style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}
      >
        {items.map((opt, index) => {
          const selected = opt.id === value;
          const title = opt.id === "source" && sourceHint ? sourceHint : opt.hint ? t(opt.hint) : undefined;
          return (
            <button
              key={opt.id}
              ref={(el) => { buttons.current[index] = el; }}
              type="button"
              role="radio"
              aria-checked={selected}
              tabIndex={selected || (activeIndex === -1 && index === 0) ? 0 : -1}
              title={title}
              className={selected ? "is-active" : ""}
              onClick={() => onChange(opt.id)}
              onKeyDown={(e) => handleKeyDown(e, index)}
            >
              <span className="aspect-box">
                <AspectGlyph ratio={opt.id} sourceRatio={sourceRatio} />
              </span>
              <span className="aspect-label">{opt.id === "source" ? t(opt.label) : opt.label}</span>
            </button>
          );
        })}
      </div>
      {hintText ? <small className="field-hint aspect-hint">{hintText}</small> : null}
    </div>
  );
}
