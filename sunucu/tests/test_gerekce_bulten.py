import os
import tempfile
import unittest
from unittest.mock import patch
from bs4 import BeautifulSoup
from turk_hukuku_ictihat import gerekce,konu,bulten,dizin

class GuvenilirSonuc(unittest.TestCase):
    def test_direnme_ve_azlik_gorusu_ayrilir(self):
        metin = """Direnme Kararı:
9. Alt mahkeme tahliye taahhüdünün ispat yükünü davacıda görmüştür.
III. GEREKÇE
22. Somut olayda tahliye taahhüdünün önce imzalatıldığını kiracı ispat etmelidir.
23. Karşı görüş olarak tahliye taahhüdünde ispat yükünün davacıya ait olduğu ileri sürülmüştür.
IV. SONUÇ:
Direnme kararının BOZULMASINA.
KARŞI OY
Tahliye taahhüdü konusunda sonuç farklı olmalıdır."""
        sonuc=gerekce.sec(metin,konu.kavramlar("tahliye taahhüdü ispat"))
        self.assertEqual(sonuc["paragraf_no"],22)
        self.assertNotIn("KARŞI OY",sonuc["hukum_pasaji"])
        self.assertIn(sonuc["gerekce_paragrafi"],metin)
        self.assertIsNone(gerekce.sec(metin.replace("III. GEREKÇE","Tarafların görüşleri:"),["tahliye","taahhüt"]))
    def test_arsiv_yalniz_resmi_kaynak(self):
        html='<p>10 Eylül 2026 tarihli 373 Sayılı Toplantı <a href="https://ticaret.gov.tr/data/x.pdf">aç</a><br>8 Ekim 2026 tarihli 374 Sayılı Toplantı <a href="https://example.com/data/y.pdf">aç</a></p>'
        with patch.object(bulten.kurum,"_sayfa",return_value=BeautifulSoup(html,"html.parser")):
            rows=bulten._liste("reklam",2026,1,0)
            self.assertEqual([r["sayi"] for r in rows],[373])
    def test_kaynak_ayrimi(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,CONSENSUS_ICTIHAT_DIZIN=tmp):
            metin="Ticari defterler ve fatura kayıtları arasındaki ilişki bu paragrafta değerlendirildi."
            dizin.ekle("yargitay",{"id":"1"},metin)
            self.assertEqual(dizin.ara("yargitay",["fatura"]),[{"id":"1"}])
            self.assertEqual(dizin.ara("idari",["fatura"]),[])
    def test_aile_konutu_genel_tahliyeye_indirgenmez(self):
        row={"id":"1","mahkeme_pasaji":"Tahliye taahhüdü süresinde verilmiştir."}
        d={"kaynak":"yargitay","sonuclar":[row],"arastirma_adaylari":[]}
        gerekce.emsal_suz(d,"Aile konutunda tahliye taahhüdü",3)
        self.assertFalse(d["sonuclar"])
        self.assertEqual(d["arastirma_adaylari"][0]["id"],"1")
