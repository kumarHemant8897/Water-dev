"""Personal things: love notes, "open when" letters, special days, photos, a voice note, to-dos.

They live in two halves. `mine` is what was written on this computer; `gift` is what arrived in a *.mimigift file.
A gift is shown to its owner bit by bit and never listed in settings, so surprises stay surprises.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter

from core.settings_manager import read_json, write_json
from utils.system_utils import data_dir, log

EMPTY = {"from_name": "", "notes": [], "envelopes": [], "days": [], "countdown": {"title": "", "date": ""}, "photos": [], "voice": ""}
MAX_FILE, MAX_TOTAL, MAX_PHOTOS = 8_000_000, 60_000_000, 40
AUDIO = {".wav", ".mp3"}


def _text(v, n):
    return v.strip()[:n] if isinstance(v, str) else ""


def _date(v):
    try:
        return dt.date.fromisoformat(v).isoformat()
    except (TypeError, ValueError):
        return ""


def _file(v):
    return v if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}\.(jpg|wav|mp3)", v) else ""


def _items(v, n):
    return [x for x in v if isinstance(x, dict)][:n] if isinstance(v, list) else []


def clean(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    lst = raw.get("notes")
    cd = raw.get("countdown") if isinstance(raw.get("countdown"), dict) else {}
    return {
        "from_name": _text(raw.get("from_name"), 24),
        "notes": [t for t in (_text(x, 240) for x in (lst if isinstance(lst, list) else [])) if t][:200],
        "envelopes": [e for e in ({"title": _text(x.get("title"), 40), "text": _text(x.get("text"), 4000)}
                                  for x in _items(raw.get("envelopes"), 30)) if e["title"] and e["text"]],
        "days": [d for d in ({"name": _text(x.get("name"), 40), "date": _date(x.get("date")), "message": _text(x.get("message"), 400)}
                             for x in _items(raw.get("days"), 30)) if d["name"] and d["date"]],
        "countdown": {"title": _text(cd.get("title"), 60), "date": _date(cd.get("date"))},
        "photos": [p for p in ({"file": _file(x.get("file")), "caption": _text(x.get("caption"), 80)}
                               for x in _items(raw.get("photos"), MAX_PHOTOS)) if p["file"]],
        "voice": _file(raw.get("voice")),
    }


class GiftError(Exception):
    pass


class Keepsakes(QObject):
    changed = Signal()

    def __init__(self, folder: Path | None = None, parent=None):
        super().__init__(parent)
        self.root = (folder or data_dir()) / "keepsakes"
        for sub in ("mine", "gift"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.mine = clean(read_json(self.root / "mine" / "notes.json"))
        self.gift = clean(read_json(self.root / "gift" / "notes.json"))
        self.gift_id = read_json(self.root / "gift.json").get("id", "")

    # -- reading both halves ---------------------------------------------
    def all(self, key):
        return self.gift[key] + self.mine[key]

    @property
    def from_name(self):
        return self.gift["from_name"] or self.mine["from_name"]

    def countdown(self, today: dt.date):
        """(title, days left) or None once it has passed."""
        for half in (self.gift, self.mine):
            c = half["countdown"]
            if c["title"] and c["date"]:
                title = re.sub(r"^until\s+", "", c["title"], flags=re.I)
                left = (dt.date.fromisoformat(c["date"]) - today).days
                if left >= 0:
                    return title, left
        return None

    def days_on(self, today: dt.date):
        out = []
        for d in self.all("days"):
            day = dt.date.fromisoformat(d["date"])
            leap = day.month == 2 and day.day == 29 and today.month == 2 and today.day == 28 and (today + dt.timedelta(1)).day != 29
            if (day.month, day.day) == (today.month, today.day) or leap:
                out.append(d)
        return out

    def photos(self):
        return [(self.root / h / p["file"], p["caption"]) for h, half in (("gift", self.gift), ("mine", self.mine))
                for p in half["photos"] if (self.root / h / p["file"]).exists()]

    def voice(self):
        for h, half in (("gift", self.gift), ("mine", self.mine)):
            f = self.root / h / half["voice"]
            if half["voice"] and f.exists():
                return f
        return None

    def has_gift(self):
        return any(self.gift[k] for k in ("notes", "envelopes", "days", "photos", "voice")) or bool(self.gift["countdown"]["date"])

    # -- writing my half --------------------------------------------------
    def update(self, **kw):
        new = clean({**self.mine, **kw})
        if new != self.mine:
            self.mine = new
            write_json(self.root / "mine" / "notes.json", new)
            self.changed.emit()

    def add_photo(self, source) -> bool:
        """Keep a small, upright copy, without the original's location data."""
        if len(self.mine["photos"]) >= MAX_PHOTOS:
            return False
        r = QImageReader(str(source))
        r.setAutoTransform(True)
        r.setAutoDetectImageFormat(True)
        size = r.size()
        if size.isValid() and max(size.width(), size.height()) > 1000:
            r.setScaledSize(size.scaled(QSize(1000, 1000), Qt.KeepAspectRatio))
        img = r.read()
        if img.isNull():
            return False
        clean_img = QImage(img.size(), QImage.Format_RGB32)
        clean_img.fill(Qt.white)  # for pictures with transparent parts
        p = QPainter(clean_img)
        p.drawImage(0, 0, img)
        p.end()
        name = uuid.uuid4().hex[:16] + ".jpg"
        if not clean_img.save(str(self.root / "mine" / name), "JPG", 88):
            return False
        self.update(photos=self.mine["photos"] + [{"file": name, "caption": ""}])
        return True

    def remove_photo(self, name):
        self.update(photos=[p for p in self.mine["photos"] if p["file"] != name])
        if _file(name):
            (self.root / "mine" / name).unlink(missing_ok=True)

    def set_voice(self, source) -> bool:
        src = Path(source)
        if src.suffix.lower() not in AUDIO or not src.is_file() or src.stat().st_size > MAX_FILE:
            return False
        name = "voice-" + uuid.uuid4().hex[:8] + src.suffix.lower()
        shutil.copyfile(src, self.root / "mine" / name)
        self.clear_voice()
        self.update(voice=name)
        return True

    def clear_voice(self):
        old = self.mine["voice"]
        self.update(voice="")
        if old:
            try:
                (self.root / "mine" / old).unlink(missing_ok=True)
            except OSError:
                pass  # still playing; harmless

    # -- gift files -------------------------------------------------------
    def export_gift(self, path):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("notes.json", json.dumps(self.mine, ensure_ascii=False, indent=1))
            for f in [p["file"] for p in self.mine["photos"]] + [self.mine["voice"]]:
                if f and (self.root / "mine" / f).exists():
                    z.write(self.root / "mine" / f, f)

    def import_gift(self, path):
        """Replaces the previous gift. Only known file types with plain names are ever unpacked."""
        try:
            blob = Path(path).read_bytes() if Path(path).stat().st_size <= MAX_TOTAL else None
            if blob is None:
                raise GiftError("This gift file is too big.")
            with zipfile.ZipFile(path) as z:
                info = {i.filename: i for i in z.infolist()}
                if "notes.json" not in info or info["notes.json"].file_size > 2_000_000:
                    raise GiftError("This does not look like a Mimi gift.")
                notes = clean(json.loads(z.read("notes.json").decode("utf-8")))
                files = {}
                for f in [p["file"] for p in notes["photos"]] + [notes["voice"]]:
                    if f and f in info and info[f].file_size <= MAX_FILE:
                        files[f] = z.read(f)
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:
            raise GiftError("This gift file could not be opened.") from e
        target = self.root / "gift"
        for old in target.iterdir():
            if old.is_file() and old.name not in files:
                try:
                    old.unlink()
                except OSError:
                    pass
        for name, content in files.items():
            (target / name).write_bytes(content)
        write_json(target / "notes.json", notes)
        self.gift = notes
        self.gift_id = hashlib.sha256(blob).hexdigest()
        write_json(self.root / "gift.json", {"id": self.gift_id})
        self.changed.emit()

    def unpack_new(self, folders) -> bool:
        """Open a gift lying next to the program, once."""
        for folder in folders:
            for f in sorted(Path(folder).glob("*.mimigift")):
                try:
                    if f.stat().st_size <= MAX_TOTAL and hashlib.sha256(f.read_bytes()).hexdigest() != self.gift_id:
                        self.import_gift(f)
                        return True
                except (GiftError, OSError):
                    log.exception("Could not open the gift")
        return False
