# Araştırmacı

Wikipedia (TR ve EN), Grok, Gemini, Perplexity, Claude ve ChatGPT aynı iddiayı ayrı ayrı yoklar. Bir cümle **ancak 10 onay** ve **en az 3 farklı kaynak** biriktirirse doğrulanmış sayılır ve Google Drive klasörüne (`Araştırmacı`) markdown olarak yüklenir. Onayı yetmeyen bilgi yüklenmez.

Depo adı GitHub yüzünden `Arastirmaci`. GitHub depo adında `ş`, `ı`, `ç` tutmuyor.

## Kurulum

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

`.env` içine kendi API anahtarlarını yaz. Anahtar repoya girmez.

## Tek soru

```bash
python -m arastirmaci sor "İzmir hangi ülkededir?"
```

Her hazır kaynak soruyu birden fazla turda yeniden cevaplar. Tur sayısı, 10 onaya yetişecek kadar açılır (kaynak başına en fazla 4 oy). Ağ olmadan akışı görmek için:

```bash
python -m arastirmaci sor "İzmir nedir?" --demo
```

Demo uzlaşısı uydurmadır ve Drive'a yüklenmez.

## Bilgi hazinesi, saniyede 1000 soru

```bash
python -m arastirmaci hazine --sure 60
```

Motorun hedefi saniyede 1000 sorudur (`--saniye 1000`). İki sınır vardır:

1. **Güvenli mod (varsayılan).** Ücretli modellere giden çağrı saniyede 8 ile sınırlıdır. Gerçek 1000 çağrı/sn için bilinçli olarak `--onay EVET` ver. Bu, dakikada çok yüksek token faturası ve kota demektir.
2. **Wikipedia her zaman en fazla 10 istek/sn.** Wikimedia sunucusuna 1000 istek/sn gönderilmez. 1000'lik hız, onay verilmiş ücretli kaynaklara dağılır; viki sırasını bekletmez.

Doğrulanan iddialar `cikti/` altına da yazılır. Drive bağlıysa aynı dosya `Araştırmacı` klasörüne gider.

```bash
python -m arastirmaci durum
```

Konu listesi `konular.txt` içindedir. Satır eklemek hazinenin sorduğu soruları değiştirir.

## Drive

Google Cloud'da bir OAuth istemcisi aç. Redirect URI:

`http://127.0.0.1:8765/`

Kapsam yalnızca uygulamanın kendi oluşturduğu dosyalar: `drive.file`.

```bash
python -m arastirmaci google-giris
```

Basılan `GOOGLE_REFRESH_TOKEN` değerini `.env` dosyasına koy.

## Doğrulama kuralı

- Aynı kaynaktan gelen tekrarlar sınırlıdır (varsayılan 4). Bir model kendi kendini 10 kez onaylayamaz.
- En az 3 kaynak adı gerekir. Yalnızca Wikipedia TR+EN yetmez; bir model anahtarı daha olmalıdır.
- Cümleler normalleştirilip benzerlikle birleşir. Kısa veya boş cevap oy sayılmaz.
