"""HUDOC, Bedesten mevzuat, günlük Resmî Gazete ve KİK duyuru arşivi."""
import base64
from datetime import date
from io import BytesIO
import json
import re
from urllib.parse import quote, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from . import konu
from .kurum import _indir

HUDOC = "https://hudoc.echr.coe.int"
MEV = "https://bedesten.adalet.gov.tr/mevzuat/"
RG = "https://www.resmigazete.gov.tr/eskiler/"
KIK = "https://www.ihale.gov.tr"
KIK_NO = re.compile(r"\b\d{4}/(?:DK\.[A-ZÇĞİÖŞÜ]+|U[HMYS]\.[IVX]+|MK)-\d+", re.I)


def _sayfalama(sayfa, adet):
    if not 1 <= sayfa <= 10000 or not 1 <= adet <= 50:
        raise ValueError("Sayfa 1–10000 ve adet 1–50 arasında olmalı.")


def _html(data):
    for codec in ("utf-8-sig", "cp1254"):
        try:
            return BeautifulSoup(data.decode(codec), "html.parser")
        except UnicodeDecodeError:
            continue
    return BeautifulSoup(data, "html.parser")


def _belge(url, metin, **alanlar):
    if len(metin.strip()) < 80:
        raise LookupError("Belgenin okunabilir metni alınamadı: " + url)
    return dict(kaynak=url, metin=metin, uzunluk=len(metin), **alanlar)


def _pdf(data):
    if not data.startswith(b"%PDF-"):
        raise LookupError("Kaynak PDF göndermedi.")
    sayfalar = [(s.extract_text() or "").strip() for s in PdfReader(BytesIO(data)).pages]
    if not all(sayfalar):
        raise LookupError("PDF'de okunamayan sayfa var. Resmî belgeyi açın.")
    return "\n\n".join(sayfalar)


def aihm_ara(ifade, dil, sayfa, adet, arama_alani="metin"):
    _sayfalama(sayfa, adet)
    ifade = " ".join(ifade.split())
    if not ifade or len(ifade) > 250 or not re.fullmatch(r"[\w .’'/çÇöÖşŞğĞüÜıİ-]+", ifade):
        raise ValueError("Dava adı, ifade veya başvuru numarası girin.")
    if dil not in ("ENG", "FRE", "TUR", "hepsi"):
        raise ValueError("ENG, FRE, TUR veya hepsi seçin.")
    if arama_alani not in ("metin", "dava_adi"):
        raise ValueError("Metin veya dava adı alanını seçin.")
    ifade_sorgusu = f'"{ifade}"'
    if re.fullmatch(r"\d+/\d{2}", ifade):
        ifade_sorgusu = "appno=" + ifade_sorgusu
    elif arama_alani == "dava_adi":
        ifade_sorgusu = "docname:" + ifade_sorgusu
    sorgu = f'contentsitename:ECHR AND (documentcollectionid2="JUDGMENTS") AND ({ifade_sorgusu})'
    if dil != "hepsi":
        sorgu += f' AND (languageisocode="{dil}")'
    url = (HUDOC + "/app/query/results?query=" + quote(sorgu, safe="()")
           + "&select=itemid,docname,appno,kpdate,languageisocode&sort=&start="
           + str((sayfa-1)*adet) + "&length=" + str(adet) + "&rankingModelId=11111111-0000-0000-0000-000000000000")
    with httpx.Client(timeout=30) as c:
        c.get(HUDOC + "/eng").raise_for_status()
        r = c.get(url, headers={"X-Requested-With": "XMLHttpRequest", "Referer": HUDOC + "/eng"})
        r.raise_for_status()
        sonuc = r.json()
    rows = []
    for row in sonuc["results"]:
        k = row["columns"]
        rows.append(dict(id=k["itemid"], baslik=k["docname"], basvuru_no=k.get("appno"), dil=k.get("languageisocode"),
                         tarih=k.get("kpdate"), kaynak=HUDOC + "/eng?i=" + k["itemid"]))
    return dict(toplam=sonuc["resultcount"], sonuclar=rows)


def aihm_getir(kid):
    if not re.fullmatch(r"\d{3}-\d+", kid):
        raise ValueError("HUDOC sonuç kimliğini kullanın.")
    ham = _indir(HUDOC + "/app/conversion/docx/html/body", {"library":"ECHR", "id":kid}, 24_000_000)
    s = _html(ham)
    if not s.select_one("p"):
        raise LookupError("HUDOC belge metnini henüz sunmuyor.")
    return _belge(HUDOC + "/eng?i=" + kid, s.get_text("\n", strip=True), id=kid)


def _mev(uc, veri, paging=False):
    govde = {"applicationName":"UyapMevzuat", "data":veri}
    if paging:
        govde["paging"] = True
    r = httpx.post(MEV+uc, json=govde, headers={"AdaletApplicationName":"UyapMevzuat"}, timeout=35)
    r.raise_for_status()
    j = r.json()
    if j.get("data") is None:
        raise LookupError("Bedesten mevzuat verisi döndürmedi.")
    return j["data"]


def mevzuat_ara(ifade, sayfa, adet):
    _sayfalama(sayfa, adet)
    q = ifade.strip()
    if not q:
        raise ValueError("Mevzuat adı veya numarası belirtin.")
    alan = "mevzuatNo" if q.isdecimal() else "mevzuatAdi"
    d = _mev("searchDocuments", {alan:q, "pageNumber":sayfa, "pageSize":adet}, True)
    return dict(toplam=d["total"], sonuclar=[dict(id=str(k["mevzuatId"]), baslik=k["mevzuatAdi"],
                no=k.get("mevzuatNo"), tur=k["mevzuatTur"]["name"], kaynak=k.get("url")) for k in d["mevzuatList"]])


def mevzuat_getir(kid):
    if not re.fullmatch(r"[0-9]+", kid):
        raise ValueError("Arama sonucundaki mevzuat kimliğini kullanın.")
    d = _mev("getDocumentContent", {"documentType":"MEVZUAT", "id":kid})
    data = base64.b64decode(d["content"], validate=True)
    metin = _html(data).get_text("\n",strip=True) if d["mimeType"].startswith("text/html") else _pdf(data)
    return _belge(MEV + "getDocumentContent", metin, id=kid, kaynak_turu="Bedesten POST", surum=d.get("version"))


def _rg_adres(gun, mukerrer):
    d = date.fromisoformat(gun)
    if not 0 <= mukerrer <= 9:
        raise ValueError("Mükerrer 0–9 arasında olmalı.")
    ad = d.strftime("%Y%m%d") + (f"M{mukerrer}" if mukerrer else "")
    return RG + d.strftime("%Y/%m/") + ad + ".htm", ad


def _rg_indir(url):
    # İki adres de aynı resmî arşive aittir. Belge yolunu ve tarihini koru.
    try:
        return _indir(url, sinir=25_000_000, sure=10)
    except httpx.TransportError:
        return _indir(url.replace("https://www.resmigazete.gov.tr/", "https://resmigazete.gov.tr/", 1),
                      sinir=25_000_000, sure=15)


def gazete(gun, mukerrer=0):
    url, ad = _rg_adres(gun, mukerrer)
    s = _html(_rg_indir(url))
    rows = []
    for a in s.select("a[href]"):
        href = a["href"].strip()
        if re.fullmatch(re.escape(ad) + r"-\d+\.(?:htm|pdf)", href, re.I):
            rows.append(dict(id=href, baslik=" ".join(a.stripped_strings), kaynak=urljoin(url,href)))
    if not rows:
        raise LookupError("Bu sayının fihristi okunamadı.")
    return dict(tarih=gun, kaynak=url, sonuclar=rows)


def gazete_getir(gun, kid, mukerrer):
    fihrist = gazete(gun, mukerrer)
    k = next((r for r in fihrist["sonuclar"] if r["id"]==kid), None)
    if not k:
        raise ValueError("Belge bu tarihin fihristinde bulunmuyor.")
    data = _rg_indir(k["kaynak"])
    metin = _pdf(data) if data.startswith(b"%PDF-") else _html(data).get_text("\n",strip=True)
    return _belge(k["kaynak"], metin, id=kid, baslik=k["baslik"])


def _kik_duyurular():
    return json.loads(_indir(KIK+"/DuyuruDataGetir.ashx", {"katID":0}))


def kik_ara(ifade, sayfa, adet):
    _sayfalama(sayfa, adet)
    kelimeler = konu.duz(ifade).split()
    rows = []
    for d in _kik_duyurular():
        baslik = d["DuyuruBaslik"]
        nolar = KIK_NO.findall(baslik)
        if nolar and all(w in konu.duz(baslik) for w in kelimeler):
            rows.append(dict(id=str(d["DuyuruID"]), baslik=baslik, karar_nolari=nolar, duyuru_tarihi=d["DuyuruTarih"],
                             kaynak=KIK + "/Duyuru/" + str(d["DuyuruID"]) + "/" + quote(d["DuyuruLink"]) + ".html"))
    return dict(kapsam="Kurumun açık duyuru dizininde başlığında karar numarası bulunan kayıtlar",
                toplam=len(rows), sonuclar=rows[(sayfa-1)*adet:sayfa*adet])


def kik_getir(kid):
    if not re.fullmatch(r"[0-9]+",kid):
        raise ValueError("KİK aramasındaki duyuru kimliğini kullanın.")
    d = next((d for d in _kik_duyurular() if str(d["DuyuruID"])==kid and KIK_NO.search(d["DuyuruBaslik"])),None)
    if not d:
        raise LookupError("Karar duyurusu bulunamadı.")
    url = KIK + "/Duyuru/" + kid + "/" + quote(d["DuyuruLink"]) + ".html"
    s = _html(_indir(url))
    nolar = KIK_NO.findall(d["DuyuruBaslik"])
    for a in s.select("#pageContent a[href]"):
        link = urljoin(url, a["href"])
        u = urlsplit(link)
        if u.scheme == "https" and u.netloc in ("dosyalar.kik.gov.tr","www.ihale.gov.tr") and u.path.lower().endswith(".pdf"):
            metin = _pdf(_kik_belgesi(link))
            if any(no.casefold() in metin.casefold() for no in nolar):
                return _belge(link, metin, duyuru=url, id=kid, karar_nolari=nolar)
    raise LookupError("Duyuruda numarası eşleşen okunabilir karar PDF'si bulunamadı: " + url)


def _kik_belgesi(url):
    """Yalnız resmî KİK belge sunucuları, sistemin sertifika doğrulamalı istemcisi."""
    import shutil
    import subprocess
    from tempfile import TemporaryFile
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc not in ("dosyalar.kik.gov.tr", "www.ihale.gov.tr", "ekap.kik.gov.tr"):
        raise ValueError("Resmî KİK belge adresi gerekli.")
    try:
        return _indir(url, sinir=24_000_000)
    except httpx.ConnectError:
        curl = shutil.which("curl.exe") or shutil.which("curl")
        if not curl:
            raise LookupError("KİK belge sunucusuna sistem üzerinden bağlanılamadı.")
        with TemporaryFile() as f:
            r = subprocess.run([curl, "-q", "--silent", "--show-error", "--fail", "--proto", "=https",
                                "--max-filesize", "24000000", "--max-time", "35", "--", url],
                               stdout=f, stderr=subprocess.PIPE, timeout=40)
            if r.returncode or f.tell() > 24_000_000:
                raise LookupError("KİK belgesi doğrulanmış HTTPS bağlantısıyla alınamadı.")
            f.seek(0)
            return f.read()


def ekap_getir(link):
    u = urlsplit(link)
    if (u.scheme != "https" or u.netloc != "ekap.kik.gov.tr"
            or u.path.lower() != "/ekap/vatandas/kurulkarargoster.aspx"
            or not re.fullmatch(r"KararId=[0-9a-fA-F]{16,256}", u.query)):
        raise ValueError("EKAP'ın yayımladığı KurulKararGoster karar bağlantısını kullanın.")
    s = _html(_kik_belgesi(link))
    no = s.select_one('[id$="_lblKararNo"]')
    karar = s.select_one('[id$="_lblKarar"]')
    if not no or not karar:
        raise LookupError("EKAP sayfasında karar metni doğrulanamadı.")
    return _belge(link, karar.get_text("\n", strip=True), karar_no=no.get_text(strip=True))


def mevzuat_madde(kid, numara):
    if not re.fullmatch(r"\d+", kid) or not numara.strip():
        raise ValueError("Arama kimliği ve madde numarası gerekli.")
    agac = _mev("mevzuatMaddeTree", {"mevzuatId":kid})
    bekleyen = [agac]
    bulunan = []
    while bekleyen:
        n = bekleyen.pop()
        bekleyen.extend(n.get("children") or [])
        if str(n.get("maddeNo","")).casefold() == numara.strip().casefold() and n.get("maddeId"):
            bulunan.append(n)
    if len(bulunan) != 1:
        raise LookupError("Belirtilen madde bu mevzuat içinde tekil olarak doğrulanamadı.")
    mid = str(bulunan[0]["maddeId"])
    data = _mev("getDocumentContent", {"documentType":"MADDE", "id":mid})
    s = _html(base64.b64decode(data["content"], validate=True))
    metin = s.get_text("\n", strip=True)
    if not metin:
        raise LookupError("Kaynak boş madde döndürdü.")
    return dict(mevzuat_id=kid, madde_id=mid, madde_no=numara, metin=metin, kaynak=MEV+"getDocumentContent")
