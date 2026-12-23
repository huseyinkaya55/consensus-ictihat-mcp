"""SPK ve Reklam Kurulu bültenlerini yalnız resmî katalog bağlantısıyla aç."""
from datetime import date
from functools import lru_cache
import re
from time import time
from urllib.parse import urljoin, urlsplit, unquote

from . import belge_arama, kurum, yayinlar

REKLAM = "https://ticaret.gov.tr/tuketici/ticari-reklamlar/reklam-kurulu-kararlari"

@lru_cache(maxsize=16)
def _liste(tur, yil, sayfa, saat):
    if not 2000 <= yil <= date.today().year or not 1 <= sayfa <= 100:
        raise ValueError("Yıl veya katalog sayfası geçersiz.")
    if tur == "spk":
        adres=f"https://spk.gov.tr/spk-bultenleri/{yil}-yili-spk-bultenleri"
        soup=kurum._sayfa(adres,{"s":sayfa})
    elif tur == "reklam":
        adres=REKLAM
        soup=kurum._sayfa(adres,None)
    else:
        raise ValueError("SPK veya Reklam Kurulunu seçin.")
    out={}
    for a in soup.select('a[href]'):
        url=urljoin(adres,a['href'])
        u=urlsplit(url)
        if u.scheme!="https" or u.netloc!=urlsplit(adres).netloc or not u.path.startswith('/data/') or not unquote(u.path).lower().endswith('.pdf'):
            continue
        if tur=="spk":
            m=re.search(r'Bülten No\s*:\s*(\d{4})\s*[/\-]\s*(\d+)',a.get_text(" ",strip=True),re.I)
        else:
            # Bir paragrafta birden fazla toplantı olabilir. Yalnız bu bağlantının önündeki metni al.
            once=[]
            for sib in a.previous_siblings:
                if getattr(sib,'name',None) in ('a','br'):break
                once.append(sib.get_text(' ',strip=True) if getattr(sib,'name',None) else str(sib))
            m=re.search(r'(\d{4})\s+tarihli\s+(\d+)\s*(?:sayılı|sayili)'," ".join(reversed(once)),re.I)
        if m and int(m[1])==yil:
            no=int(m[2])
            out[no]={"yil":yil,"sayi":no,"kaynak":url}
    rows=sorted(out.values(),key=lambda r:-r["sayi"])
    if tur=="reklam": rows=rows[(sayfa-1)*30:sayfa*30]
    return rows

def liste(tur,yil,sayfa=1):
    return _liste(tur,yil,sayfa,int(time()//3600))

def ara(tur,yil,sayi,ifade,katalog_sayfasi=1,sayfa=1,adet=10):
    yayinlar._sayfalama(sayfa,adet)
    desen=belge_arama._desen(ifade)
    kayit=next((k for k in liste(tur,yil,katalog_sayfasi) if k['sayi']==sayi),None)
    if not kayit:
        raise LookupError("Bülten bu resmî katalog sayfasında bulunamadı.")
    sayfalar=belge_arama._sayfalar(kayit['kaynak'],int(time()//3600))
    hits=[]
    for n,p in enumerate(sayfalar,1):
        m=desen.search(p)
        if m:
            hits.append(dict(pdf_sayfasi=n,pasaj=belge_arama._pasaj(p,m),kaynak=kayit['kaynak']+f"#page={n}"))
    i=(sayfa-1)*adet
    return dict(**kayit,pdf_sayfa_sayisi=len(sayfalar),metinsiz_sayfalar=[n for n,p in enumerate(sayfalar,1) if not p],
                eslesen_sayfa_sayisi=len(hits),sonuclar=hits[i:i+adet])
