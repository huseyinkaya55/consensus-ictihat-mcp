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

from . import belge_arama, yayinlar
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
async def karar_getir(karar_id: str, mahkeme: str = "adli", soru: str = "") -> dict:
    """Bir kararın resmî TAM metnini getirir (id + mahkeme, ictihat_ara sonucundan).

    Soru verilirse mahkemenin kendi gerekçesini ve hükmünü ayrıca ayırır. Dönen `metin` kararın künyesi + gerekçesi + hükmüdür. Metni ve künyeyi aynen
    aktar; esas/karar numarasını ve tarihi değiştirme. `mahkeme`, aramada kullandığın
    değerle aynı olmalı ("adli" → Bedesten, "idari" → Bedesten Danıştay, "anayasa" → AYM).
    """
    m = _coz(mahkeme)
    sonuc = await anyio.to_thread.run_sync(partial(istemci.karar, m, karar_id))
    sonuc["mahkeme_turu"] = m
    if soru.strip() and m not in ("anayasa",):
        from . import gerekce, konu
        sonuc["gerekce_kaniti"]=gerekce.sec(sonuc["metin"],konu.kavramlar(soru))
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
                       sayfa: int = 1, adet: int = 5, inceleme_limiti: int | None = None) -> dict:
    """Türkçe soruyu yerel dil modeliyle aday kararların anlamına göre karşılaştırır.
    Kaynak olarak anayasa, yargitay, bam, adli, idari, emsal, kvkk veya rekabet seçin.
    on_arama verilirse bu ifade resmî sitede adayları bulur. Soru yalnız cihazda işlenir.
    Birden çok resmî sorgunun adaylarını birleştirir, yeterli pasaj kanıtı yoksa boş sonuç döner. İlk model indirmesi için internet gerekir.
    Sonuçta kıyaslanan alan, aday sayısı, eşleşen pasaj ve sıralama puanı bulunur."""
    from . import semantik
    kaynak = kaynak.strip().lower()
    tur = kaynak if kaynak in ("kvkk", "rekabet") else _coz(kaynak)
    return await anyio.to_thread.run_sync(semantik.ara, soru, tur, on_arama, sayfa, adet, inceleme_limiti)



@mcp.tool()
async def atif_denetle(karar_id: str, kaynak: str = "yargitay", alinti: str = "",
                       esas_no: str = "", karar_no: str = "") -> dict:
    """Resmî metinde birebir alıntıyı ve yargı kararının başlığında E/K numarasını sınar."""
    from .denetim import denetle
    tur = kaynak if kaynak in ("rekabet", "kvkk") else _coz(kaynak)
    return await anyio.to_thread.run_sync(denetle, tur, karar_id, alinti, esas_no, karar_no)


@mcp.tool()
async def kik_karar_ara(ifade: str = "", sayfa: int = 1, adet: int = 10) -> dict:
    """KİK'in açık duyuru dizinindeki numaralı kurul kararlarını konu veya numarayla arar."""
    return await anyio.to_thread.run_sync(yayinlar.kik_ara, ifade, sayfa, adet)


@mcp.tool()
async def kik_karar_getir(karar_id: str) -> dict:
    """KİK aramasındaki duyuru kimliğinden resmî PDF'yi, EKAP karar bağlantısından resmî metni getirir."""
    islem = yayinlar.ekap_getir if karar_id.startswith("https://") else yayinlar.kik_getir
    return await anyio.to_thread.run_sync(islem, karar_id)


@mcp.tool()
async def aihm_ara(ifade: str, dil: Literal["ENG","FRE","TUR","hepsi"]="ENG", sayfa: int=1, adet: int=10,
                   arama_alani: Literal["metin","dava_adi"]="metin") -> dict:
    """HUDOC AİHM hükümlerini başvuru numarası veya metin ifadesiyle seçili dilde arar."""
    return await anyio.to_thread.run_sync(yayinlar.aihm_ara, ifade, dil, sayfa, adet, arama_alani)


@mcp.tool()
async def aihm_getir(karar_id: str) -> dict:
    """HUDOC sonucundaki kimlikle kararın yayımlanmış metnini getirir."""
    return await anyio.to_thread.run_sync(yayinlar.aihm_getir, karar_id)


@mcp.tool()
async def sigorta_tahkim_dergileri() -> dict:
    """Sigorta Tahkim Komisyonunun yayımladığı karar dergilerini en yeni sayıdan başlayarak listeler."""
    return await anyio.to_thread.run_sync(belge_arama.dergiler)


@mcp.tool()
async def sigorta_tahkim_dergisinde_ara(sayi: int, ifade: str, sayfa: int = 1, adet: int = 10) -> dict:
    """Seçilen derginin PDF metninde ifadeyi arar. Her eşleşen sayfadan ilk pasajı ve sayfa bağlantısını getirir."""
    return await anyio.to_thread.run_sync(belge_arama.dergide_ara, sayi, ifade, sayfa, adet)


@mcp.tool()
async def sigorta_tahkim_sayfa_getir(sayi: int, pdf_sayfasi: int) -> dict:
    """Dergideki bir PDF sayfasının metnini getirir. Kararın devamı için izleyen sayfaları açın."""
    return await anyio.to_thread.run_sync(belge_arama.dergi_sayfasi, sayi, pdf_sayfasi)


@mcp.tool()
async def mevzuat_icinde_ara(mevzuat_id: str, ifade: str, sayfa: int = 1, adet: int = 10) -> dict:
    """Mevzuat aramasından seçilen belgenin tam metninde ifadeyi arar ve kaynak pasajlarını döndürür."""
    return await anyio.to_thread.run_sync(belge_arama.mevzuat_icinde, mevzuat_id, ifade, sayfa, adet)


@mcp.tool()
async def mevzuat_ara(ifade: str, sayfa: int=1, adet: int=10) -> dict:
    """Mevzuat adını veya numarasını Adalet Bakanlığı kaynağında arar."""
    return await anyio.to_thread.run_sync(yayinlar.mevzuat_ara, ifade, sayfa, adet)


@mcp.tool()
async def mevzuat_getir(mevzuat_id: str, madde_no: str = "") -> dict:
    """Madde numarası verilirse o maddeyi, boşsa düzenlemenin metnini getirir."""
    if madde_no:
        return await anyio.to_thread.run_sync(yayinlar.mevzuat_madde, mevzuat_id, madde_no)
    return await anyio.to_thread.run_sync(yayinlar.mevzuat_getir, mevzuat_id)


@mcp.tool()
async def resmi_gazete_fihrist(tarih: str, mukerrer: int = 0) -> dict:
    """YYYY-AA-GG tarihindeki Resmî Gazete'nin bağlantılı düzenlemelerini listeler."""
    return await anyio.to_thread.run_sync(yayinlar.gazete, tarih, mukerrer)


@mcp.tool()
async def resmi_gazete_getir(tarih: str, belge_id: str, mukerrer: int = 0) -> dict:
    """Fihristteki belge kimliğini aynı sayı üzerinden doğrulayıp yazının metnini getirir."""
    return await anyio.to_thread.run_sync(yayinlar.gazete_getir, tarih, belge_id, mukerrer)



@mcp.tool()
async def emsalleri_karsilastir(karar_kimlikleri: list[str], mahkeme: str = "yargitay") -> dict:
    """Aynı kaynaktan iki ile beş yargı kararının metin başlığı ve sonuç bölümünü yan yana verir."""
    from .denetim import karsilastir
    return await anyio.to_thread.run_sync(karsilastir, karar_kimlikleri, _coz(mahkeme))


@mcp.tool()
async def lehe_aleyhe_emsal_ara(olay: str, konu_ifadesi: str, talep: str,
                                bakis: Literal["talep_eden", "talebe_karsi"] = "talep_eden",
                                adet: int = 2, inceleme_limiti: int = 12) -> dict:
    """Aynı olayda seçilen taraf lehine ve aleyhine Yargıtay hukuk emsallerini arar.
    Olay anlatımı cihazda işlenir. Dış kaynağa yalnız kişisel bilgi içermeyen konu_ifadesi
    ve talep gönderilir. Örnek konu 'tahliye taahhüdü', talep 'itirazın kaldırılması'.
    Her iki yönde doğrulanan kararın gerekçesini aynen, hükmünü, künyesini ve kaynağını verir.
    Talep hakkında açık daire gerekçesi bulunamayan yönde sonuç boş kalır."""
    from . import yon
    return await anyio.to_thread.run_sync(yon.ara, olay, konu_ifadesi, talep, bakis, adet, inceleme_limiti)


@mcp.tool()
async def kurum_bultenleri_listele(kurum: Literal["spk","reklam"], yil: int, sayfa: int=1) -> dict:
    """SPK veya Reklam Kurulu resmî PDF bültenlerini yıl ve katalog sayfasıyla listeler."""
    from . import bulten
    rows=await anyio.to_thread.run_sync(bulten.liste,kurum,yil,sayfa)
    return dict(kurum=kurum,yil=yil,katalog_sayfasi=sayfa,bultenler=rows)

@mcp.tool()
async def kurum_bulteninde_ara(kurum: Literal["spk","reklam"], yil: int, sayi: int, ifade: str,
                                katalog_sayfasi: int=1, sayfa: int=1, adet: int=10) -> dict:
    """Listelenen bültenin tamamında ifadeyi arar. PDF sayfası, pasaj ve resmî bağlantıyı verir."""
    from . import bulten
    return await anyio.to_thread.run_sync(bulten.ara,kurum,yil,sayi,ifade,katalog_sayfasi,sayfa,adet)

def main() -> None:
    import sys
    if sys.platform == "win32":
        # İlk NumPy yüklemesi Windows'ta MCP iş parçacığında takılabiliyor.
        import os
        os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
        import numpy
    mcp.run()


if __name__ == "__main__":
    main()
