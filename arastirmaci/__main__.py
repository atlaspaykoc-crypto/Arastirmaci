"""Araştırmacı komut satırı.

    python -m arastirmaci sor "İzmir hangi ülkededir?"
    python -m arastirmaci hazine --sure 30
    python -m arastirmaci hazine --onay EVET
    python -m arastirmaci google-giris
    python -m arastirmaci durum
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from arastirmaci.ayar import HEDEF_SORU_SANIYE, MIN_KAYNAK, MIN_ONAY, Ayar
from arastirmaci.drive import google_giris
from arastirmaci.hazine import Hazine
from arastirmaci.kaynaklar import eksik_anahtarlar, kaynaklari_kur
from arastirmaci.motor import _kaydet, calistir_hazine, tek_soru


def _ayar(args: argparse.Namespace) -> Ayar:
    ayar = Ayar.yukle()
    onay = getattr(args, "onay", "") or ""
    if str(onay).upper() == "EVET":
        ayar.onay = True
    db = getattr(args, "db", "") or ""
    if db:
        ayar.db_yol = Path(db)
    return ayar


async def _sor(ayar: Ayar, soru: str, demo: bool) -> int:
    kaynaklar = kaynaklari_kur(ayar, demo)
    print(f"Kaynaklar: {', '.join(k.ad for k in kaynaklar)}")
    if not demo and len(kaynaklar) < MIN_KAYNAK:
        print(
            f"En az {MIN_KAYNAK} kaynak gerekir. Eksik: {', '.join(eksik_anahtarlar(ayar))}. "
            "Drive'a yüklenmeyecek."
        )
    fikir, kontrol, demo_var = await tek_soru(ayar, soru, demo=demo)
    geçen = fikir.dogrulananlar()
    print(f"Kontrol: {kontrol}. Eşik: {MIN_ONAY} onay / {MIN_KAYNAK} kaynak. Geçen: {len(geçen)}.")
    if not geçen:
        print("Hiçbir iddia 10 onayı geçemedi. Drive'a bir şey yüklenmedi.")
        return 2
    hazine = Hazine(ayar.db_yol)
    try:
        await _kaydet(
            ayar,
            hazine,
            geçen,
            kontrol,
            demo_var,
            sessiz=False,
        )
    finally:
        hazine.kapat()
    for kume in geçen:
        print(f"- ({kume.onay} onay, {kume.cesit} kaynak) {kume.metin}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ayrıştırıcı = argparse.ArgumentParser(
        prog="arastirmaci",
        description="Wikipedia, Grok, Gemini, Perplexity, Claude ve ChatGPT ile doğrulayıp Drive'a yazar.",
    )
    alt = ayrıştırıcı.add_subparsers(dest="komut", required=True)

    p_sor = alt.add_parser("sor", help="Tek soruyu kaynaklarda en az 10 kontrole kadar yokla")
    p_sor.add_argument("soru")
    p_sor.add_argument("--demo", action="store_true", help="Ağ yok, uydurma uzlaşı")
    p_sor.add_argument("--db", default="")

    p_h = alt.add_parser("hazine", help="Bilgi hazinesini soru sorarak büyüt")
    p_h.add_argument("--sure", type=float, default=0, help="Kaç saniye. 0 = durdurana kadar")
    p_h.add_argument("--saniye", type=float, default=HEDEF_SORU_SANIYE, help="Hedef soru/sn")
    p_h.add_argument("--onay", default="", help="Gerçek 1000/sn için EVET")
    p_h.add_argument("--demo", action="store_true")
    p_h.add_argument("--db", default="")

    alt.add_parser("google-giris", help="Drive refresh token al")
    p_d = alt.add_parser("durum", help="Hazine sayaçları")
    p_d.add_argument("--db", default="")

    args = ayrıştırıcı.parse_args(argv)
    ayar = _ayar(args)

    if args.komut == "google-giris":
        google_giris(ayar)
        return 0
    if args.komut == "durum":
        hazine = Hazine(ayar.db_yol)
        try:
            istat = hazine.istatistik()
        finally:
            hazine.kapat()
        print(
            f"soru={istat['soru']} kontrol={istat['kontrol']} "
            f"dogrulanan={istat['dogrulanan']} drive={istat['drive']}"
        )
        return 0
    try:
        if args.komut == "sor":
            return asyncio.run(_sor(ayar, args.soru, args.demo))
        istat = asyncio.run(
            calistir_hazine(
                ayar,
                sure=args.sure,
                saniye=args.saniye,
                demo=args.demo,
            )
        )
    except KeyboardInterrupt:
        print("\nDurduruldu. Hazine dosyada duruyor.")
        return 0
    print(
        f"Bitti. Sorulan={istat['sorulan']} üretilen={istat['uretilen']} "
        f"doğrulanan={istat['dogrulanan']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
