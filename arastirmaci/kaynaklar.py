"""Wikipedia, Grok, Gemini, Perplexity, Claude ve ChatGPT sorguları."""

from __future__ import annotations

import json
import re
import zlib
from dataclasses import dataclass

import aiohttp

from arastirmaci.ayar import Ayar

SISTEM = (
    "Sen olgu denetçisisin. Yalnızca JSON döndür, başka metin yazma. "
    'Şema: {"iddialar": ["tek cümlelik doğrulanabilir iddia"], "emin_olmadiklarin": []}. '
    "Uydurma. Emin değilsen iddiayı yazma. Her iddia tek başına okununca anlaşılır olsun. "
    "En fazla 5 iddia."
)

UA = "Arastirmaci/1.0 (https://github.com/atlaspaykoc-crypto/Arastirmaci; olgu denetimi)"


@dataclass
class Sonuc:
    kaynak: str
    iddialar: list[str]
    ham: str
    hata: str | None = None
    demo: bool = False


def iddialari_ayikla(ham: str) -> list[str]:
    temiz = ham.strip()
    if not temiz:
        return []
    temiz = re.sub(r"```(?:json)?", "", temiz).strip()
    try:
        start = temiz.index("{")
        obj, _ = json.JSONDecoder().raw_decode(temiz[start:])
    except (ValueError, json.JSONDecodeError):
        obj = None
    if isinstance(obj, dict):
        ham_liste = obj.get("iddialar") or obj.get("claims") or []
        if isinstance(ham_liste, list):
            cikti = []
            for oge in ham_liste:
                s = str(oge).strip()
                if len(s) >= 12:
                    cikti.append(s[:400])
            if cikti:
                return cikti[:5]
    satirlar = []
    for satir in temiz.splitlines():
        s = satir.strip(" \t-*•")
        if len(s) >= 20:
            satirlar.append(s[:400])
    return satirlar[:5]


def _metin_topla(obj: object, derinlik: int = 0) -> str:
    if derinlik > 8 or obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, list):
        return "\n".join(_metin_topla(x, derinlik + 1) for x in obj)
    if not isinstance(obj, dict):
        return ""
    parca: list[str] = []
    for anahtar in ("output_text", "reasoning_content", "text"):
        deger = obj.get(anahtar)
        if isinstance(deger, str):
            parca.append(deger)
    icerik = obj.get("content")
    if isinstance(icerik, str):
        parca.append(icerik)
    elif isinstance(icerik, (dict, list)):
        parca.append(_metin_topla(icerik, derinlik + 1))
    if "parts" in obj:
        parca.append(_metin_topla(obj["parts"], derinlik + 1))
    if "choices" in obj:
        for secim in obj["choices"]:
            if isinstance(secim, dict):
                parca.append(_metin_topla(secim.get("message", secim), derinlik + 1))
    if isinstance(obj.get("output"), list):
        parca.append(_metin_topla(obj["output"], derinlik + 1))
    if isinstance(obj.get("candidates"), list):
        parca.append(_metin_topla(obj["candidates"], derinlik + 1))
    return "\n".join(p for p in parca if p)


def _soru_metni(soru: str, tur: int) -> str:
    ek = ""
    if tur > 1:
        ek = (
            f" Bu {tur}. bağımsız kontroldür. Önceki cevabı tekrar etme zorunluluğun yok; "
            "yalnızca hâlâ emin olduğun iddiaları yaz."
        )
    return f"Soru: {soru}\nKaynaklarını zihninde çarpıştır ve yalnız dayanıklı iddiaları yaz.{ek}"


class DemoKaynak:
    """Ağ yok. Bütün demo kaynakları aynı soruda aynı iddiayı söyler."""

    demo = True

    def __init__(self, ad: str) -> None:
        self.ad = ad

    async def sor(self, session: aiohttp.ClientSession, soru: str, tur: int) -> Sonuc:
        del session, tur
        n = zlib.crc32(soru.encode("utf-8")) & 0xFFFFFFFF
        iddia = f"Olgu{n % 100000} kayittir{n % 99991} benzersiz{n % 88873} iddia{n % 77773}."
        return Sonuc(kaynak=self.ad, iddialar=[iddia], ham=iddia, demo=True)


class Wikipedia:
    demo = False

    def __init__(self, dil: str) -> None:
        self.dil = dil
        self.ad = f"wikipedia-{dil}"

    async def sor(self, session: aiohttp.ClientSession, soru: str, tur: int) -> Sonuc:
        arama = soru if tur <= 1 else f"{soru} tarih yer"
        try:
            baslik = await self._ara(session, arama)
            if not baslik:
                return Sonuc(self.ad, [], "", hata="arama sonucu yok")
            ozet = await self._ozet(session, baslik, tur)
        except Exception as exc:  # ağ hataları kayda geçer, döngü ölmez
            return Sonuc(self.ad, [], "", hata=str(exc)[:300])
        iddialar = _cumleler(ozet)
        return Sonuc(self.ad, iddialar, ozet[:4000], hata=None if iddialar else "özet yok")

    async def _ara(self, session: aiohttp.ClientSession, arama: str) -> str:
        url = f"https://{self.dil}.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": arama,
            "srlimit": "1",
            "format": "json",
            "utf8": "1",
            "maxlag": "5",
        }
        async with session.get(url, params=params, headers={"User-Agent": UA}) as resp:
            veri = await resp.json(content_type=None)
        if resp.status != 200:
            raise RuntimeError(f"wikipedia arama {resp.status}")
        aramalar = veri.get("query", {}).get("search", [])
        if not aramalar:
            return ""
        return str(aramalar[0].get("title", ""))

    async def _ozet(self, session: aiohttp.ClientSession, baslik: str, tur: int) -> str:
        url = f"https://{self.dil}.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "prop": "extracts",
            "explaintext": "1",
            "exchars": "1600" if tur > 1 else "900",
            "redirects": "1",
            "titles": baslik,
            "format": "json",
            "utf8": "1",
            "maxlag": "5",
        }
        async with session.get(url, params=params, headers={"User-Agent": UA}) as resp:
            veri = await resp.json(content_type=None)
        if resp.status != 200:
            raise RuntimeError(f"wikipedia özet {resp.status}")
        sayfalar = veri.get("query", {}).get("pages", {})
        for sayfa in sayfalar.values():
            return str(sayfa.get("extract") or "")
        return ""


def _cumleler(ozet: str) -> list[str]:
    parcalar = re.split(r"(?<=[.!?])\s+", ozet.strip())
    cikti = []
    for cumle in parcalar:
        s = cumle.strip()
        if 40 <= len(s) <= 320 and "kaynakça" not in s.casefold():
            cikti.append(s)
        if len(cikti) == 5:
            break
    return cikti


class _Sohbet:
    demo = False

    def __init__(self, ad: str, anahtar: str, model: str) -> None:
        self.ad = ad
        self.anahtar = anahtar
        self.model = model

    async def sor(self, session: aiohttp.ClientSession, soru: str, tur: int) -> Sonuc:
        try:
            ham = await self._cagir(session, _soru_metni(soru, tur))
        except Exception as exc:
            return Sonuc(self.ad, [], "", hata=str(exc)[:300])
        iddialar = iddialari_ayikla(ham)
        return Sonuc(self.ad, iddialar, ham[:4000], hata=None if iddialar else "iddia çıkmadı")

    async def _cagir(self, session: aiohttp.ClientSession, soru: str) -> str:
        raise NotImplementedError


class Grok(_Sohbet):
    async def _cagir(self, session: aiohttp.ClientSession, soru: str) -> str:
        async with session.post(
            "https://api.x.ai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.anahtar}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": SISTEM},
                    {"role": "user", "content": soru},
                ],
            },
        ) as resp:
            veri = await resp.json(content_type=None)
            if resp.status != 200:
                raise RuntimeError(f"grok {resp.status} {str(veri)[:180]}")
        return _metin_topla(veri)


class ChatGPT(_Sohbet):
    async def _cagir(self, session: aiohttp.ClientSession, soru: str) -> str:
        async with session.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.anahtar}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": SISTEM},
                    {"role": "user", "content": soru},
                ],
            },
        ) as resp:
            veri = await resp.json(content_type=None)
            if resp.status != 200:
                raise RuntimeError(f"chatgpt {resp.status} {str(veri)[:180]}")
        return _metin_topla(veri)


class Claude(_Sohbet):
    async def _cagir(self, session: aiohttp.ClientSession, soru: str) -> str:
        async with session.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.anahtar,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": self.model,
                "max_tokens": 1024,
                "system": SISTEM,
                "messages": [{"role": "user", "content": soru}],
            },
        ) as resp:
            veri = await resp.json(content_type=None)
            if resp.status != 200:
                raise RuntimeError(f"claude {resp.status} {str(veri)[:180]}")
        return _metin_topla(veri)


class Gemini(_Sohbet):
    async def _cagir(self, session: aiohttp.ClientSession, soru: str) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        async with session.post(
            url,
            params={"key": self.anahtar},
            json={
                "contents": [
                    {"role": "user", "parts": [{"text": SISTEM + "\n\n" + soru}]}
                ],
                "generationConfig": {"maxOutputTokens": 1024},
            },
        ) as resp:
            veri = await resp.json(content_type=None)
            if resp.status != 200:
                raise RuntimeError(f"gemini {resp.status} {str(veri)[:180]}")
        return _metin_topla(veri)


class Perplexity(_Sohbet):
    async def _cagir(self, session: aiohttp.ClientSession, soru: str) -> str:
        async with session.post(
            "https://api.perplexity.ai/v1/agent",
            headers={"Authorization": f"Bearer {self.anahtar}"},
            json={
                "model": self.model,
                "input": SISTEM + "\n\n" + soru,
                "tools": [{"type": "web_search"}],
            },
        ) as resp:
            veri = await resp.json(content_type=None)
            if resp.status != 200:
                raise RuntimeError(f"perplexity {resp.status} {str(veri)[:180]}")
        return _metin_topla(veri)


def kaynaklari_kur(ayar: Ayar, demo: bool) -> list:
    if demo:
        return [
            DemoKaynak(ad)
            for ad in (
                "wikipedia-tr",
                "wikipedia-en",
                "grok",
                "gemini",
                "perplexity",
                "claude",
                "chatgpt",
            )
        ]
    liste: list = [Wikipedia("tr"), Wikipedia("en")]
    if ayar.xai_api_key:
        liste.append(Grok("grok", ayar.xai_api_key, ayar.xai_model))
    if ayar.gemini_api_key:
        liste.append(Gemini("gemini", ayar.gemini_api_key, ayar.gemini_model))
    if ayar.perplexity_api_key:
        liste.append(Perplexity("perplexity", ayar.perplexity_api_key, ayar.perplexity_model))
    if ayar.anthropic_api_key:
        liste.append(Claude("claude", ayar.anthropic_api_key, ayar.anthropic_model))
    if ayar.openai_api_key:
        liste.append(ChatGPT("chatgpt", ayar.openai_api_key, ayar.openai_model))
    return liste


def eksik_anahtarlar(ayar: Ayar) -> list[str]:
    eksik = []
    if not ayar.xai_api_key:
        eksik.append("XAI_API_KEY")
    if not ayar.gemini_api_key:
        eksik.append("GEMINI_API_KEY")
    if not ayar.perplexity_api_key:
        eksik.append("PERPLEXITY_API_KEY")
    if not ayar.anthropic_api_key:
        eksik.append("ANTHROPIC_API_KEY")
    if not ayar.openai_api_key:
        eksik.append("OPENAI_API_KEY")
    return eksik
