"""Settings pages added in version 1.1: helpers, love notes (and the gift file), dress up."""
from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from PySide6.QtCore import QDate, QSize, Qt, QTime, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap, QRegion
from PySide6.QtWidgets import (QComboBox, QDateEdit, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QTimeEdit, QVBoxLayout, QWidget)

from core.companionship import OUTFITS
from core.keepsakes import GiftError
from ui import theme
from ui.controls import Card, Toggle
from utils.sound_utils import VoiceRecorder, play_file, stop_file
from utils.system_utils import log, resource_path

COMBO = """QComboBox, QDateEdit { background: #fdfaff; border: 1.5px solid #e9ddf2; border-radius: 13px; padding: 7px 12px; color: #5b4a6b;
    font: 13px "Segoe UI Variable Text","Segoe UI"; }
QComboBox:focus, QDateEdit:focus { border-color: #b9a6f2; }
QComboBox::drop-down { border: none; width: 22px; }
QDateEdit::up-button, QDateEdit::down-button { width: 0; }
QComboBox QAbstractItemView { background: white; border: 1px solid #f3d9e6; selection-background-color: #fff0f5; selection-color: #d64f82;
    color: #5b4a6b; outline: none; }"""
SUGGESTED = ["you miss me", "you're sad", "you can't sleep", "you had a great day", "you're stressed", "we had a fight"]


def small(text):
    w = QLabel(text, wordWrap=True)
    w.setIndent(0)
    w.setTextFormat(Qt.PlainText)
    w.setFont(theme.font(12))
    w.setStyleSheet("color: #7d6c8f; padding: 2px 0;")
    return w


def trimmed(path):
    """The picture without its empty margins."""
    pm = QPixmap(str(path))
    return pm.copy(QRegion(pm.mask()).boundingRect())


class RowList(QWidget):
    """A list of editable rows with a remove button each."""

    def __init__(self, make, on_change):
        super().__init__()
        self.make, self.on_change, self.rows = make, on_change, []
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 4, 0, 4)
        self.v.setSpacing(8)

    def add(self, data):
        w, read = self.make(data, self.on_change)
        host = QWidget()
        h = QHBoxLayout(host)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(w, 1)
        x = QPushButton("✕", cursor=Qt.PointingHandCursor)
        x.setProperty("kind", "quiet")
        x.setAccessibleName("Remove")
        x.clicked.connect(lambda: self._remove(host))
        h.addWidget(x, 0, Qt.AlignTop)
        self.v.addWidget(host)
        self.rows.append((host, read))
        return w

    def _remove(self, host):
        self.rows = [r for r in self.rows if r[0] is not host]
        host.hide()
        host.deleteLater()
        self.on_change()

    def fill(self, items):
        for host, _ in self.rows:
            host.hide()
            host.deleteLater()
        self.rows = []
        for i in items:
            self.add(i)

    def values(self):
        return [read() for _, read in self.rows]


class ExtraPages:
    """Mixed into SettingsWindow, whose row helpers it uses."""

    @property
    def keep(self):
        return self.app.extras.keepsakes

    # -- helpers ----------------------------------------------------------
    def _helpers(self, lay):
        c = Card("Gentle reminders")
        c.lay.addWidget(small("Little nudges besides water. They are not an alarm clock: the laptop has to be awake."))
        self.helper_rows = RowList(self._helper_row, lambda: self._helper_timer.start())
        self._helper_timer = QTimer(self, singleShot=True, interval=500)
        self._helper_timer.timeout.connect(self._save_helpers)
        self.helper_rows.fill(self.app.extras.helpers.items)
        c.lay.addWidget(self.helper_rows)
        c.row("", self._button("Add a reminder", lambda: self.helper_rows.add({"id": uuid.uuid4().hex[:8], "text": "", "on": True, "kind": "at",
                                                                               "time": "21:00", "minutes": 60})))
        lay.addWidget(c)
        c = Card("Focus time")
        c.lay.addWidget(small("Mimi naps and holds every reminder while you work, then celebrates and gives you a five minute break."))
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 8, 0, 0)
        for m in (15, 25, 45):
            h.addWidget(self._button(f"{m} minutes", lambda _=False, m=m: self.app.extras.start_focus(m)))
        h.addWidget(self._button("Stop", self.app.extras.stop_focus))
        h.addStretch()
        c.lay.addWidget(row)
        lay.addWidget(c)

    def _helper_row(self, d, changed):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        on = Toggle(d["on"], "Reminder on")
        text = QLineEdit(d["text"], maxLength=120, placeholderText="Take your medicine 💊")
        text.setAccessibleName("Reminder text")
        kind = QComboBox()
        kind.setStyleSheet(COMBO)
        kind.setAccessibleName("When")
        kind.addItem("Every day at", 0)
        for m in (20, 30, 45, 60, 90, 120, 180):
            kind.addItem(f"Every {m} min", m)
        kind.setCurrentIndex(0 if d["kind"] == "at" else max(1, kind.findData(d["minutes"])))
        at = QTimeEdit(QTime.fromString(d["time"], "HH:mm"))
        at.setDisplayFormat("hh:mm AP")
        at.setFixedWidth(104)
        at.setAlignment(Qt.AlignCenter)
        at.setAccessibleName("Time")
        at.setVisible(d["kind"] == "at")
        g.addWidget(on, 0, 0)
        g.addWidget(text, 0, 1, 1, 3)
        g.addWidget(kind, 1, 1)
        g.addWidget(at, 1, 2)
        g.setColumnStretch(3, 1)
        on.toggled.connect(lambda _: changed())
        text.textEdited.connect(lambda _: changed())
        kind.currentIndexChanged.connect(lambda i: (at.setVisible(i == 0), changed()))
        at.timeChanged.connect(lambda _: changed())
        return w, lambda: {"id": d["id"], "text": text.text(), "on": on.isChecked(), "kind": "at" if kind.currentIndex() == 0 else "every",
                           "minutes": kind.currentData() or 60, "time": at.time().toString("HH:mm")}

    def _save_helpers(self):
        self.app.extras.helpers.set_items(self.helper_rows.values())

    # -- love notes -------------------------------------------------------
    def _love(self, lay):
        k = self.keep
        self._love_timer = QTimer(self, singleShot=True, interval=500)
        self._love_timer.timeout.connect(self._save_love)
        soon = self._love_timer.start
        self.gift_label = small("")
        c = Card("A gift for you")
        c.lay.addWidget(self.gift_label)
        lay.addWidget(c)
        self.gift_card = c
        c = Card("When Mimi speaks up")
        c.row("Greetings", self._toggle("talk.greetings", "Greetings"), "Good morning, good night and the countdown.")
        c.row("Love notes", self._toggle("talk.love_notes", "Love notes"), "One every couple of hours, if there are any.")
        c.row("Photo memories", self._toggle("talk.photos", "Photo memories"), "One a day.")
        lay.addWidget(c)

        c = Card("Write something for Mimi to say")
        c.lay.addWidget(small("Fill this in here, then save it as a gift file for someone else's Mimi, or just keep it for yours."))
        self.from_name = QLineEdit(k.mine["from_name"], maxLength=24, placeholderText="Your name")
        self.from_name.setFixedWidth(200)
        self.from_name.setAccessibleName("Signed by")
        self.from_name.textEdited.connect(lambda _: soon())
        c.row("Signed by", self.from_name)
        c.row("Love notes", None, "One per line.")
        self.notes = QPlainTextEdit("\n".join(k.mine["notes"]))
        self.notes.setPlaceholderText("I miss you already.\nYou looked so pretty yesterday.\nCall me when you read this!")
        self.notes.setAccessibleName("Love notes, one per line")
        self.notes.setMinimumHeight(120)
        self.notes.textChanged.connect(soon)
        c.lay.addWidget(self.notes)
        lay.addWidget(c)

        c = Card("Open when...")
        c.lay.addWidget(small("Letters she opens when she needs them. Empty ones are not included."))
        self.envelopes = RowList(self._envelope_row, soon)
        self.envelopes.fill(k.mine["envelopes"] or [{"title": t, "text": ""} for t in SUGGESTED[:3]])
        c.lay.addWidget(self.envelopes)
        c.row("", self._button("Add a letter", self._add_envelope))
        lay.addWidget(c)

        c = Card("Special days")
        c.lay.addWidget(small("Every year on that day: a party hat, confetti and your message."))
        self.days = RowList(self._day_row, soon)
        self.days.fill(k.mine["days"])
        c.lay.addWidget(self.days)
        c.row("", self._button("Add a day", lambda: self.days.add({"name": "", "date": "", "message": ""})))
        cd = k.mine["countdown"]
        self.cd_title = QLineEdit(cd["title"], maxLength=60, placeholderText="we meet")
        self.cd_title.setAccessibleName("Countdown to")
        self.cd_title.textEdited.connect(lambda _: soon())
        self.cd_date = self._date(cd["date"], soon)
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(self.cd_title, 1)
        h.addWidget(self.cd_date)
        c.row("Countdown", None, "Shown on her card, like \"12 days until we meet\".")
        c.lay.addWidget(row)
        lay.addWidget(c)

        c = Card("Photos and voice")
        c.row("Photo memories", self._button("Add photos", self._add_photos), "Small copies are kept. JPG, PNG or WebP.")
        self.photos = RowList(self._photo_row, self._photos_changed)
        self.photos.fill(k.mine["photos"])
        c.lay.addWidget(self.photos)
        self.recorder = VoiceRecorder()
        self.rec_button = self._button("Record", self._record)
        self.play_button = self._button("Play", lambda: play_file(self.keep.root / "mine" / self.keep.mine["voice"]))
        self.drop_button = self._button("Remove", self._drop_voice, "quiet")
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        for b in (self.rec_button, self._button("Choose a file", self._pick_voice), self.play_button, self.drop_button):
            h.addWidget(b)
        h.addStretch()
        self.voice_row = c.row("Voice note", None, "Up to a minute from your microphone, or a WAV or MP3 file.")
        c.lay.addWidget(row)
        self._rec_limit = QTimer(self, singleShot=True, interval=60_000)
        self._rec_limit.timeout.connect(self._record)
        lay.addWidget(c)

        c = Card("Gift file")
        c.lay.addWidget(small("Save everything above as one file and send it next to MimiSetup.exe. If both are in the same folder when she "
                              "installs, Mimi finds it by herself. Anyone who has the file can read it, so share it privately."))
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 8, 0, 0)
        h.addWidget(self._button("Save gift file", self._export, "primary"))
        h.addWidget(self._button("Open a gift file", self._import))
        h.addStretch()
        c.lay.addWidget(row)
        lay.addWidget(c)
        self._voice_state()
        self._gift_state()

    def _add_envelope(self):
        used = {e["title"] for e in self.envelopes.values()}
        self.envelopes.add({"title": next((t for t in SUGGESTED if t not in used), ""), "text": ""})

    def _envelope_row(self, d, changed):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(5)
        title = QLineEdit(d["title"], maxLength=40, placeholderText="you miss me")
        title.setAccessibleName("Open when")
        text = QPlainTextEdit(d["text"])
        text.setPlaceholderText("Your letter...")
        text.setAccessibleName("Letter")
        text.setFixedHeight(92)
        v.addWidget(title)
        v.addWidget(text)
        title.textEdited.connect(lambda _: changed())
        text.textChanged.connect(changed)
        return w, lambda: {"title": title.text(), "text": text.toPlainText()}

    def _date(self, iso, changed):
        w = QDateEdit(QDate.fromString(iso, "yyyy-MM-dd") if iso else QDate.currentDate())
        w.setCalendarPopup(False)
        w.setDisplayFormat("d MMM yyyy")
        w.setFixedWidth(124)
        w.setStyleSheet(COMBO)
        w.setAccessibleName("Date")
        w.dateChanged.connect(lambda _: changed())
        return w

    def _day_row(self, d, changed):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        name = QLineEdit(d["name"], maxLength=40, placeholderText="Your birthday")
        name.setAccessibleName("Name of the day")
        date = self._date(d["date"], changed)
        msg = QLineEdit(d["message"], maxLength=400, placeholderText="Happy birthday, my love! 🎂")
        msg.setAccessibleName("Message")
        g.addWidget(name, 0, 0)
        g.addWidget(date, 0, 1)
        g.addWidget(msg, 1, 0, 1, 2)
        for e in (name, msg):
            e.textEdited.connect(lambda _: changed())
        return w, lambda: {"name": name.text(), "date": date.date().toString("yyyy-MM-dd"), "message": msg.text()}

    def _save_love(self):
        title = self.cd_title.text()
        self.keep.update(from_name=self.from_name.text(), notes=self.notes.toPlainText().splitlines(), envelopes=self.envelopes.values(),
                         days=self.days.values(),
                         countdown={"title": title, "date": self.cd_date.date().toString("yyyy-MM-dd") if title.strip() else ""})

    def _photo_row(self, d, changed):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        pic = QLabel()
        pm = QPixmap(str(self.keep.root / "mine" / d["file"]))
        dpr = self.devicePixelRatioF()
        pm = pm.scaled(int(54 * dpr), int(54 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        pic.setPixmap(pm)
        pic.setFixedWidth(60)
        cap = QLineEdit(d["caption"], maxLength=80, placeholderText="Caption")
        cap.setAccessibleName("Photo caption")
        cap.textEdited.connect(lambda _: changed())
        h.addWidget(pic)
        h.addWidget(cap, 1)
        return w, lambda: {"file": d["file"], "caption": cap.text()}

    def _photos_changed(self):
        now = self.photos.values()
        for gone in {p["file"] for p in self.keep.mine["photos"]} - {p["file"] for p in now}:
            self.keep.remove_photo(gone)
        self.keep.update(photos=now)

    def _add_photos(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose photos", "", "Photos (*.jpg *.jpeg *.png *.webp)")
        bad = [Path(f).name for f in files if not self.keep.add_photo(f)]
        if files:
            self.photos.fill(self.keep.mine["photos"])
        if bad:
            QMessageBox.information(self, "Photos", "These could not be added:\n" + "\n".join(bad[:6]))

    def _voice_state(self):
        have, rec = bool(self.keep.mine["voice"]), self.recorder.recording
        self.rec_button.setText("Stop recording" if rec else "Record again" if have else "Record")
        self.play_button.setVisible(have and not rec)
        self.drop_button.setVisible(have and not rec)

    def _record(self):
        self._rec_limit.stop()
        if self.recorder.recording:
            tmp = Path(tempfile.gettempdir()) / f"mimi-{uuid.uuid4().hex[:8]}.wav"
            try:
                self.recorder.stop(tmp)
                self.keep.set_voice(tmp)
            except OSError as e:
                QMessageBox.information(self, "Voice note", f"The recording could not be saved.\n{e}")
            tmp.unlink(missing_ok=True)
        else:
            stop_file()
            try:
                self.recorder.start()
                self._rec_limit.start()
            except OSError as e:
                log.warning("Recording failed: %s", e)
                QMessageBox.information(self, "Voice note", "No microphone is available. Check Windows Settings > Privacy > Microphone.")
        self._voice_state()

    def _pick_voice(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose a voice note", "", "Sound (*.wav *.mp3)")
        if f and not self.keep.set_voice(f):
            QMessageBox.information(self, "Voice note", "Please choose a WAV or MP3 file smaller than 8 MB.")
        self._voice_state()

    def _drop_voice(self):
        stop_file()
        self.keep.clear_voice()
        self._voice_state()

    def _export(self):
        self._save_love()
        m = self.keep.mine
        if not (m["notes"] or m["envelopes"] or m["days"] or m["photos"] or m["voice"] or m["countdown"]["date"]):
            return QMessageBox.information(self, "Gift file", "Write at least one note, letter or special day first.")
        f, _ = QFileDialog.getSaveFileName(self, "Save gift file", "For you.mimigift", "Mimi gift (*.mimigift)")
        if f:
            try:
                self.keep.export_gift(f)
                QMessageBox.information(self, "Gift file", "Saved! Send it together with MimiSetup.exe.")
            except OSError as e:
                QMessageBox.warning(self, "Gift file", f"It could not be saved there.\n{e}")

    def _import(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open a gift file", "", "Mimi gift (*.mimigift)")
        if f:
            try:
                self.keep.import_gift(f)
            except GiftError as e:
                return QMessageBox.information(self, "Gift file", str(e))
            self._gift_state()
            self.app.extras.announce_gift()

    def _gift_state(self):
        g = self.keep.gift
        self.gift_card.setVisible(self.keep.has_gift())
        who = g["from_name"] or "Someone who loves you"
        n = len(g["envelopes"])
        self.gift_label.setText(f"{who} tucked surprises inside Mimi. They appear little by little"
                                + (f", and {n} letter{'s are' if n != 1 else ' is'} waiting under \"Open when...\" in her menu." if n else "."))

    # -- dress up ---------------------------------------------------------
    def _dress_up(self, lay):
        c = Card("Outfits")
        self.bond_label = small("")
        c.lay.addWidget(self.bond_label)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.outfit_buttons = {}
        for i, (key, name, level) in enumerate(OUTFITS):
            b = QPushButton(name, checkable=True, cursor=Qt.PointingHandCursor)
            b.setMinimumHeight(74)
            b.setIconSize(QSize(46, 46))
            if key != "none":
                b.setIcon(QIcon(trimmed(resource_path("assets", "outfits", f"{key}.webp"))))
            b.setStyleSheet("QPushButton { padding: 6px 8px; text-align: left; border-radius: 16px; }"
                            "QPushButton:checked { background: #fff0f5; border: 2px solid #ff9dbd; color: #d64f82; }"
                            "QPushButton:disabled { color: #857894; background: #faf7fc; }")
            b.clicked.connect(lambda _=False, k=key: self.s.set("companions.outfit", k))
            grid.addWidget(b, i // 3, i % 3)
            self.outfit_buttons[key] = b
        c.lay.addLayout(grid)
        c.row("Festive surprises", self._toggle("companions.festive", "Festive surprises"),
              "A Santa hat at Christmas, a party hat at New Year, diyas at Diwali. Your own outfit comes first.")
        lay.addWidget(c)
        self._sync["companions.outfit"] = lambda _: self._outfit_state()
        c = Card("Her corner")
        c.row("Cushion", self._toggle("companions.cushion", "Cushion"))
        c.row("Scratching post", self._toggle("companions.post", "Scratching post"))
        c.row("Mochi, a ginger friend", self._toggle("companions.friend", "Second kitten"), "Sits nearby, plays and naps with her. Uses a little more power.")
        c.row("Drifting past", self._segments("companions.season", [("auto", "Season"), ("snow", "Snow"), ("petals", "Petals"), ("leaves", "Leaves"),
                                                                 ("off", "Off")], "Seasonal effect"))
        lay.addWidget(c)
        self.app.extras.friendship.level_up.connect(lambda _: self._outfit_state())
        self._outfit_state()

    def _outfit_state(self):
        f = self.app.extras.friendship
        self.bond_label.setText(f"Friendship level {f.level}: {f.title()}. Playing, cuddles and water check-ins unlock more.")
        mine = self.s.get("companions.outfit")
        for key, name, level in OUTFITS:
            b, ok = self.outfit_buttons[key], f.unlocked(key)
            b.setEnabled(ok)
            b.setChecked(key == mine)
            b.setText(name if ok else f"{name}\nLevel {level}")

    def leave_extra_pages(self):
        """The window is closing: keep unsaved typing, stop the microphone."""
        if self._helper_timer.isActive():
            self._helper_timer.stop()
            self._save_helpers()
        if self._love_timer.isActive():
            self._love_timer.stop()
            self._save_love()
        self._rec_limit.stop()
        self.recorder.cancel()
        stop_file()
        self._voice_state()
