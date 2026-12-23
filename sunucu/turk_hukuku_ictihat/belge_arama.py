"""Yayımlanmış belgelerde kaynak sayfasını koruyan ifade araması."""
from functools import lru_cache
from io import BytesIO
import re
from time import time
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from pypdf import PdfReader

from .kurum import _indir
from . import yayinlar

ARSIV = "https://www.sigortatahkim.org/sayfa/hakem-karar-dergisi"


def _desen(ifade):
    kelimeler = ifade.split()
    if not kelimeler or len(ifade) > 250:
        raise ValueError("1–250 karakterlik bir arama ifadesi girin.")
    return re.compile(r"\s+".join(map(re.escape, kelimeler)), re.IGNORECASE)


def _pasaj(metin, eslesme):
    return metin[max(0, eslesme.start() - 140):eslesme.end() + 180]


def mevzuat_icinde(kid, ifade, sayfa, adet):
    yayinlar._sayfalama(sayfa, adet)
    desen = _desen(ifade)
    belge = yayinlar.mevzuat_getir(kid)
    metin = belge["metin"]
    bas = (sayfa - 1) * adet
    sonuclar = []
    toplam = 0
    for toplam, es in enumerate(desen.finditer(metin), start=1):
        if bas < toplam <= bas + adet:
            sonuclar.append(dict(sira=toplam, pasaj=_pasaj(metin, es)))
    return dict(mevzuat_id=kid, kaynak=belge["kaynak"], toplam=toplam, sonuclar=sonuclar)


@lru_cache(maxsize=2)
def _katalog(zaman_dilimi):
    html = BeautifulSoup(_indir(ARSIV).decode("utf-8-sig"), "html.parser")
    kayitlar = {}
    for a in html.select("a[href]"):
        baslik = " ".join(a.stripped_strings)
        es = re.search(r"Hakem\s+Karar\s+Dergisi\s*(\d+)\b", baslik, re.I)
        url = urljoin(ARSIV, a["href"])
        u = urlsplit(url)
        if (es and u.scheme == "https" and u.netloc in {"www.sigortatahkim.org", "sigortatahkim.org"}
                and u.path.lower().endswith(".pdf")):
            sayi = int(es[1])
            kayitlar[sayi] = dict(sayi=sayi, baslik=baslik, kaynak=url)
    if not kayitlar:
        raise LookupError("Resmî arşivden dergi listesi okunamadı.")
    return kayitlar


def dergiler():
    katalog = _katalog(int(time() // 3600))
    return dict(kaynak=ARSIV, dergiler=[katalog[n] for n in sorted(katalog, reverse=True)])


@lru_cache(maxsize=4)
def _sayfalar(url, zaman_dilimi):
    ham = _indir(url, sinir=32_000_000)
    if not ham.startswith(b"%PDF-"):
        raise LookupError("Kaynak PDF döndürmedi.")
    return tuple((s.extract_text() or "").strip() for s in PdfReader(BytesIO(ham)).pages)


def _dergi(sayi):
    saat = int(time() // 3600)
    belge = _katalog(saat).get(sayi)
    if belge is None:
        raise ValueError("Bu sayı resmî dergi listesinde bulunamadı.")
    return belge, _sayfalar(belge["kaynak"], saat)


def dergide_ara(sayi, ifade, sayfa, adet):
    yayinlar._sayfalama(sayfa, adet)
    desen = _desen(ifade)
    belge, metinler = _dergi(sayi)
    sonuc = []
    okunamayan = []
    for no, metin in enumerate(metinler, start=1):
        if not metin:
            okunamayan.append(no)
            continue
        es = desen.search(metin)
        if es:
            sonuc.append(dict(pdf_sayfasi=no, pasaj=_pasaj(metin, es),
                              kaynak=f"{belge['kaynak']}#page={no}"))
    bas = (sayfa - 1) * adet
    return dict(**belge, pdf_sayfa_sayisi=len(metinler), metinsiz_sayfalar=okunamayan,
                eslesen_sayfa_sayisi=len(sonuc), sonuclar=sonuc[bas:bas + adet])


def dergi_sayfasi(sayi, pdf_sayfasi):
    belge, metinler = _dergi(sayi)
    if not 1 <= pdf_sayfasi <= len(metinler):
        raise ValueError(f"PDF sayfası 1–{len(metinler)} arasında olmalı.")
    metin = metinler[pdf_sayfasi - 1]
    if not metin:
        raise LookupError("Bu sayfadan metin çıkarılamadı. Resmî PDF'yi açın.")
    return dict(sayi=sayi, pdf_sayfasi=pdf_sayfasi, metin=metin,
                kaynak=f"{belge['kaynak']}#page={pdf_sayfasi}")
