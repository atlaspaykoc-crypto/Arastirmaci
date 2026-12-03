"""Google Drive'a yalnızca doğrulanmış raporu yükler."""

from __future__ import annotations

import json
import secrets
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import aiohttp

from arastirmaci.ayar import Ayar, KOK

KAPSAM = "https://www.googleapis.com/auth/drive.file"
YONLENDIRME = "http://127.0.0.1:8765/"


class DriveHatasi(RuntimeError):
    pass


async def _jeton(session: aiohttp.ClientSession, ayar: Ayar) -> str:
    if ayar.google_access_token:
        return ayar.google_access_token
    if not ayar.drive_hazir():
        raise DriveHatasi(
            "Drive anahtarı yok. .env içine Google OAuth yazın veya `python -m arastirmaci google-giris` çalıştırın."
        )
    async with session.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": ayar.google_client_id,
            "client_secret": ayar.google_client_secret,
            "refresh_token": ayar.google_refresh_token,
            "grant_type": "refresh_token",
        },
    ) as resp:
        veri = await resp.json(content_type=None)
        if resp.status != 200 or "access_token" not in veri:
            raise DriveHatasi(f"Jeton yenilenemedi: {str(veri)[:240]}")
        return str(veri["access_token"])


async def _klasor(session: aiohttp.ClientSession, jeton: str, ad: str) -> str:
    sorgu = (
        f"name = '{ad.replace(chr(39), '')}' and "
        "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    async with session.get(
        "https://www.googleapis.com/drive/v3/files",
        headers={"Authorization": f"Bearer {jeton}"},
        params={"q": sorgu, "fields": "files(id,name)", "pageSize": "1"},
    ) as resp:
        veri = await resp.json(content_type=None)
        if resp.status != 200:
            raise DriveHatasi(f"Klasör aranamadı: {str(veri)[:240]}")
    dosyalar = veri.get("files") or []
    if dosyalar:
        return str(dosyalar[0]["id"])
    async with session.post(
        "https://www.googleapis.com/drive/v3/files",
        headers={"Authorization": f"Bearer {jeton}"},
        json={"name": ad, "mimeType": "application/vnd.google-apps.folder"},
    ) as resp:
        veri = await resp.json(content_type=None)
        if resp.status not in (200, 201) or "id" not in veri:
            raise DriveHatasi(f"Klasör açılamadı: {str(veri)[:240]}")
        return str(veri["id"])


async def yukle(ayar: Ayar, dosya_adi: str, icerik: str) -> str:
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        jeton = await _jeton(session, ayar)
        klasor = await _klasor(session, jeton, ayar.drive_klasor)
        sinir = "arastirmaci" + secrets.token_hex(8)
        meta = json.dumps(
            {
                "name": dosya_adi,
                "parents": [klasor],
                "mimeType": "text/markdown",
            },
            ensure_ascii=False,
        )
        govde = (
            f"--{sinir}\r\n"
            "Content-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{meta}\r\n"
            f"--{sinir}\r\n"
            "Content-Type: text/markdown; charset=UTF-8\r\n\r\n"
            f"{icerik}\r\n"
            f"--{sinir}--\r\n"
        )
        async with session.post(
            "https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart", "fields": "id,name,webViewLink"},
            headers={
                "Authorization": f"Bearer {jeton}",
                "Content-Type": f"multipart/related; boundary={sinir}",
            },
            data=govde.encode("utf-8"),
        ) as resp:
            veri = await resp.json(content_type=None)
            if resp.status not in (200, 201) or "id" not in veri:
                raise DriveHatasi(f"Yükleme olmadı: {str(veri)[:300]}")
            return str(veri["id"])


def google_giris(ayar: Ayar) -> None:
    if not ayar.google_client_id or not ayar.google_client_secret:
        raise SystemExit("GOOGLE_CLIENT_ID ve GOOGLE_CLIENT_SECRET .env içinde olmalı.")
    durum = secrets.token_urlsafe(16)
    parametre = urllib.parse.urlencode(
        {
            "client_id": ayar.google_client_id,
            "redirect_uri": YONLENDIRME,
            "response_type": "code",
            "scope": KAPSAM,
            "access_type": "offline",
            "prompt": "consent",
            "state": durum,
        }
    )
    adres = "https://accounts.google.com/o/oauth2/v2/auth?" + parametre
    kutu: dict[str, str] = {}

    class Isleyici(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            sorgu = urllib.parse.urlparse(self.path).query
            veri = urllib.parse.parse_qs(sorgu)
            if veri.get("state", [""])[0] != durum:
                self.send_response(400)
                self.end_headers()
                return
            kutu["code"] = veri.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("Araştırmacı bağlandı. Bu sekmeyi kapatabilirsiniz.".encode("utf-8"))

        def log_message(self, fmt: str, *args: object) -> None:
            return

    print("Tarayıcı açılıyor. Redirect URI olarak şunu tanımlı olsun:", YONLENDIRME)
    webbrowser.open(adres)
    sunucu = HTTPServer(("127.0.0.1", 8765), Isleyici)
    sunucu.handle_request()
    kod = kutu.get("code", "")
    if not kod:
        raise SystemExit("Yetki kodu gelmedi.")
    import urllib.request

    govde = urllib.parse.urlencode(
        {
            "code": kod,
            "client_id": ayar.google_client_id,
            "client_secret": ayar.google_client_secret,
            "redirect_uri": YONLENDIRME,
            "grant_type": "authorization_code",
        }
    ).encode()
    istek = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=govde,
        method="POST",
    )
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        jeton = json.loads(yanit.read().decode("utf-8"))
    yenile = jeton.get("refresh_token", "")
    if not yenile:
        raise SystemExit("refresh_token gelmedi. Cloud konsolunda erişim türü çevrimdışı olmalı.")
    (KOK / "token.json").write_text(json.dumps({"refresh_token": yenile}, indent=2), encoding="utf-8")
    print("GOOGLE_REFRESH_TOKEN=")
    print(yenile)
    print("Bu değeri .env dosyasına yazın. token.json da kaydedildi ve git'e girmez.")
