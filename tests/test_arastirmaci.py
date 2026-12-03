"""Eşik ve hız testleri. Ağ yok."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from arastirmaci.ayar import Ayar
from arastirmaci.fikir import FikirBirligi, benzerlik, norm
from arastirmaci.kaynaklar import iddialari_ayikla
from arastirmaci.motor import calistir_hazine, tek_soru


class FikirTest(unittest.TestCase):
    def test_on_onay_uc_kaynak_gecer(self) -> None:
        fikir = FikirBirligi()
        iddia = "İzmir Türkiye ülkesinin bir şehridir"
        sonuc = None
        for kaynak in ("wikipedia-tr", "grok", "gemini", "claude", "chatgpt"):
            for tur in (1, 2):
                sonuc = fikir.ekle(iddia, kaynak, f"{kaynak}:{tur}") or sonuc
        self.assertIsNotNone(sonuc)
        self.assertTrue(fikir.kumeler[0].dogrulandi)
        self.assertGreaterEqual(fikir.kumeler[0].onay, 10)
        self.assertGreaterEqual(fikir.kumeler[0].cesit, 3)

    def test_dokuz_onay_gecmez(self) -> None:
        fikir = FikirBirligi()
        iddia = "Ankara Türkiye ülkesinin başkentidir tamamen"
        for kaynak in ("a", "b", "c"):
            for i in range(3):
                self.assertIsNone(fikir.ekle(iddia, kaynak, f"{kaynak}:{i}"))
        self.assertEqual(fikir.kumeler[0].onay, 9)
        self.assertFalse(fikir.kumeler[0].dogrulandi)

    def test_tek_kaynak_on_kez_gecmez(self) -> None:
        fikir = FikirBirligi()
        iddia = "Altın yoğun bir metaldir gerçekten"
        for i in range(12):
            fikir.ekle(iddia, "grok", f"grok:{i}")
        self.assertLess(fikir.kumeler[0].onay, 10)
        self.assertEqual(fikir.kumeler[0].cesit, 1)
        self.assertFalse(fikir.kumeler[0].dogrulandi)

    def test_iki_kaynak_yetmez(self) -> None:
        fikir = FikirBirligi()
        iddia = "Gümüş iletken bir metaldir gerçekten"
        for kaynak in ("a", "b"):
            for i in range(6):
                fikir.ekle(iddia, kaynak, f"{kaynak}:{i}")
        self.assertEqual(fikir.kumeler[0].cesit, 2)
        self.assertFalse(fikir.kumeler[0].dogrulandi)

    def test_benzer_cumleler_birlesir(self) -> None:
        a = norm("İzmir, Türkiye ülkesinin bir şehridir")
        b = norm("İzmir Türkiye ülkesinin bir şehridir")
        self.assertGreaterEqual(benzerlik(a, b), 0.66)
        c = norm("Altın yoğun bir metaldir")
        d = norm("Gümüş yoğun bir metaldir")
        self.assertLess(benzerlik(c, d), 0.66)

    def test_json_ayiklar(self) -> None:
        ham = 'not {"iddialar": ["İzmir bir liman kentidir."], "emin_olmadiklarin": []} trailing'
        self.assertEqual(iddialari_ayikla(ham), ["İzmir bir liman kentidir."])


class MotorTest(unittest.TestCase):
    def test_tek_soru_demo_on_kontrol(self) -> None:
        ayar = Ayar.yukle()
        fikir, kontrol, demo = asyncio.run(tek_soru(ayar, "İzmir nedir?", demo=True))
        self.assertTrue(demo)
        self.assertGreaterEqual(kontrol, 10)
        self.assertTrue(fikir.dogrulananlar())

    def test_hazine_saniyede_soru_sorar(self) -> None:
        ayar = Ayar.yukle()
        with tempfile.TemporaryDirectory() as klasor:
            ayar.db_yol = Path(klasor) / "hazine.sqlite3"
            istat = asyncio.run(
                calistir_hazine(
                    ayar,
                    sure=0.45,
                    saniye=1000,
                    demo=True,
                    sessiz=True,
                )
            )
        self.assertGreaterEqual(istat["sorulan"], 150)
        self.assertGreaterEqual(istat["dogrulanan"], 1)


if __name__ == "__main__":
    unittest.main()
