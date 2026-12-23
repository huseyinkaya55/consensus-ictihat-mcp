"""Yerel konu terimleri, kaynak sorguları ve pasaj kanıtı."""
import re
from functools import lru_cache

# Hukuk dili ve gündelik kullanım arasındaki biçim farkları. Karar kimliği içermez.
SOZLUK = {
    "tahliye": ("tahliy",), "taahhüt": ("taahhü",), "boş": ("boş", "beyaz"),
    "imza": ("imza",), "sonradan": ("sonradan", "doldur"), "kira": ("kira",),
    "biyometrik": ("biyometri", "parmak izi", "yüz tanıma", "el geometrisi"),
    "mesai": ("işçi", "personel", "mesai", "işe giriş", "iş yeri", "işyeri", "işveren", "memur", "çalışan"),
    "rıza": ("rıza", "rızas"), "ihale": ("ihale",), "rekabet": ("rekabet", "rakip"),
    "kıdem": ("kıdem",), "fesih": ("fesih", "fesh"), "tazminat": ("tazmin",),
    "mülkiyet": ("mülkiyet",), "kamulaştırma": ("kamulaştır",), "makul süre": ("makul süre",),
    "velayet": ("velayet",), "nafaka": ("nafaka",), "ziynet": ("ziynet",),
    "miras": ("miras",), "muvazaa": ("muvazaa",), "tenkis": ("tenkis",),
    "haciz": ("haciz", "hacz"), "itiraz": ("itiraz",), "menfi tespit": ("menfi tespit",),
    "tapu": ("tapu",), "tescil": ("tescil",), "ecrimisil": ("ecrimisil",),
    "ayıp": ("ayıp", "ayıb", "ayıplı"), "tüketici": ("tüketici",), "ayıplı mal": ("ayıplı mal",),
    "sigorta": ("sigorta",), "kasko": ("kasko",), "trafik": ("trafik",), "maluliyet": ("maluliyet",),
    "meslek hastalığı": ("meslek hastal",), "iş kazası": ("iş kaza",), "kusur": ("kusur",),
    "idari para cezası": ("idari para ceza",), "disiplin": ("disiplin",), "vergi": ("vergi",),
    "arabuluculuk": ("arabulucu",), "zamanaşımı": ("zamanaşım",), "istinaf": ("istinaf",),
    "ifade özgürlüğü": ("ifade özgür",), "adil yargılanma": ("adil yargılan",),
    "aşırı düşük teklif": ("aşırı düşük",), "iş deneyimi": ("iş deneyim",),
    "fazla mesai": ("fazla çalışma", "fazla mesai"), "tebligat": ("tebligat", "tebliğ"),
}
DUR = set("bir ile için veya gibi olarak ilişkin ilgili hakkında hangi nasıl sonra daha bunun durumda olabilir olması geçerliliği yazılması alınması tutulması tarihli sayılı tarihi veri".split())


def duz(s):
    return " ".join(re.findall(r"[^\W_]+", s.replace("İ", "i").replace("I", "ı").lower()))


@lru_cache(maxsize=128)
def desen(terim):
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, SOZLUK.get(terim, (terim[:6],)))) + ")")


def kavramlar(soru):
    s = duz(soru)
    bilinen = [k for k in SOZLUK if desen(k).search(s)]
    diger = [w for w in s.split() if len(w) >= 4 and w not in DUR and not any(desen(k).search(w) for k in bilinen)]
    return list(dict.fromkeys(bilinen + diger))[:20]


def sorgular(soru, kaynak, on):
    # Kişinin olay anlatımını otomatik olarak dışarı göndermeyiz.
    kav = set(kavramlar(soru + " " + on))
    if kaynak in ("kvkk", "rekabet", "anayasa"):
        terimler = [on]
        if "biyometrik" in kav:
            terimler.extend(["parmak izi", "biyometrik"])
        if "mesai" in kav:
            terimler.append("işe giriş çıkış")
        terimler.extend(k for k in SOZLUK if k in kav)
    else:
        terimler = []
        if {"tahliye", "taahhüt"} <= kav:
            for grup in ('"tahliye taahhüdü"', '"tahliye taahhütnamesi"'):
                terimler.append(grup + (" AND boş" if "boş" in kav else ""))
        if on:
            terimler.append(" AND ".join(duz(on).split()))
        temel = [k for k in SOZLUK if k in kav]
        if temel:
            terimler += [" AND ".join(temel[:3]), " AND ".join(temel[:2])]
    # Kullanıcının verdiği uzun ön aramanın sözcük ve öbeklerini de ayrı deneyebiliriz.
    kelimeler = [w for w in duz(on).split() if w not in DUR]
    if len(kelimeler) >= 2:
        if kaynak in ("kvkk", "rekabet", "anayasa"):
            terimler.extend((" ".join(kelimeler[:-1]), " ".join(kelimeler[1:]), max(kelimeler, key=len)))
        else:
            terimler.extend(('"'+ " ".join(kelimeler) +'"', " AND ".join(kelimeler[:2])))
    return list(dict.fromkeys(t for t in terimler if t.strip()))[:4]


def kanit(s, kavram):
    return {k for k in kavram if desen(k).search(s)}


def uygun(eslesen, kavram):
    if not kavram or len(eslesen) < min(len(kavram), max(2, (len(kavram)+2)//3)):
        return False
    for grup in ({"tahliye", "taahhüt"}, {"mesai", "biyometrik"}):
        if grup <= set(kavram) and not grup <= eslesen:
            return False
    return True
