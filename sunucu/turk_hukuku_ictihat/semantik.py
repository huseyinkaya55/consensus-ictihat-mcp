"""Resmî kayıtlardan gelen aday pasajları yerel multilingual-e5 ile sıralar."""
import hashlib
import os
from pathlib import Path
import tempfile
from threading import Lock

import httpx

from . import consensus_kaynak, kurum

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


def _parcalar(metin):
    kelimeler = metin.split()
    bloklar = [" ".join(kelimeler[i:i+100]) for i in range(0, len(kelimeler), 85)]
    if len(bloklar) <= 8:
        return bloklar
    return [bloklar[round(i*(len(bloklar)-1)/7)] for i in range(8)]


def ara(soru, kaynak, on_arama, sayfa, adet):
    soru = soru.strip()
    if not soru or len(soru) > 2000:
        raise ValueError("1 ile 2000 karakter arasında bir soru yazın.")
    if sayfa < 1 or not 1 <= adet <= 10:
        raise ValueError("Sayfa en az 1, sonuç adedi 1 ile 10 arasında olmalı.")
    if kaynak in ("rekabet", "kvkk"):
        liste = kurum.ara(kaynak, on_arama, sayfa)["sonuclar"]
        alan = "Rekabet Kurulu karar başlıkları" if kaynak == "rekabet" else "KVKK karar özetlerinden pasajlar"
    else:
        aym = kaynak == "anayasa"
        liste = consensus_kaynak.ara(kaynak, on_arama, adet=25 if aym else 5, sayfa=sayfa,
                                     baslangic_tarihi=None if on_arama else "1900-01-01")["sonuclar"]
        alan = "AYM konu ve başlıkları" if aym else "Karar başına en çok sekiz tam metin pasajı"
    sonuc = dict(kaynak=kaynak, sayfa=sayfa, aday_sayisi=len(liste), kapsam=alan,
                 model="multilingual-e5-small", sonuclar=[])
    ifadeler = []
    gruplar = []
    for kayit in liste:
        if kaynak == "kvkk":
            belge = kurum.getir("kvkk", kayit["id"])
            parcalar = _parcalar(belge["metin"])
        elif kaynak in ("rekabet", "anayasa"):
            parcalar = _parcalar(" ".join(filter(None, [kayit.get("baslik"), kayit.get("konu")])))
        else:
            belge = consensus_kaynak.karar(kaynak, kayit["id"])
            parcalar = _parcalar(belge["metin"])
        if parcalar:
            gruplar.append((kayit, len(ifadeler), len(parcalar)))
            ifadeler.extend(parcalar)
    if not ifadeler:
        return sonuc
    soru_vektoru = _vektorler(["query: " + soru])[0]
    belge_vektorleri = _vektorler(["passage: " + p for p in ifadeler])
    puanlar = belge_vektorleri @ soru_vektoru
    for kayit, ilk, uzunluk in gruplar:
        en_iyi = ilk + int(puanlar[ilk:ilk+uzunluk].argmax())
        sonuc["sonuclar"].append(dict(kayit, benzerlik=round(float(puanlar[en_iyi]), 5),
                                      eslesen_pasaj=ifadeler[en_iyi]))
    sonuc["sonuclar"].sort(key=lambda k: k["benzerlik"], reverse=True)
    sonuc["sonuclar"] = sonuc["sonuclar"][:adet]
    return sonuc
