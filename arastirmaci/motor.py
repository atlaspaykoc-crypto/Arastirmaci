"""Soru hızı, doğrulama döngüsü ve tek soruluk kontrol."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import aiohttp

from arastirmaci.ayar import (
    GUVENLI_TAVAN,
    KAYNAK_BASI_TAVAN,
    KOK,
    MIN_KAYNAK,
    MIN_ONAY,
    TUR_SAYISI,
    WIKIPEDIA_TAVAN,
    Ayar,
)
from arastirmaci.fikir import FikirBirligi, Kume
from arastirmaci.hazine import Hazine
from arastirmaci.kaynaklar import Sonuc, eksik_anahtarlar, kaynaklari_kur
from arastirmaci.rapor import rapor_metni

KALIPLAR = (
    "{k} nedir?",
    "{k} ne zaman başlamıştır?",
    "{k} nerede bulunur?",
    "{k} ile ilgili ölçülebilir bir olgu nedir?",
    "{k} konusunda karıştırılan bir yanlış ve doğrusu nedir?",
    "{k} kimle veya hangi kurumla ilişkilidir?",
    "{k} hangi koşullarda geçerlidir?",
    "{k} hakkında bir neden-sonuç ilişkisi nedir?",
)
DILIMLER = (
    "",
    " Yalnızca tarih ve sayı iste.",
    " Yalnızca yer iste.",
    " Yalnızca kişi veya kurum iste.",
    " Yalnızca teknik tanım iste.",
)


def tur_hesap(kaynak_sayisi: int) -> int:
    if kaynak_sayisi <= 0:
        return TUR_SAYISI
    gerek = (MIN_ONAY + kaynak_sayisi - 1) // kaynak_sayisi
    return max(TUR_SAYISI, min(KAYNAK_BASI_TAVAN, gerek))


def konulari_oku() -> list[str]:
    yol = KOK / "konular.txt"
    if yol.exists():
        satirlar = []
        for satir in yol.read_text(encoding="utf-8").splitlines():
            s = satir.strip()
            if s and not s.startswith("#"):
                satirlar.append(s)
        if satirlar:
            return satirlar
    return ["Türkiye", "İzmir", "fotosentez", "Ay", "DNA"]


class HizKapisi:
    """Saniyedeki izin verilen iş sayısı. Başta bir saniyelik patlamaya izin verir."""

    def __init__(self, saniyede: float) -> None:
        self.saniyede = max(0.1, float(saniyede))
        self.pay = self.saniyede
        self.son = time.monotonic()

    def _doldur(self) -> None:
        simdi = time.monotonic()
        gecen = simdi - self.son
        self.son = simdi
        self.pay = min(self.saniyede, self.pay + gecen * self.saniyede)

    def hazir(self) -> bool:
        self._doldur()
        return self.pay >= 1.0

    async def bekle(self) -> None:
        while True:
            self._doldur()
            if self.pay >= 1.0:
                self.pay -= 1.0
                return
            await asyncio.sleep(max(0.0, (1.0 - self.pay) / self.saniyede))


class SoruUreteci:
    def __init__(self, konular: list[str]) -> None:
        self.konular = konular
        self.i = 0
        self.kalip = 0
        self.dilim = 0
        self.tur = 0

    def sonraki(self) -> tuple[str, str]:
        konu = self.konular[self.i % len(self.konular)]
        self.i += 1
        metin = KALIPLAR[self.kalip].format(k=konu) + DILIMLER[self.dilim]
        if self.tur:
            metin += f" Tekrar turu {self.tur}."
        if self.i % len(self.konular) == 0:
            self.kalip += 1
            if self.kalip >= len(KALIPLAR):
                self.kalip = 0
                self.dilim += 1
                if self.dilim >= len(DILIMLER):
                    self.dilim = 0
                    self.tur += 1
        return metin, konu


@dataclass
class Aktif:
    id: int
    metin: str
    konu: str
    rezerve: set[tuple[str, int]] = field(default_factory=set)
    gelen: set[tuple[str, int]] = field(default_factory=set)

    def slot(self, adlar: list[str], tur_sayisi: int, wiki_hazir: bool) -> tuple[str, int] | None:
        for tur in range(1, tur_sayisi + 1):
            for ad in adlar:
                if (ad, tur) in self.rezerve:
                    continue
                if ad.startswith("wikipedia") and not wiki_hazir:
                    continue
                return ad, tur
        return None

    def bitti(self, adlar: list[str], tur_sayisi: int) -> bool:
        gerek = {(ad, tur) for ad in adlar for tur in range(1, tur_sayisi + 1)}
        return gerek <= self.gelen


def _ad_sirasi(adlar: list[str]) -> list[str]:
    diger = [a for a in adlar if not a.startswith("wikipedia")]
    viki = [a for a in adlar if a.startswith("wikipedia")]
    return diger + viki


def _sec(
    aktifler: list[Aktif],
    adlar: list[str],
    tur_sayisi: int,
    wiki_hazir: bool,
) -> tuple[Aktif, tuple[str, int]] | None:
    sirali = sorted(aktifler, key=lambda a: (-len(a.rezerve), a.id))
    for soru in sirali:
        bulunan = soru.slot(adlar, tur_sayisi, wiki_hazir)
        if bulunan:
            return soru, bulunan
    return None


@dataclass
class _Geldi:
    soru_id: int
    anahtar: tuple[str, int]
    sonuc: Sonuc


async def tek_soru(ayar: Ayar, soru: str, *, demo: bool) -> tuple[FikirBirligi, int, bool]:
    kaynaklar = kaynaklari_kur(ayar, demo)
    demo_var = any(getattr(k, "demo", False) for k in kaynaklar)
    turler = tur_hesap(len(kaynaklar))
    tavan = max(KAYNAK_BASI_TAVAN, turler)
    fikir = FikirBirligi(MIN_ONAY, MIN_KAYNAK, tavan)
    kontrol = 0
    timeout = aiohttp.ClientTimeout(total=50)
    async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": "Arastirmaci/1.0"}) as session:
        for tur in range(1, turler + 1):
            sonuclar = await asyncio.gather(
                *(k.sor(session, soru, tur) for k in kaynaklar),
                return_exceptions=True,
            )
            for kaynak, sonuc in zip(kaynaklar, sonuclar):
                kontrol += 1
                if isinstance(sonuc, Exception):
                    continue
                referans = f"tek:{tur}:{kaynak.ad}"
                for iddia in sonuc.iddialar:
                    fikir.ekle(iddia, kaynak.ad, referans)
    return fikir, kontrol, demo_var


async def calistir_hazine(
    ayar: Ayar,
    *,
    sure: float,
    saniye: float,
    demo: bool,
    sessiz: bool = False,
) -> dict[str, int]:
    kaynaklar = kaynaklari_kur(ayar, demo)
    if not kaynaklar:
        raise RuntimeError("Hiç kaynak yok.")
    demo_var = any(getattr(k, "demo", False) for k in kaynaklar)
    turler = tur_hesap(len(kaynaklar))
    tavan = max(KAYNAK_BASI_TAVAN, turler)
    fikir = FikirBirligi(MIN_ONAY, MIN_KAYNAK, tavan)
    hazine = Hazine(ayar.db_yol)
    uretici = SoruUreteci(konulari_oku())
    harita = {k.ad: k for k in kaynaklar}
    adlar = _ad_sirasi(list(harita))
    hizli = demo_var or ayar.onay
    gercek_hiz = saniye if hizli else min(saniye, GUVENLI_TAVAN)
    hiz = HizKapisi(gercek_hiz)
    viki_hiz = HizKapisi(10000 if demo_var else WIKIPEDIA_TAVAN)
    havuz_hedef = 32 if hizli else 8
    inflight_tavan = max(64, int(gercek_hiz * 2)) if hizli else 16

    if not sessiz:
        print(f"Araştırmacı hazinesi. Hedef {int(saniye)} soru/sn, uygulanan tavan {gercek_hiz:.0f}/sn.")
        if not demo_var and not ayar.onay:
            print(
                f"Güvenli mod açık. Ücretli API'ye gerçek {int(saniye)}/sn için komuta --onay EVET ekleyin. "
                "Bu, yüksek fatura ve kota riski demektir."
            )
        if not demo_var:
            print(f"Wikipedia en fazla {WIKIPEDIA_TAVAN} istek/sn. Wikimedia'ya 1000/sn gönderilmez.")
        if len(kaynaklar) < MIN_KAYNAK:
            eksik = ", ".join(eksik_anahtarlar(ayar)) or "kaynak yok"
            print(f"Uyarı: {MIN_KAYNAK} kaynak şartı yok. Eksik anahtarlar: {eksik}")
            print("Eşiği geçmeyen bilgi Drive'a yüklenmez.")

    dur = asyncio.Event()
    bitirme: asyncio.Task[None] | None = None
    if sure and sure > 0:

        async def _bitir() -> None:
            await asyncio.sleep(sure)
            dur.set()

        bitirme = asyncio.create_task(_bitir())

    aktif: list[Aktif] = []
    indeks: dict[int, Aktif] = {}
    kuyruk: list[_Geldi] = []
    inflight = 0
    sorulan = 0
    uretilen = 0
    dogrulanan = 0
    bekleyen: list[Kume] = []
    son_rapor = time.monotonic()
    son_log = time.monotonic()
    pencere = 0
    gorevler: set[asyncio.Task[None]] = set()
    timeout = aiohttp.ClientTimeout(total=45)
    baglanti = aiohttp.TCPConnector(limit=inflight_tavan)

    async def _cagir(soru: Aktif, ad: str, tur: int, session: aiohttp.ClientSession) -> None:
        nonlocal inflight
        try:
            sonuc = await harita[ad].sor(session, soru.metin, tur)
        except Exception as exc:
            sonuc = Sonuc(ad, [], "", hata=str(exc)[:300])
        kuyruk.append(_Geldi(soru.id, (ad, tur), sonuc))
        inflight -= 1

    def _isle() -> None:
        nonlocal dogrulanan
        while kuyruk:
            geldi = kuyruk.pop()
            soru = indeks.get(geldi.soru_id)
            if soru is None:
                continue
            soru.gelen.add(geldi.anahtar)
            hazine.kontrol_ekle(
                geldi.soru_id,
                geldi.anahtar[0],
                geldi.anahtar[1],
                geldi.sonuc.ham,
                geldi.sonuc.hata,
            )
            referans = f"{geldi.soru_id}:{geldi.anahtar[0]}:{geldi.anahtar[1]}"
            for iddia in geldi.sonuc.iddialar:
                yeni = fikir.ekle(iddia, geldi.anahtar[0], referans)
                if yeni is not None:
                    dogrulanan += 1
                    bekleyen.append(yeni)
        biten = [s for s in aktif if s.bitti(adlar, turler)]
        for soru in biten:
            aktif.remove(soru)
            indeks.pop(soru.id, None)

    try:
        async with aiohttp.ClientSession(timeout=timeout, connector=baglanti) as session:
            while True:
                _isle()
                if dur.is_set() and inflight == 0:
                    break
                if not dur.is_set():
                    while len(aktif) < havuz_hedef:
                        metin, konu = uretici.sonraki()
                        sid = hazine.soru_ekle(metin, konu)
                        soru = Aktif(sid, metin, konu)
                        aktif.append(soru)
                        indeks[sid] = soru
                        uretilen += 1
                    secim = _sec(aktif, adlar, turler, viki_hiz.hazir() or demo_var)
                    if secim is None:
                        if inflight == 0:
                            await asyncio.sleep(0.01)
                        else:
                            await asyncio.sleep(0.005)
                        continue
                    await hiz.bekle()
                    if dur.is_set():
                        continue
                    soru, (ad, tur) = secim
                    if ad.startswith("wikipedia") and not demo_var:
                        await viki_hiz.bekle()
                    soru.rezerve.add((ad, tur))
                    inflight += 1
                    sorulan += 1
                    pencere += 1
                    gorev = asyncio.create_task(_cagir(soru, ad, tur, session))
                    gorevler.add(gorev)
                    gorev.add_done_callback(gorevler.discard)
                else:
                    await asyncio.sleep(0.01)

                simdi = time.monotonic()
                if not sessiz and simdi - son_log >= 1:
                    print(
                        f"sorulan/sn={pencere} toplam_soru={sorulan} "
                        f"uretilen={uretilen} dogrulanan={dogrulanan} inflight={inflight}"
                    )
                    pencere = 0
                    son_log = simdi
                if bekleyen and (simdi - son_rapor >= 20 or len(bekleyen) >= 8):
                    paket = bekleyen[:]
                    bekleyen.clear()
                    son_rapor = simdi
                    await _kaydet(ayar, hazine, paket, sorulan, demo_var, sessiz)
    finally:
        if bitirme is not None and not bitirme.done():
            bitirme.cancel()
        _isle()
        hazine.bosalt()
        if bekleyen:
            paket = bekleyen[:]
            bekleyen.clear()
            await _kaydet(ayar, hazine, paket, sorulan, demo_var, sessiz)
        hazine.kapat()

    return {"sorulan": sorulan, "uretilen": uretilen, "dogrulanan": dogrulanan}


async def _kaydet(
    ayar: Ayar,
    hazine: Hazine,
    kumeler: list[Kume],
    kontrol: int,
    demo: bool,
    sessiz: bool,
) -> Path | None:
    if not kumeler:
        return None
    klasor = KOK / "cikti"
    klasor.mkdir(exist_ok=True)
    ad = "Arastirmaci-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".md"
    metin = rapor_metni(
        kumeler,
        baslik="Araştırmacı doğrulanmış bilgiler",
        kontrol_sayisi=kontrol,
        notlar=["Demo çıktısıdır; Drive'a yüklenmedi."] if demo else None,
    )
    yol = klasor / ad
    yol.write_text(metin, encoding="utf-8")
    kimlikler = []
    if not demo:
        for kume in kumeler:
            kimlikler.append(
                hazine.dogrulanan_ekle(
                    kume.metin,
                    kume.onay,
                    ",".join(sorted(set(kume.kaynaklar))),
                )
            )
    if demo:
        if not sessiz:
            print(f"Demo doğrulandı, Drive atlandı: {yol.name} ({len(kumeler)} iddia)")
        return yol
    if not ayar.drive_hazir():
        if not sessiz:
            print(f"Drive bağlı değil. Rapor yerelde kaldı: {yol}")
        return yol
    from arastirmaci.drive import yukle

    dosya_id = await yukle(ayar, ad, metin)
    hazine.drive_yaz(kimlikler, dosya_id)
    if not sessiz:
        print(f"Drive'a yüklendi: {dosya_id}")
    return yol
