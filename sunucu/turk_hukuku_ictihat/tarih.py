"""Karar günleri ve sunucu tarafında sıralama."""
import re
from datetime import date, datetime, timedelta, timezone

_TR = timezone(timedelta(hours=3))
_YON = {"en_yeni": "desc", "en_eski": "asc"}


def gun(deger):
    s = deger.strip() if deger else ""
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
            return date.fromisoformat(s)
        if re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{4}", s):
            return datetime.strptime(s, "%d.%m.%Y").date()
    except ValueError:
        pass
    raise ValueError("Geçerli bir karar tarihi yazın (GG.AA.YYYY veya YYYY-MM-DD).")


def aralik(baslangic, bitis):
    if not baslangic and not bitis:
        return None, None
    # Bedesten tek sınırı yok sayabildiğinden aralığı tamamla.
    ilk = gun(baslangic) if baslangic else date(1900, 1, 1)
    son = gun(bitis) if bitis else datetime.now(_TR).date()
    if ilk > son:
        raise ValueError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")
    return ilk, son


def secenekler(aym, ilk, son, siralama):
    if siralama not in (*_YON, "kaynak"):
        raise ValueError("Sıralama en_yeni, en_eski veya kaynak olmalı.")
    p = {}
    if siralama in _YON:
        yon = _YON[siralama]
        if aym:
            p.update(sort="kararTarihi", order=yon)
        else:
            p.update(sortFields=["KARAR_TARIHI"], sortDirection=yon.upper())
    if ilk:
        if aym:
            p.update(kararTarihiStart=ilk.isoformat(), kararTarihiEnd=son.isoformat())
        else:
            # Türkiye saatiyle ilk günün başlangıcı ve son günün son milisaniyesi.
            p.update(kararTarihiStart=(ilk - timedelta(days=1)).isoformat() + "T21:00:00.000Z",
                     kararTarihiEnd=son.isoformat() + "T20:59:59.999Z")
    return p


def dogrula(liste, ilk, son, siralama):
    if not ilk and siralama == "kaynak":
        return
    try:
        tarihler = [gun(k["karar_tarihi"]) for k in liste]
    except (ValueError, KeyError) as exc:
        raise LookupError("Kaynakta karar tarihi eksik veya geçersiz.") from exc
    if ilk and any(not ilk <= t <= son for t in tarihler):
        raise LookupError("Kaynak istenen tarih aralığı dışında karar döndürdü.")
    if siralama in _YON and tarihler != sorted(tarihler, reverse=siralama == "en_yeni"):
        raise LookupError("Kaynak istenen tarih sırasını uygulamadı.")
