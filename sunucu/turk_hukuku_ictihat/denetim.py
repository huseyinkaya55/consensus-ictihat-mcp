"""Atfı yalnız açılan belgenin başlığında, alıntıyı belgenin metninde doğrula."""
import re
from . import consensus_kaynak, kurum


def denetle(kaynak, kid, alinti, esas_no="", karar_no=""):
    if kaynak in ("kvkk", "rekabet"):
        d = kurum.getir(kaynak, kid)
    else:
        d = consensus_kaynak.karar(kaynak, kid)
    metin = d["metin"]
    baslik = metin[:450].split('"İçtihat Metni"')[0]
    def alan(no, tur):
        if not no:
            return None
        if not re.fullmatch(r"\d{2,4}[/\-][\d/\-]+",no):
            raise ValueError("Esas veya karar numarasının biçimini kontrol edin.")
        kalip = (r"(?<![\d/\-])" + re.escape(no) + r"\s*" + tur + r"\b|\b" + tur + r"\s*[.:]\s*" +
                 re.escape(no) + r"(?![\d/\-])")
        if kaynak in ("kvkk","rekabet","anayasa"):
            return None
        return bool(re.search(kalip,baslik,re.I))
    eslesme = None
    if alinti:
        if len(alinti.strip()) < 8:
            raise ValueError("Denetlenecek alıntı en az sekiz karakter olmalı.")
        sira = metin.find(alinti)
        eslesme = dict(birebir=sira>=0, baglam=metin[max(0,sira-100):sira+len(alinti)+100] if sira>=0 else None)
    if not any((alinti, esas_no, karar_no)):
        raise ValueError("Alıntı veya künye alanı belirtin.")
    return dict(kaynak=d["kaynak"], id=kid, baslik=baslik[:270], alinti=eslesme,
                esas_baslikta=alan(esas_no,"E"), karar_baslikta=alan(karar_no,"K"),
                kapsam="Alıntı birebir aranır. E/K yalnız mahkeme kararının başlığında sınanır. Boş değer denetlenmemiş alanı gösterir.")


def metin_kunyesi(metin):
    baslik = metin[:350].split('"İçtihat Metni"')[0]
    esas = re.search(r"(?<![\d/-])(\d{4}/[\d-]+)\s*E\.", baslik)
    karar = re.search(r"(?<![\d/-])(\d{4}/[\d-]+)\s*K\.", baslik)
    return dict(esas_no=esas[1] if esas else None, karar_no=karar[1] if karar else None,
                baslik=baslik[:250])


def karsilastir(kimlikler, tur):
    ids = list(dict.fromkeys(kimlikler))
    if not 2 <= len(ids) <= 5:
        raise ValueError("Aynı kaynaktan iki ile beş farklı karar kimliği gerekli.")
    rows = []
    for kid in ids:
        d = consensus_kaynak.karar(tur, kid)
        metin = d["metin"]
        ayrac = list(re.finditer(r"(?:^|\n)\s*(SONUÇ|HÜKÜM|KARAR SONUCU)\s*[:.\-]", metin, re.I))
        sonuc = metin[ayrac[-1].start():].strip() if ayrac else ""
        rows.append(dict(id=kid, kaynak=d["kaynak"], kunye=metin_kunyesi(metin),
                         hukum_pasaji=sonuc[:2000] or None, kisaltildi=len(sonuc)>2000))
    return dict(kararlar=rows, kapsam="Ayrı bir hüküm başlığı okunamazsa pasaj boş bırakılır.")
