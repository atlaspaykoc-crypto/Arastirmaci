"""İddiaları kümeler. Yalnızca 10 onay ve en az 3 kaynak geçince doğrulanır."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

STOP = {
    "ve", "ile", "bir", "bu", "şu", "o", "da", "de", "mi", "mı", "mu", "mü",
    "için", "olan", "olarak", "çok", "daha", "en", "gibi", "kadar", "sonra",
    "önce", "diye", "ama", "fakat", "ya", "veya", "hem", "her", "ne", "ki",
    "the", "a", "an", "of", "in", "on", "is", "are", "to", "and", "for",
}


def norm(metin: str) -> str:
    s = unicodedata.normalize("NFKC", metin).casefold()
    s = s.replace("'", " ").replace("’", " ").replace("`", " ")
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    kelimeler = [k for k in s.split() if k not in STOP and len(k) > 1]
    return " ".join(kelimeler)


def benzerlik(a: str, b: str) -> float:
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    kesisim = len(ta & tb)
    jaccard = kesisim / len(ta | tb)
    kucuk = min(len(ta), len(tb))
    if kucuk >= 4 and kesisim / kucuk >= 0.85:
        return max(jaccard, 0.85)
    return jaccard


@dataclass
class Kume:
    metin: str
    norm: str
    kaynaklar: list[str] = field(default_factory=list)
    referanslar: set[str] = field(default_factory=set)
    dogrulandi: bool = False

    @property
    def onay(self) -> int:
        return len(self.kaynaklar)

    @property
    def cesit(self) -> int:
        return len(set(self.kaynaklar))


class FikirBirligi:
    def __init__(
        self,
        min_onay: int = 10,
        min_kaynak: int = 3,
        kaynak_basi_tavan: int = 4,
        esik: float = 0.66,
    ) -> None:
        self.min_onay = min_onay
        self.min_kaynak = min_kaynak
        self.kaynak_basi_tavan = kaynak_basi_tavan
        self.esik = esik
        self.kumeler: list[Kume] = []

    def ekle(self, iddia: str, kaynak: str, referans: str) -> Kume | None:
        """Yeni doğrulanan kümeyi döndürür; aksi halde None."""
        n = norm(iddia)
        if len(n.split()) < 3 or not referans:
            return None
        kume = self._bul(iddia.strip(), n)
        if referans in kume.referanslar:
            return None
        if kume.kaynaklar.count(kaynak) >= self.kaynak_basi_tavan:
            kume.referanslar.add(referans)
            return None
        kume.referanslar.add(referans)
        kume.kaynaklar.append(kaynak)
        if len(iddia) > len(kume.metin):
            kume.metin = iddia.strip()
        if (
            not kume.dogrulandi
            and kume.onay >= self.min_onay
            and kume.cesit >= self.min_kaynak
        ):
            kume.dogrulandi = True
            return kume
        return None

    def _bul(self, metin: str, n: str) -> Kume:
        en_iyi: Kume | None = None
        skor = 0.0
        for kume in self.kumeler:
            s = benzerlik(n, kume.norm)
            if s > skor:
                skor = s
                en_iyi = kume
        if en_iyi is not None and skor >= self.esik:
            return en_iyi
        kume = Kume(metin=metin, norm=n)
        self.kumeler.append(kume)
        return kume

    def dogrulananlar(self) -> list[Kume]:
        return [k for k in self.kumeler if k.dogrulandi]
