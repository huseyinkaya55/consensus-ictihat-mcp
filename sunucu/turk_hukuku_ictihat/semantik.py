"""Resmî kayıtlardan gelen aday pasajları yerel multilingual-e5 ile sıralar."""
import hashlib
import os
import re
from pathlib import Path
import tempfile
import sqlite3
from threading import Lock

import httpx

from . import consensus_kaynak, kurum, konu, gerekce, dizin
from itertools import zip_longest
from functools import lru_cache

MODEL = "Xenova/multilingual-e5-small"
SURUM = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
DOSYALAR = {
    "tokenizer.json": ("0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39", 17082730),
    "onnx/model_fp16.onnx": ("0e0fe349c99ea21c6f3aa273af21f7fb753c1e1174ef1647032029c2be3251c3", 235336732),
}
_kilit = Lock()
_model = None


def _dosya(ad):
    ozet, boyut = DOSYALAR[ad]
    dizin = Path.home() / ".cache" / "consensus-ictihat" / SURUM
    dizin.mkdir(parents=True, exist_ok=True)
    hedef = dizin / Path(ad).name
    if hedef.is_file() and hedef.stat().st_size == boyut:
        with hedef.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == ozet:
                return hedef
    url = f"https://huggingface.co/{MODEL}/resolve/{SURUM}/{ad}"
    with tempfile.NamedTemporaryFile(dir=dizin, delete=False) as f:
        gecici = Path(f.name)
    try:
        h = hashlib.sha256()
        with httpx.stream("GET", url, follow_redirects=True, timeout=90) as r, gecici.open("wb") as f:
            r.raise_for_status()
            for blok in r.iter_bytes(256 * 1024):
                f.write(blok)
                h.update(blok)
                if f.tell() > boyut:
                    raise ValueError("Model dosyası beklenenden büyük.")
        if gecici.stat().st_size != boyut or h.hexdigest() != ozet:
            raise ValueError("Model dosyasının bütünlüğü doğrulanamadı.")
        os.replace(gecici, hedef)
    finally:
        gecici.unlink(missing_ok=True)
    return hedef


def model():
    global _model
    with _kilit:
        if _model is None:
            from tokenizers import Tokenizer
            import onnxruntime as ort
            tok = Tokenizer.from_file(str(_dosya("tokenizer.json")))
            tok.enable_truncation(max_length=384)
            tok.enable_padding(pad_id=tok.token_to_id("<pad>"), pad_token="<pad>")
            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            sess = ort.InferenceSession(str(_dosya("onnx/model_fp16.onnx")), options,
                                        providers=["CPUExecutionProvider"])
            _model = tok, sess
    return _model


def _vektorler(metinler):
    import numpy as np
    tok, sess = model()
    vektorler = []
    # Her pasajı bağımsız kodlayarak bellek kullanımını uzun belgelerde de sınırla.
    for metin in metinler:
        kod = tok.encode(metin)
        ids = np.array([kod.ids], dtype=np.int64)
        maske = np.array([kod.attention_mask], dtype=np.int64)
        dizi, = sess.run(None, {"input_ids": ids, "attention_mask": maske,
                                "token_type_ids": np.zeros_like(ids)})
        toplam = (dizi * maske[:, :, None]).sum(axis=1)
        vektorler.extend(toplam / np.maximum(np.linalg.norm(toplam, axis=1, keepdims=True), 1e-12))
    return np.array(vektorler)


@lru_cache(maxsize=1)
def _terim_vektorleri():
    terimler=tuple(konu.SOZLUK)
    return terimler,_vektorler(["passage: "+t for t in terimler])

def _anonim_terimler(soru):
    terimler,vektorler=_terim_vektorleri()
    puanlar=vektorler @ _vektorler(["query: "+soru])[0]
    return [terimler[i] for i in puanlar.argsort()[::-1][:3] if puanlar[i]>=.84]

def _adaylar(kaynak, sorgular, sayfa):
    listeler = []
    for sorgu in sorgular:
        if kaynak in ("rekabet", "kvkk"):
            yanit = kurum.ara(kaynak, sorgu, sayfa, genislet=False)
        else:
            yanit = consensus_kaynak.ara(kaynak, sorgu, adet=24, sayfa=sayfa, siralama="kaynak")
        listeler.append(yanit["sonuclar"])
    adaylar = {}
    for sira in zip_longest(*listeler):
        for k in sira:
            if k:
                adaylar.setdefault(k["id"], k)
    return list(adaylar.values())


def _pasajlar(metin, kavram):
    kelimeler = list(re.finditer(r"\S+", metin))
    sonuc = []
    for i in range(0, len(kelimeler), 75):
        pasaj = metin[kelimeler[i].start():kelimeler[min(i+114, len(kelimeler)-1)].end()]
        eslesen = konu.kanit(konu.duz(pasaj), kavram)
        if konu.uygun(eslesen, kavram):
            sonuc.append((pasaj, sorted(eslesen)))
    sonuc.sort(key=lambda x: len(x[1]), reverse=True)
    return sonuc[:4]


def ara(soru, kaynak, on_arama, sayfa, adet, inceleme_limiti=None):
    if not 1 <= len(soru.strip()) <= 2000 or not 1 <= sayfa <= 10000 or not 1 <= adet <= 10:
        raise ValueError("Soru 1–2000 karakter, sayfa 1–10000 ve adet 1–10 arasında olmalı.")
    sorgular = konu.sorgular(soru, kaynak, on_arama.strip())
    if not sorgular:
        sorgular=_anonim_terimler(soru)
    kavram = konu.kavramlar(soru)
    adaylar = _adaylar(kaynak, sorgular, sayfa)
    yerel = []
    dizin_uyarisi = None
    if sayfa == 1 and kaynak not in ("kvkk","rekabet","anayasa"):
        try:
            yerel = dizin.ara(kaynak,kavram)
        except (sqlite3.Error,OSError) as exc:
            dizin_uyarisi = type(exc).__name__
        birlesik = {}
        for satir in zip_longest(adaylar,yerel):
            for k in satir:
                if k:
                    birlesik.setdefault(k["id"],k)
        adaylar = list(birlesik.values())
    if kaynak in ("rekabet", "kvkk", "anayasa"):
        adaylar.sort(key=lambda k: len(konu.kanit(konu.duz(k.get("baslik", "") or ""), kavram)), reverse=True)
    sinir = 16 if kaynak in ("rekabet", "kvkk", "anayasa") else 12
    if inceleme_limiti is not None:
        if not 1 <= inceleme_limiti <= 36:
            raise ValueError("İnceleme limiti 1–36 arasında olmalı.")
        sinir = inceleme_limiti
    sonuc = dict(kaynak=kaynak, sayfa=sayfa, aday_sayisi=len(adaylar), incelenen=0,
                 kaynak_sorgulari=sorgular, model="multilingual-e5-small", sonuclar=[],
                 okunamayan=0, kapsam="Kaynak sırasından birleştirilen sınırlı aday havuzu")
    sonuc.update(yerel_aday=len(yerel), dizin_uyarisi=dizin_uyarisi, arastirma_adaylari=[])
    gruplar = []
    for k in adaylar[:sinir]:
        baslik_kaniti = konu.kanit(konu.duz(k.get("baslik") or ""), kavram)
        if kaynak == "kvkk" and {"biyometrik", "mesai"} <= set(kavram) and not {"biyometrik", "mesai"} <= baslik_kaniti:
            continue
        try:
            belge = (kurum.getir(kaynak,k["id"]) if kaynak in ("kvkk","rekabet")
                     else consensus_kaynak.karar(kaynak,k["id"]))
            metin = belge["metin"]
        except (httpx.HTTPError, LookupError, ValueError) as hata:
            if isinstance(hata, httpx.HTTPStatusError) and hata.response.status_code == 429 or "sınır" in str(hata):
                raise
            sonuc["okunamayan"] += 1
            continue
        sonuc["incelenen"] += 1
        if kaynak not in ("kvkk", "rekabet", "anayasa"):
            from .denetim import metin_kunyesi
            k = dict(k, metin_kunyesi=metin_kunyesi(metin))
            if any(not k.get(a) or k[a]!=k["metin_kunyesi"].get(a) for a in ("esas_no","karar_no")):
                continue
            try:
                dizin.ekle(kaynak,k,metin)
            except (sqlite3.Error,OSError) as exc:
                sonuc["dizin_uyarisi"]=type(exc).__name__
            kanit = gerekce.sec(metin,kavram)
            if not kanit:
                if _pasajlar(metin,kavram):
                    sonuc["arastirma_adaylari"].append(dict(k, durum="Mahkemenin kendi gerekçesi ayrıştırılamadı"))
                continue
            k=dict(k,**kanit)
            parcalar=_pasajlar(kanit["mahkeme_pasaji"],kavram)
        else:
            if belge.get("sayfa_metinleri"):
                parcalar=sorted((ps for t in belge["sayfa_metinleri"] for ps in _pasajlar(t,kavram)),
                                key=lambda ps:len(ps[1]),reverse=True)[:4]
            else:
                parcalar=_pasajlar(metin,kavram)
                if kaynak=="anayasa":
                    numarali=[]
                    for p in metin.splitlines():
                        if re.match(r"^\s*\d+[.)]\s",p):
                            numarali.extend(_pasajlar(p,kavram))
                    if numarali:
                        parcalar=sorted(numarali,key=lambda ps:len(ps[1]),reverse=True)[:4]
            k=dict(k,belge_turu=belge.get("belge_turu","karar"),eslesme_alani="resmî belge metni")
        if parcalar:
            gruplar.append((k,parcalar,belge))
    if gruplar:
        sorgu_v = _vektorler(["query: " + soru])[0]
        for k, parcalar, belge in gruplar:
            puanlar = _vektorler(["passage: " + t for t, _ in parcalar]) @ sorgu_v
            en = max(range(len(parcalar)), key=lambda i: .7*float(puanlar[i]) + .3*len(parcalar[i][1])/len(kavram))
            pasaj, eslesen = parcalar[en]
            benzerlik = float(puanlar[en])
            if kaynak=="anayasa":
                no=next((m[1] for line in belge["metin"].splitlines() if pasaj in line
                         and (m:=re.match(r"^\s*(\d+)[.)]\s",line))),None)
                k=dict(k,paragraf_no=int(no) if no else None)
            if belge.get("sayfa_metinleri"):
                sayfa_no=next((n for n,t in enumerate(belge["sayfa_metinleri"],1) if pasaj in t),None)
                k=dict(k,pdf_sayfasi=sayfa_no)
            if benzerlik >= .80:
                puan = .7 * benzerlik + .3 * len(eslesen)/len(kavram)
                sonuc["sonuclar"].append(dict(k, benzerlik=round(benzerlik, 5), siralama_puani=round(puan, 5),
                                              eslesen_pasaj=pasaj, eslesen_kavramlar=eslesen))
    sonuc["sonuclar"].sort(key=lambda k: k["siralama_puani"], reverse=True)
    sonuc["sonuclar"] = sonuc["sonuclar"][:adet]
    sonuc["arastirma_adaylari"]=sonuc["arastirma_adaylari"][:adet]
    if not sonuc["sonuclar"]:
        sonuc["uyari"] = ("Resmî kaynağa gönderilecek kısa bir on_arama terimi verin." if not sorgular else
                          "Taranan adaylarda yeterli pasaj kanıtı bulunamadı. Kaynakta emsal bulunmadığı anlamına gelmez.")
    return gerekce.emsal_suz(sonuc,soru,adet)
