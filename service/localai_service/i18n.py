"""User-facing service messages in the UI language.

Source strings are the Chinese texts used throughout the code; `tr` looks up the target
language table when the UI language (a user setting) is not Chinese, falling back to
English and then the Chinese source. Placeholders use str.format names:
tr("需要约 {size} GB", size=3.2).
"""
from . import settings
from .i18n_en import EN
from .i18n_fr import FR

TABLES: dict[str, dict[str, str]] = {"en": EN, "fr": FR}


def language() -> str:
    return settings.get("language") or "zh"


def tr(source: str, /, **values) -> str:
    # `source` is positional-only so a placeholder may itself be called "text".
    lang = language()
    if lang != "zh":
        table = TABLES.get(lang)
        if table and source in table:
            source = table[source]
        else:
            source = EN.get(source, source)
    return source.format(**values) if values else source
