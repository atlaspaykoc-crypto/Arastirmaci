"""Ortam ayarları. Anahtarlar koda gömülmez."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

KOK = Path(__file__).resolve().parent.parent
HEDEF_SORU_SANIYE = 1000
GUVENLI_TAVAN = 8
WIKIPEDIA_TAVAN = 10
MIN_ONAY = 10
MIN_KAYNAK = 3
KAYNAK_BASI_TAVAN = 4
TUR_SAYISI = 2


def _yukle() -> None:
    load_dotenv(KOK / ".env")


@dataclass
class Ayar:
    xai_api_key: str
    xai_model: str
    gemini_api_key: str
    gemini_model: str
    perplexity_api_key: str
    perplexity_model: str
    anthropic_api_key: str
    anthropic_model: str
    openai_api_key: str
    openai_model: str
    google_client_id: str
    google_client_secret: str
    google_refresh_token: str
    google_access_token: str
    drive_klasor: str
    db_yol: Path
    onay: bool

    @classmethod
    def yukle(cls) -> "Ayar":
        _yukle()
        db = os.getenv("ARASTIRMACI_DB", "hazine.sqlite3")
        yol = Path(db)
        if not yol.is_absolute():
            yol = KOK / yol
        return cls(
            xai_api_key=os.getenv("XAI_API_KEY", "").strip(),
            xai_model=os.getenv("XAI_MODEL", "grok-4.7").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            perplexity_api_key=os.getenv("PERPLEXITY_API_KEY", "").strip(),
            perplexity_model=os.getenv("PERPLEXITY_MODEL", "perplexity/sonar").strip(),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
            anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5").strip(),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-6.1-terra").strip(),
            google_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
            google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
            google_refresh_token=os.getenv("GOOGLE_REFRESH_TOKEN", "").strip(),
            google_access_token=os.getenv("GOOGLE_ACCESS_TOKEN", "").strip(),
            drive_klasor=os.getenv("DRIVE_KLASOR", "Araştırmacı").strip() or "Araştırmacı",
            db_yol=yol,
            onay=os.getenv("ARASTIRMACI_ONAY", "").strip().upper() == "EVET",
        )

    def drive_hazir(self) -> bool:
        if self.google_access_token:
            return True
        return bool(
            self.google_client_id
            and self.google_client_secret
            and self.google_refresh_token
        )
