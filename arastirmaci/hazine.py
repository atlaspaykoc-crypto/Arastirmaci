"""Yerel bilgi hazinesi. Sorular, kontroller ve doğrulanmış iddialar."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path


SEMA = """
CREATE TABLE IF NOT EXISTS sorular (
    id INTEGER PRIMARY KEY,
    metin TEXT NOT NULL UNIQUE,
    konu TEXT,
    olusturma REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kontroller (
    id INTEGER PRIMARY KEY,
    soru_id INTEGER NOT NULL,
    kaynak TEXT NOT NULL,
    tur INTEGER NOT NULL,
    ham TEXT,
    hata TEXT,
    zaman REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS dogrulanan (
    id INTEGER PRIMARY KEY,
    metin TEXT NOT NULL,
    onay INTEGER NOT NULL,
    kaynaklar TEXT NOT NULL,
    zaman REAL NOT NULL,
    drive_dosya_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_kontroller_soru ON kontroller(soru_id);
"""


class Hazine:
    def __init__(self, yol: Path) -> None:
        self.yol = yol
        self.conn = sqlite3.connect(yol)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SEMA)
        self._soru_tampon: list[tuple[str, str, float]] = []
        self._kontrol_tampon: list[tuple] = []

    def kapat(self) -> None:
        self.bosalt()
        self.conn.close()

    def soru_ekle(self, metin: str, konu: str) -> int:
        self.bosalt()
        simdi = time.time()
        self.conn.execute(
            "INSERT OR IGNORE INTO sorular (metin, konu, olusturma) VALUES (?, ?, ?)",
            (metin, konu, simdi),
        )
        self.conn.commit()
        satir = self.conn.execute("SELECT id FROM sorular WHERE metin = ?", (metin,)).fetchone()
        return int(satir[0])

    def kontrol_ekle(
        self,
        soru_id: int,
        kaynak: str,
        tur: int,
        ham: str,
        hata: str | None,
    ) -> None:
        self._kontrol_tampon.append((soru_id, kaynak, tur, ham[:4000], hata, time.time()))
        if len(self._kontrol_tampon) >= 100:
            self.bosalt()

    def dogrulanan_ekle(self, metin: str, onay: int, kaynaklar: str) -> int:
        self.bosalt()
        cur = self.conn.execute(
            "INSERT INTO dogrulanan (metin, onay, kaynaklar, zaman) VALUES (?, ?, ?, ?)",
            (metin, onay, kaynaklar, time.time()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def drive_yaz(self, kimlikler: list[int], dosya_id: str) -> None:
        if not kimlikler:
            return
        self.conn.executemany(
            "UPDATE dogrulanan SET drive_dosya_id = ? WHERE id = ?",
            [(dosya_id, i) for i in kimlikler],
        )
        self.conn.commit()

    def bosalt(self) -> None:
        if self._kontrol_tampon:
            self.conn.executemany(
                "INSERT INTO kontroller (soru_id, kaynak, tur, ham, hata, zaman) VALUES (?, ?, ?, ?, ?, ?)",
                self._kontrol_tampon,
            )
            self._kontrol_tampon.clear()
            self.conn.commit()

    def istatistik(self) -> dict[str, int]:
        self.bosalt()
        def say(sql: str) -> int:
            return int(self.conn.execute(sql).fetchone()[0])

        return {
            "soru": say("SELECT COUNT(*) FROM sorular"),
            "kontrol": say("SELECT COUNT(*) FROM kontroller"),
            "dogrulanan": say("SELECT COUNT(*) FROM dogrulanan"),
            "drive": say("SELECT COUNT(*) FROM dogrulanan WHERE drive_dosya_id IS NOT NULL"),
        }
