"""Yargıtay hukuk kararlarında talep hakkında açık gerekçeyi ve yönünü bul."""
import re
from datetime import datetime
from itertools import zip_longest

import httpx

from . import consensus_kaynak, konu, gerekce
from .denetim import metin_kunyesi

SONUC = re.compile(r"^\s*(?:SONUÇ|HÜKÜM|KARAR SONUCU)\s*[:.\-]", re.I | re.M)
AKTARIM = re.compile(
    r"\b(?:ileri sür|belirtmiştir|savunmuş|talep etmiştir|iddia et|"
    r"dilekçesinde|gerekçesi şöyledir|muhalefet şerhi|karşı oy|karşıoy|"
    r"karşı görüş|beyan etmiştir|vekiline göre)"
)
GEREK = r"\s+karar\s+verilmesi\s+gerekirken\b"
USUL = re.compile(r"\b(?:görevsiz|yetkisiz|usulden|husumet|dava şartı|tefrik|eksik inceleme)")
GENEL = {"karar", "talep", "istem", "gerekçe", "davacı", "davalı", "mahkeme"}


def _ifade(s):
    if not 1 <= len(s.strip()) <= 100 or not re.fullmatch(r"[^\W\d_]+(?:\s+[^\W\d_]+){0,9}", s.strip()):
        raise ValueError("Konu ve talep için yalnız sözcüklerden oluşan kısa hukuk terimleri girin.")
    return konu.duz(s)


def _yonler(paragraf, talep, karar_turu):
    """Yalnız dairenin hangi sonucu gerekli gördüğünü söyleyen cümleyi al."""
    s = konu.duz(paragraf)
    if AKTARIM.search(s) or USUL.search(s) or any(c in paragraf for c in '«»“”"'):
        return set()
    if karar_turu == "bozma":
        if not re.search(r"\b(?:doğru değildir|doğru görülmemiştir|isabetli değildir|bozmayı gerektirmiştir)\s*$", s):
            return set()
        bitis = GEREK
    else:
        # Yalnız dairenin bu talebe ilişkin açık onay cümlesi kabul edilir.
        bitis = r"\s+karar verilmesi(?:nde (?:bir )?isabetsizlik (?:yoktur|bulunmamaktadır)| (?:yerindedir|isabetlidir))$"
    ad = r"\b" + re.escape(talep)
    istem = r"(?:\s+(?:isteminin|talebinin|isteğinin|davasının)|n[ıiuü]n)?"
    ret = ad + istem + r"\s+reddine" + bitis
    kabul = ad + istem + r"\s+kabulüne" + bitis
    dogrudan = ad + r"(?:na|ne|ya|ye|a|e|sına|sine)" + bitis
    bulunan = set()
    if re.search(ret, s):
        bulunan.add("ret")
    if re.search(kabul, s) or re.search(dogrudan, s):
        bulunan.add("kabul")
    return bulunan


def degerlendir(k, metin, olay, konu_ifadesi, talep):
    kunye = metin_kunyesi(metin)
    if any(not k.get(a) or k[a] != kunye[a] for a in ("esas_no", "karar_no")):
        return None
    ayrac = list(gerekce.HUKUM.finditer(metin))
    if len(ayrac) != 1:
        return None
    hukum = metin[ayrac[0].start():].strip()
    sonuc = konu.duz(hukum)
    islemler = set(re.findall(r"\b(?:bozulmasına|onanmasına)\b", sonuc))
    if len(islemler) != 1 or re.search(r"\b(?:kısmen|düzeltilerek|karşı oy|karşıoy|oyçokluğuyla|oyçokluğu)", sonuc):
        return None
    karar_turu = "bozma" if "bozulmasına" in islemler else "onama"
    once = metin[:ayrac[0].start()]
    if re.search(r"(?im)^\s*(?:KARŞI\s*OY|MUHALEFET ŞERHİ)\b", once):
        return None
    anahtar = konu.kavramlar(konu_ifadesi)
    olgular = [t for t in konu.kavramlar(olay) if t not in GENEL]
    paragraflar, _ = gerekce.bolumler(metin)
    kanitlar = []
    for p in paragraflar:
        yonler = _yonler(p, talep, karar_turu)
        if not yonler:
            continue
        duz = konu.duz(p)
        eslesen = konu.kanit(duz, olgular)
        if not anahtar or not set(anahtar) <= konu.kanit(duz, anahtar) or not konu.uygun(eslesen, olgular):
            continue
        for yon in yonler:
            kanitlar.append((yon, eslesen, p))
    if len({yon for yon, _, _ in kanitlar}) != 1:
        return None
    yon, eslesen, p = max(kanitlar, key=lambda item: len(item[1]))
    return dict(k, karar_turu=karar_turu, talep_yonu=yon, gerekce_paragrafi=p, hukum_pasaji=hukum,
                paragraf_no=int(m[1]) if (m:=re.match(r"^(\d+)\.",p)) else None,
                eslesen_kavramlar=sorted(eslesen), eslesen_kavram_sayisi=len(eslesen))


def _sira(k):
    try:
        gun = datetime.strptime(k.get("karar_tarihi") or "", "%d.%m.%Y").toordinal()
    except ValueError:
        gun = 0
    return k["eslesen_kavram_sayisi"], "Genel Kurulu" in k["mahkeme"], gun


def _sorgular(konu_ifadesi, talep):
    # Yalnız anonim konu ve talep üzerinden kaynakta kullanılan hukuk diline genişlet.
    sorgular = [f'"{konu_ifadesi}" AND "{talep}"', f'"{konu_ifadesi}" AND "reddine karar verilmesi"']
    kavramlar = set(konu.kavramlar(konu_ifadesi))
    if {"tahliye", "taahhüt"} <= kavramlar:
        sorgular.extend([f'"{konu_ifadesi}" AND "tahliyesine karar verilmesi"',
                         '"tahliye taahhütnamesi" AND "tanzim tarihi"'])
    else:
        sorgular.append(f'"{konu_ifadesi}" AND "kabulüne karar verilmesi"')
    return list(dict.fromkeys(sorgular))


def ara(olay, konu_ifadesi, talep, bakis, adet, inceleme_limiti):
    if not 10 <= len(olay.strip()) <= 3000 or not 1 <= adet <= 5 or not 1 <= inceleme_limiti <= 24:
        raise ValueError("Olay 10–3000 karakter, yön başına adet 1–5 ve inceleme limiti 1–24 olmalı.")
    if bakis not in ("talep_eden", "talebe_karsi"):
        raise ValueError("Talep eden veya talebe karşı tarafı seçin.")
    konu_ifadesi, talep = _ifade(konu_ifadesi), _ifade(talep)
    sorgular = _sorgular(konu_ifadesi, talep)
    sonuc = dict(bakis=bakis, talep=talep, kaynak_sorgulari=sorgular, aday_sayisi=0,
                 incelenen=0, okunamayan=0, lehe=[], aleyhe=[], kesinti=None,
                 kapsam="Yargıtay hukuk kararlarında talebi açıkça değerlendiren bozma ve onama gerekçeleri. "
                        "Her yönde incelenen adaylar arasından gerekçede en çok olay kavramı eşleşenler seçilir. "
                        "Eşitlikte genel kurul ve sonra yeni tarih önce gelir. Boş liste o yönde kanıt bulunamadığını gösterir.")
    listeler = []
    for q in sorgular:
        try:
            listeler.append(consensus_kaynak.ara("yargitay", q, adet=12, siralama="kaynak")["sonuclar"])
        except (LookupError, httpx.HTTPError) as hata:
            sonuc["kesinti"] = str(hata)
            break
    adaylar = {}
    for satir in zip_longest(*listeler):
        for k in satir:
            if k and "Hukuk" in k["mahkeme"]:
                adaylar.setdefault(k["id"], k)
    sonuc["aday_sayisi"] = len(adaylar)
    if sonuc["kesinti"]:
        return sonuc
    for k in list(adaylar.values())[:inceleme_limiti]:
        try:
            metin = consensus_kaynak.karar("yargitay", k["id"])["metin"]
        except (LookupError, httpx.HTTPError, ValueError) as hata:
            sonuc["okunamayan"] += 1
            if "sınır" in str(hata) or isinstance(hata, httpx.HTTPError):
                sonuc["kesinti"] = str(hata)
                break
            continue
        sonuc["incelenen"] += 1
        karar = degerlendir(k, metin, olay, konu_ifadesi, talep)
        if karar:
            lehe = (karar["talep_yonu"] == "kabul") == (bakis == "talep_eden")
            sonuc["lehe" if lehe else "aleyhe"].append(karar)
    for yon in ("lehe", "aleyhe"):
        sonuc[yon] = sorted(sonuc[yon], key=_sira, reverse=True)[:adet]
    return sonuc
