"""Локални настройки на тази машина - settings.json в папката на
приложението (%APPDATA%/AstroReflectOrders). Тук е и пътят до базата, затова
те не могат да живеят в самата база. Данните на фирмата и номерацията на
фактурите са в базата (models.get_setting), за да пътуват заедно с нея."""
import json
import os

DEFAULTS = {
    "db_path": "",
    "backup_dir": r"D:\Pictures\Mirrors\Orders-Backups",
    "auto_backup_on_exit": True,
    "keep_backups": 30,
    "pdf_dir": "",
    "open_pdf_after_save": True,
}

_cache = None


def _path() -> str:
    from app import db
    return os.path.join(db.data_dir(), "settings.json")


def _load() -> dict:
    global _cache
    if _cache is None:
        _cache = dict(DEFAULTS)
        try:
            with open(_path(), encoding="utf-8") as f:
                _cache.update(json.load(f))
        except (OSError, ValueError):
            pass
    return _cache


def get(key: str):
    return _load().get(key, DEFAULTS.get(key))


def set_value(key: str, value) -> None:
    data = _load()
    data[key] = value
    with open(_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def backup_dir() -> str:
    path = get("backup_dir") or ""
    if path and os.path.isdir(os.path.dirname(os.path.normpath(path))):
        return path
    return os.path.join(os.path.expanduser("~"), "Documents", "AstroReflect", "Архиви")


def pdf_dir() -> str:
    path = get("pdf_dir") or os.path.join(os.path.expanduser("~"), "Documents", "AstroReflect", "Документи")
    os.makedirs(path, exist_ok=True)
    return path
