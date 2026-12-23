"""turk-hukuku-ictihat MCP sunucusu.

Türk yargı kararlarını resmî kaynaktan arar ve getirir:
  - **adli yargı** (Yargıtay + Bölge Adliye + ilk derece) → Bedesten
  - **idari yargı** (Danıştay) → Bedesten
  - **anayasa yargısı** (AYM bireysel başvuru) → Kararlar Bilgi Bankası

Amaç: model bir karara atıf yaparken künyeyi (mahkeme, daire, esas/karar no, tarih)
**hafızadan değil resmî kaynaktan** alsın — sahte karar numarası üretmesin.

Çalıştırma:  python -m turk_hukuku_ictihat
Taşıma:      stdio (Claude Code / Codex / Gemini CLI ile uyumlu)
"""
from __future__ import annotations

from functools import partial
from typing import Literal

import anyio
from mcp.server.fastmcp import FastMCP

from . import consensus_kaynak as istemci

mcp = FastMCP("turk-hukuku-ictihat")

def _coz(mahkeme: str):
    m = (mahkeme or "adli").strip().lower()
    m = {"yargıtay":"yargitay", "danıştay":"idari", "danistay":"idari", "idare":"idari",
         "aym":"anayasa", "anayasa mahkemesi":"anayasa", "bireysel":"anayasa",
         "bireysel başvuru":"anayasa"}.get(m, m)
    if m not in ("adli", "idari", "anayasa", "yargitay", "bam", "emsal"):
        raise ValueError("Geçersiz mahkeme türü.")
    return m


# FastMCP senkron araçları event loop üzerinde çalıştırır; bloklayan HTTP çağrısı
# tüm sunucuyu kilitler, bu yüzden işi worker thread'e taşıyoruz.
@mcp.tool()
async def ictihat_ara(
    ifade: str = "", mahkeme: str = "adli", adet: int = 10, sayfa: int = 1,
    baslangic_tarihi: str | None = None, bitis_tarihi: str | None = None,
    siralama: Literal["en_yeni", "en_eski", "kaynak"] = "en_yeni",
) -> dict:
    """Türk yargı kararı arar; künye + atıf + `id` döndürür.

    Bir karara atıf yapmadan ÖNCE bunu çağır. Dönen her sonuç yapısal künye taşır
    (mahkeme, esas_no, karar_no, karar_tarihi) ve hazır bir `atif` dizesi verir —
    bunları aynen kullan, uydurma. Tam metin için sonuçtaki `id` ile aynı `mahkeme`
    değerini `karar_getir`'e geçir.

    mahkeme: "adli" (Yargıtay + Bölge Adliye + ilk derece, Bedesten — varsayılan),
             "idari" (Danıştay) ya da "anayasa" (AYM bireysel başvuru).
    "yargitay" ve "bam" aramayı ilgili mahkemeyle sınırlar.
    En yeni kararlar önce gelir. siralama="en_eski" ters yönde, "kaynak" doğal sırada arar.
    baslangic_tarihi ve bitis_tarihi karar gününü süzer. İki gün de dahildir.
    GG.AA.YYYY veya YYYY-MM-DD kullanın. Tarih verildiğinde ifade boş olabilir.
    Yalnız başlangıç verilirse bugün, yalnız bitiş verilirse 01.01.1900 diğer sınırdır.
    adet: en çok kaç sonuç (1-50). sayfa: sayfalama (1'den başlar).
    """
    m = _coz(mahkeme)
    sonuc = await anyio.to_thread.run_sync(partial(
        istemci.ara, m, ifade, adet=adet, sayfa=sayfa, baslangic_tarihi=baslangic_tarihi,
        bitis_tarihi=bitis_tarihi, siralama=siralama,
    ))
    sonuc["mahkeme_turu"] = m
    return sonuc


@mcp.tool()
async def karar_getir(karar_id: str, mahkeme: str = "adli") -> dict:
    """Bir kararın resmî TAM metnini getirir (id + mahkeme, ictihat_ara sonucundan).

    Dönen `metin` kararın künyesi + gerekçesi + hükmüdür. Metni ve künyeyi aynen
    aktar; esas/karar numarasını ve tarihi değiştirme. `mahkeme`, aramada kullandığın
    değerle aynı olmalı ("adli" → Bedesten, "idari" → Bedesten Danıştay, "anayasa" → AYM).
    """
    m = _coz(mahkeme)
    sonuc = await anyio.to_thread.run_sync(partial(istemci.karar, m, karar_id))
    sonuc["mahkeme_turu"] = m
    return sonuc



@mcp.tool()
async def kurum_karari_ara(kurum: Literal["rekabet", "kvkk"], ifade: str = "", sayfa: int = 1) -> dict:
    """Rekabet Kurulu kararlarını başlıkta, KVKK karar özetlerini kurumun sitesinde arar.
    Bir kaynak sayfasını döndürür. KVKK haber ve duyuruları elenir.
    Metni almak için aynı kurum ve id ile kurum_karari_getir kullanın."""
    from . import kurum as kaynak
    return await anyio.to_thread.run_sync(kaynak.ara, kurum, ifade, sayfa)


@mcp.tool()
async def kurum_karari_getir(kurum: Literal["rekabet", "kvkk"], karar_id: str) -> dict:
    """Resmî Rekabet Kurulu PDF metnini veya KVKK'nın yayımladığı karar özetini getirir."""
    from . import kurum as kaynak
    return await anyio.to_thread.run_sync(kaynak.getir, kurum, karar_id)


@mcp.tool()
async def semantik_ara(soru: str, kaynak: str = "anayasa", on_arama: str = "",
                       sayfa: int = 1, adet: int = 5) -> dict:
    """Türkçe soruyu yerel dil modeliyle aday kararların anlamına göre karşılaştırır.
    Kaynak olarak anayasa, yargitay, bam, adli, idari, emsal, kvkk veya rekabet seçin.
    on_arama verilirse bu ifade resmî sitede adayları bulur. Soru yalnız cihazda işlenir.
    Her çağrı bir kaynak sayfasını tarar. İlk model indirmesi için internet gerekir.
    Sonuçta kıyaslanan alan, aday sayısı, eşleşen pasaj ve sıralama puanı bulunur."""
    from . import semantik
    kaynak = kaynak.strip().lower()
    tur = kaynak if kaynak in ("kvkk", "rekabet") else _coz(kaynak)
    return await anyio.to_thread.run_sync(semantik.ara, soru, tur, on_arama, sayfa, adet)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
