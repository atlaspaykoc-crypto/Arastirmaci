"""Doğrulanmış iddiaları okunur bir metne çevirir."""

from __future__ import annotations

from datetime import datetime, timezone

from arastirmaci.fikir import Kume


def rapor_metni(
    kumeler: list[Kume],
    *,
    baslik: str,
    kontrol_sayisi: int,
    notlar: list[str] | None = None,
) -> str:
    simdi = datetime.now(timezone.utc).astimezone()
    satirlar = [
        f"# {baslik}",
        "",
        f"- Üretim: {simdi.strftime('%Y-%m-%d %H:%M:%S %Z')}",
        "- Kural: bir iddia ancak en az 10 bağımsız onay ve en az 3 farklı kaynaktan gelirse yazılır.",
        f"- Bu dosyadaki doğrulanmış iddia: {len(kumeler)}",
        f"- İşlenen kontrol: {kontrol_sayisi}",
        "",
        "## Doğrulanmış bilgiler",
        "",
    ]
    if not kumeler:
        satirlar.append("_Bu turda eşiği geçen iddia yok. Dosya yine de denetim izi olarak duruyor._")
        satirlar.append("")
    for i, kume in enumerate(kumeler, 1):
        kaynak = ", ".join(sorted(set(kume.kaynaklar)))
        satirlar.append(f"### {i}. {kume.metin}")
        satirlar.append("")
        satirlar.append(f"- Onay: {kume.onay}")
        satirlar.append(f"- Kaynak çeşidi: {kume.cesit} ({kaynak})")
        satirlar.append("")
    if notlar:
        satirlar.append("## Denetim notları")
        satirlar.append("")
        satirlar.extend(f"- {n}" for n in notlar)
        satirlar.append("")
    satirlar.append(
        "Ham model çıktısı tek başına kanıt sayılmaz. Eşik, aynı iddianın ayrı kontrollerde tekrar edilmesidir."
    )
    satirlar.append("")
    return "\n".join(satirlar)
