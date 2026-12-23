"""Kararın kendi değerlendirmesini aktarılmış görüşlerden ayır."""
import re
from . import konu

GEREKCE = re.compile(r"^(?:(?:[IVX]+|[A-D]|\d+)\s*[.)-]\s*)?(?:gerekçe|değerlendirme|uyuşmazlık ve hukuki nitelendirme|gerekçe ve sonuç|inceleme ve gerekçe|hukuki değerlendirme)\s*[:.]?$", re.I)
HUKUM = re.compile(r"^\s*(?:(?:[IVX]+|[A-D]|\d+)\s*[.)-]\s*)?(?:sonuç|hüküm|karar sonucu)\s*[:.\-]", re.I|re.M)
AYRI = re.compile(r"^\s*(?:[IVX]+[.)]\s*)?(?:karşı\s*oy|muhalefet şerhi|ayrışık oy|karşı görüş)(?:\s|:|$)",re.I|re.M)
AKTARIM = re.compile(r"(?:karşı\s*oy|karşı görüş|görüş ileri sürülmüş|öneren görüş|görüş benimsenmemiş|direnme gerekçesi|mahkemece.*gerekçesiyle|davalı vekili.*savunmuştur|davacı vekili.*istemiştir)",re.I)
SON_KANAAT = re.compile(r"(?:doğru (?:değildir|görülmemiştir|bulunmamıştır|olmamıştır)|bozmayı gerektirmiştir|isabetli değildir|usul ve yasaya aykırıdır|bozulması (?:gerekmiştir|uygun bulunmuştur)|karar vermekten ibarettir|usulüne uygun değildir|yerinde değildir|yerindedir|isabetlidir|isabetsizlik (?:yoktur|bulunmamaktadır))[.\s]*$",re.I)

def bolumler(metin):
    karar = AYRI.split(metin,maxsplit=1)[0]
    ayrac = list(HUKUM.finditer(karar))
    if len(ayrac) != 1:
        return [], ""
    once = karar[:ayrac[0].start()]
    hukum = karar[ayrac[0].start():].strip()
    satirlar = [p.strip() for p in once.splitlines() if p.strip()]
    basliklar = [i for i,p in enumerate(satirlar) if GEREKCE.fullmatch(p)]
    if basliklar:
        satirlar = satirlar[basliklar[-1]+1:]
    else:
        satirlar = [p for p in satirlar[-4:] if SON_KANAAT.search(p) and not any(c in p for c in '“”«»"')]
    return [p for p in satirlar if len(p)>40 and not AKTARIM.search(mahkeme_sozu(p))], hukum

def mahkeme_sozu(p):
    # Aynı paragraf hem savunmayı aktarabilir hem de açıkça reddedebilir.
    gecis=list(re.finditer(r"\b(?:savunmuş|ileri sürmüş|iddia etmiş) ise de[,;]?\s+",p,re.I))
    return p[gecis[-1].end():] if gecis else p

def sec(metin,kavram):
    paragraflar,hukum=bolumler(metin)
    uygun=[]
    for p in paragraflar:
        es=konu.kanit(konu.duz(mahkeme_sozu(p)),kavram)
        if konu.uygun(es,kavram):
            olaya_uygulama = bool(re.search(r'\b(?:somut olay|bu durumda|bu nedenle|hâl böyle olunca)',p,re.I))
            uygun.append(((olaya_uygulama,len(es)),p))
    if not uygun:
        return None
    _,p=max(uygun,key=lambda a:a[0])
    no=re.match(r'^(\d+)\s*[.)]\s*',p)
    return dict(gerekce_paragrafi=p, mahkeme_pasaji=mahkeme_sozu(p),paragraf_no=int(no[1]) if no else None,
                hukum_pasaji=hukum,paragraf_kaynagi="kararı veren mahkemenin değerlendirmesi")

def emsal_suz(sonuc,soru,adet):
    """Olayın belirleyici unsurunu gerekçesi karşılamayan sonuçları adaylara indir."""
    if sonuc["kaynak"] in {"anayasa","kvkk","rekabet"}:
        return sonuc
    kelimeler=konu.duz(soru)
    # Çok sözcüklü hukuk kavramları tek bir olguyu tanımlar. "Aile konutu"
    # içeren bir soruya yalnız genel tahliye kuralı sunulamaz.
    zorunlu=[k for k in konu.SOZLUK if " " in k and konu.desen(k).search(kelimeler)]
    aktarim=re.compile(r"(?:iddia edilmiştir|ileri sürülmüştür|savunulmuştur|talep edilmiştir|dilekçesinde)",re.I)
    arastirma=list(sonuc["arastirma_adaylari"])
    kalan=[]
    for k in sonuc["sonuclar"]:
        kanit=k["mahkeme_pasaji"]
        eksik=[t for t in zorunlu if not konu.desen(t).search(konu.duz(kanit))]
        if eksik or aktarim.search(kanit):
            arastirma.append({a:k[a] for a in ("id","mahkeme","esas_no","karar_no","karar_tarihi","kaynak","atif") if a in k} |
                             {"durum":"Belirleyici unsur veya görüşün mahkemeye aidiyeti doğrulanamadı"})
        else:
            kalan.append(k)
    sonuc["sonuclar"]=kalan
    sonuc["arastirma_adaylari"]=arastirma[:adet]
    if not kalan:
        sonuc.setdefault("uyari","İncelenen adaylarda sorunun belirleyici unsuru için mahkemeye ait gerekçe doğrulanamadı.")
    return sonuc
