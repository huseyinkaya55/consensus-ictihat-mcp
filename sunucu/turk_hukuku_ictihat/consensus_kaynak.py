"""Consensus İçtihat için resmî Bedesten ve AYM KBB istemcileri."""
import base64
import html
from functools import lru_cache
import re
import threading
import time
from datetime import date
from uuid import UUID

import httpx

from . import tarih, __version__

_B = "https://bedesten.adalet.gov.tr/emsal-karar/"
_A = "https://kararlarbilgibankasi.anayasa.gov.tr"
_KBB = _A + "/api/core/public/search"
_SAYFA = "https://mevzuat.adalet.gov.tr/ictihat/"
_TURLER = {
    "adli": ["YARGITAYKARARI", "ISTINAFHUKUK", "YERELHUKUK"],
    "idari": ["DANISTAYKARAR"],
    "yargitay": ["YARGITAYKARARI"],
    "bam": ["ISTINAFHUKUK"],
    "emsal": ["ISTINAFHUKUK", "YERELHUKUK"],
}
_kilit = {k: threading.Lock() for k in (_B, _KBB)}
_sonraki = {_B: 0.0, _KBB: 0.0}


def _istek(url, veri):
    site = _KBB if url == _KBB else _B
    with _kilit[site]:
        bekle = _sonraki[site] - time.monotonic()
        if bekle > 4:
            raise LookupError(f"Kaynak istekleri sınırladı. {int(bekle)+1} saniye sonra tekrar deneyin.")
        if bekle > 0:
            time.sleep(bekle)
        _sonraki[site] = time.monotonic() + (3.6 if site == _B else 1)
        r = httpx.post(url, json=veri, headers={"User-Agent": f"Consensus-Ictihat/{__version__}",
                       "Accept": "application/json"}, timeout=httpx.Timeout(35, connect=10))
        if r.status_code == 429:
            sure = r.headers.get("Retry-After", "")
            _sonraki[site] = time.monotonic() + (int(sure) if sure.isdigit() else 60)
            raise LookupError("Kaynağın istek sınırına ulaşıldı. Bir süre sonra tekrar deneyin.")
        r.raise_for_status()
    cevap = r.json()
    meta = cevap.get("metadata") or {}
    if meta.get("FMTY") == "ERROR" or cevap.get("data") is None:
        raise LookupError(meta.get("FMTE") or "Resmî kaynak geçerli veri döndürmedi.")
    return cevap if site == _KBB else cevap["data"]


def _metin(s):
    s = re.sub(r"(?is)<(head|script|style)\b[^>]*>.*?</\1>", "", s or "")
    s = re.sub(r"(?i)<br\s*/?>|</(?:div|p|tr|li|h[1-6])>", "\n", s)
    s = re.sub(r"(?i)</t[dh]>", " ", s)
    s = html.unescape(re.sub(r"<[^>]*>", "", s)).replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n(?: *\n)+", "\n\n", s).strip()


def _kayit(k, tur):
    kod = k["itemType"]["name"]
    kid = str(k.get("documentId") or "")
    if kod not in _TURLER[tur] or not kid.isdecimal():
        raise LookupError("Resmî kaynaktaki karar türü veya belge numarası beklenen biçimde değil.")
    ad = (k.get("birimAdi") or "").strip()
    onek = {"DANISTAYKARAR": "Danıştay", "YARGITAYKARARI": "Yargıtay"}.get(kod)
    if onek and not ad.lower().startswith(onek.lower()):
        ad = (onek + " " + ad).strip()
    esas, karar, tarih = k.get("esasNo"), k.get("kararNo"), k.get("kararTarihiStr")
    return dict(id=kid, mahkeme=ad, esas_no=esas, karar_no=karar, karar_tarihi=tarih,
                durum=k.get("kesinlesmeDurumu"), kaynak=_SAYFA + kid,
                atif=f"{ad or '[●]'}, E.{esas or '[●]'} K.{karar or '[●]'}, T.{tarih or '[●]'}")


def _aym_url(kid):
    kod = base64.urlsafe_b64encode(("kbb:" + kid).encode()).decode().rstrip("=")
    return f"{_A}/kbb/pages/search/BireyselBasvuru?id={kod}&type=BireyselBasvuru"


def _aym(k):
    kid = str(UUID(k["id"]))
    no = k.get("basvuruNo")
    tarih = k.get("kararTarihi")
    if tarih and re.fullmatch(r"\d{4}-\d{2}-\d{2}", tarih):
        tarih = date.fromisoformat(tarih).strftime("%d.%m.%Y")
    return dict(id=kid, basvuru_no=no, baslik=_metin(k.get("basvuruAdi")),
                karar_tarihi=tarih, sonuc=_metin(k.get("kararTuruBasvuruSonucuLabel")),
                konu=_metin(k.get("kararKonusu")), kaynak=_aym_url(kid),
                atif=f"AYM, B. No: {no or '[●]'}, K.T. {tarih or '[●]'}")


def ara(tur, ifade="", adet=10, sayfa=1, baslangic_tarihi=None,
        bitis_tarihi=None, siralama="en_yeni"):
    adet, sayfa = max(1, min(50, adet)), max(1, sayfa)
    sorgu = ifade.strip()
    ilk, son = tarih.aralik(baslangic_tarihi, bitis_tarihi)
    if not sorgu and not ilk:
        raise ValueError("Bir arama ifadesi veya en az bir tarih belirtin.")
    p = tarih.secenekler(tur == "anayasa", ilk, son, siralama)
    if tur == "anayasa":
        if sorgu:
            p["query"] = sorgu
        d = _istek(_KBB, dict(kararTipi="BireyselBasvuru", size=adet, page=sayfa, **p))
        liste = [_aym(k) for k in d["data"]]
    else:
        sorgu = re.sub(r'(?<!["\d])(\d{4})/(\d+)(?![\d"])', r'"\1 \2"', sorgu)
        if tur == "idari" and re.fullmatch(r'[\w\s]+', sorgu) and not re.search(r'\b(AND|OR|NOT)\b', sorgu):
            sorgu = " AND ".join(sorgu.split())
        if sorgu:
            p["phrase"] = sorgu
        p.update(itemTypeList=_TURLER[tur], pageSize=adet, pageNumber=sayfa)
        d = _istek(_B + "searchDocuments", {"paging": True, "data": p})
        liste = [_kayit(k, tur) for k in d["emsalKararList"]]
    tarih.dogrula(liste, ilk, son, siralama)
    return dict(ifade=ifade, sayfa=sayfa, toplam=int(d["total"]), sonuclar=liste[:adet],
                baslangic_tarihi=ilk.isoformat() if ilk else None,
                bitis_tarihi=son.isoformat() if son else None, siralama=siralama)


def karar(tur, karar_id):
    # Her çağırana ayrı sözlük ver. Başarısız istekler önbelleğe alınmaz.
    dilim = int(time.monotonic() // 600)
    return dict(_karar(tur, str(karar_id).strip(), dilim))


@lru_cache(maxsize=48)
def _karar(tur, kid, dilim):
    if tur == "anayasa":
        uid = kid
        eski = re.fullmatch(r"(?:BB/)?(\d{4}/\d+)", kid)
        if eski:
            no = eski.group(1)
            aday = _istek(_KBB, dict(kararTipi="BireyselBasvuru", basvuruNo=no))["data"]
            uyum = [k["id"] for k in aday if k.get("basvuruNo") == no]
            if len(uyum) != 1:
                raise LookupError("Başvuru numarası tek bir kayıtla eşleşmedi. Yeniden arayın.")
            uid = uyum[0]
        uid = str(UUID(uid))
        kayit = _istek(_KBB, dict(kararTipi="BireyselBasvuru", id=uid, page=1, size=1))["data"]
        if len(kayit) != 1 or kayit[0]["id"] != uid:
            raise LookupError("AYM belge numarası doğrulanamadı.")
        kaynak = _aym_url(uid)
        metin = _metin(kayit[0].get("icerik"))
    else:
        if not re.fullmatch(r"[0-9]+", kid):
            raise ValueError("Arama sonucundaki sayısal karar kimliğini kullanın.")
        kaynak = _SAYFA + kid
        d = _istek(_B + "getDocumentContent", {"data": {"documentId": kid}})
        mime = (d.get("mimeType") or "").split(";")[0].lower()
        if mime not in ("text/html", "text/plain", "application/xhtml+xml"):
            raise LookupError(f"Belge türü {mime!r} metin olarak okunamadı. Resmî bağlantı {kaynak}")
        ham = base64.b64decode(d.get("content") or "").decode("utf-8-sig")
        metin = ham.strip() if mime == "text/plain" else _metin(ham)
    if len(metin) < 60:
        raise LookupError(f"Karar metni eksik veya boş. Resmî bağlantı {kaynak}")
    sonuc = dict(id=kid, kaynak=kaynak, uzunluk=len(metin), metin=metin)
    if len(metin) < 500:
        sonuc["uyari"] = "Kaynağın gönderdiği metin çok kısa. Gerekçe ve hüküm doğrulanmadan tam karar olarak kullanmayın."
    return sonuc
