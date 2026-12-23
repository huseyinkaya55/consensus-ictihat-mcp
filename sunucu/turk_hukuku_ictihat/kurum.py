"""Kurumların resmî arama sayfaları ve yayımladığı karar belgeleri."""
from io import BytesIO
import re
import ssl
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import truststore
from bs4 import BeautifulSoup
from pypdf import PdfReader

REKABET = "https://www.rekabet.gov.tr"
KVKK = "https://www.kvkk.gov.tr"
KV_KIMLIK = re.compile(r"([0-9]+)/([0-9]{4})-([0-9]+)")
TARIH = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\s+tarihl", re.I)


def _indir(url, params=None, sinir=6_000_000, sure=35):
    # Yönlendirmeler de yalnız aynı resmî HTTPS alanında kalır.
    adres = httpx.URL(url)
    with httpx.Client(verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT), timeout=sure) as client:
        for _ in range(4):
            with client.stream("GET", adres, params=params) as r:
                if r.is_redirect:
                    adres = r.url.join(r.headers["location"])
                    if adres.scheme != "https" or adres.host != httpx.URL(url).host or adres.port not in (None,443):
                        raise LookupError("Belge farklı bir adrese yönlendirildi.")
                    params = None
                    continue
                r.raise_for_status()
                buf = bytearray()
                for parca in r.iter_bytes():
                    buf.extend(parca)
                    if len(buf) > sinir:
                        raise LookupError("Resmî belge indirme sınırını aştı.")
                return bytes(buf)
    raise LookupError("Resmî sayfa çok sayıda yönlendirme döndürdü.")


def _sayfa(url, params):
    return BeautifulSoup(_indir(url, params).decode("utf-8-sig"), "html.parser")


def _rekabet(ifade, sayfa, pdf=False):
    params = dict(sayfaAdi="" if pdf else ifade, YayinlanmaTarihi="", PdfText=ifade if pdf else "", KararTuruID="",
                  KararSayisi="", KararTarihi="", page=sayfa)
    s = _sayfa(REKABET + "/tr/Kararlar", params)
    if not s.select_one("#kararList") and "Toplam : 0" not in s.get_text(" ", strip=True):
        raise LookupError("Rekabet Kurumu sonuç listesi okunamadı.")
    sonuc = []
    for a in s.select('#kararList table td a[href^="/Karar?kararId="]'):
        kid = str(UUID(parse_qs(urlsplit(a["href"]).query)["kararId"][0]))
        rows = a.find_parent("table").select("tr")
        tarih, tur = (c.get_text(strip=True) for c in rows[1].select("td")[:2])
        sonuc.append(dict(id=kid, kurum="rekabet", baslik=a.get_text(" ", strip=True),
                          karar_no=rows[0].select("td")[1].get_text(strip=True),
                          karar_tarihi=tarih, tur=tur, belge_turu="kurul_karari",
                          kaynak=REKABET + "/Karar?kararId=" + kid))
    return sonuc


def _kvkk(ifade, sayfa):
    s = _sayfa(KVKK + "/search", {"q": ifade or "karar özeti", "page": sayfa})
    if not s.select_one(".search__title"):
        raise LookupError("KVKK arama sayfası okunamadı.")
    sonuc = []
    for a in s.select(".search__box-item .link a[href]"):
        path = urlsplit(a["href"]).path
        kid = path.removeprefix("/Icerik/")
        numara = KV_KIMLIK.fullmatch(kid)
        baslik = a.get_text(" ", strip=True)
        if not numara or "karar özeti" not in baslik.casefold():
            continue
        tarih = TARIH.search(baslik)
        sonuc.append(dict(id=kid, kurum="kvkk", baslik=baslik,
                          karar_no="/".join(numara.groups()[1:]),
                          karar_tarihi=".".join(tarih.groups()) if tarih else None,
                          belge_turu="karar_ozeti", kaynak=KVKK + path))
    return sonuc


def ara(kurum, ifade, sayfa, genislet=True):
    if not 1 <= sayfa <= 10000:
        raise ValueError("Geçerli bir sayfa numarası girin.")
    kullanilan = [ifade]
    if kurum == "rekabet":
        kayitlar = _rekabet(ifade, sayfa, pdf=not genislet)
    elif kurum == "kvkk":
        kayitlar = _kvkk(ifade, sayfa)
        if genislet and not kayitlar and len(ifade.split()) >= 2:
            from . import konu
            kavram = konu.kavramlar(ifade)
            havuz = {}
            for terim in konu.sorgular(ifade, "kvkk", ifade):
                if terim == ifade:
                    continue
                kullanilan.append(terim)
                for kayit in _kvkk(terim, sayfa):
                    eslesen = konu.kanit(konu.duz(kayit["baslik"]), kavram)
                    if konu.uygun(eslesen, kavram):
                        havuz[kayit["id"]] = (len(eslesen), kayit)
            kayitlar = [k for _, k in sorted(havuz.values(), key=lambda c: c[0], reverse=True)]
    else:
        raise ValueError("Kurum olarak rekabet veya kvkk seçin.")
    return dict(kurum=kurum, sayfa=sayfa, sonuclar=kayitlar, adet=len(kayitlar), kaynak_sorgulari=kullanilan)


def getir(kurum, kid):
    if kurum == "rekabet":
        kaynak = REKABET + "/Karar?kararId=" + str(UUID(kid))
        data = _indir(kaynak, sinir=32_000_000)
        if not data.startswith(b"%PDF-"):
            raise LookupError("Kurum bu karar için PDF göndermedi.")
        pdf = PdfReader(BytesIO(data))
        sayfalar = [(s.extract_text() or "").strip() for s in pdf.pages]
        if not sayfalar or not all(sayfalar):
            raise LookupError("PDF sayfalarının tamamı okunamadı. Resmî PDF'yi açın: " + kaynak)
        metin = "\n\n".join(sayfalar)
        tur = "kurul_karari"
    elif kurum == "kvkk" and KV_KIMLIK.fullmatch(kid):
        kaynak = KVKK + "/Icerik/" + kid
        sayfa = _sayfa(kaynak, None)
        belge = sayfa.select_one(".news__detail-article")
        baslik = belge.select_one("h2") if belge else None
        no = kid.split("/")[1].replace("-", "/")
        if not baslik or no not in baslik.get_text() or "karar özeti" not in baslik.get_text().casefold():
            raise LookupError("Kaynakta istenen numaraya ait karar özeti doğrulanamadı.")
        metin = belge.get_text("\n", strip=True)
        tur = "karar_ozeti"
    else:
        raise ValueError("Aramada dönen kurum ve belge kimliğini kullanın.")
    if len(metin) < 100:
        raise LookupError("Kaynağın gönderdiği belge eksik.")
    return dict(kurum=kurum, id=kid, kaynak=kaynak, belge_turu=tur,
                uzunluk=len(metin), metin=metin, **({"sayfa_metinleri":sayfalar} if kurum=="rekabet" else {}))
