import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
import numpy as np

from turk_hukuku_ictihat import kurum, semantik


class AramaTesti(unittest.TestCase):
    def test_kvkk_haber_ve_yayin_tarihini_ayirir(self):
        html = """
        <div class="search__title">2</div>
        <div class="search__box-item"><div class="link">
        <a href="/Icerik/1/2024-123">02/05/2024 tarihli ve 2024/123 sayılı Karar Özeti</a>
        </div></div>
        <div class="search__box-item"><div class="link">
        <a href="/Icerik/2/haber">Kurul kararı hakkında duyuru</a>
        </div></div>"""
        with patch.object(kurum, "_sayfa", return_value=BeautifulSoup(html, "html.parser")):
            kayit, = kurum.ara("kvkk", "karar", 1)["sonuclar"]
        self.assertEqual(kayit["karar_tarihi"], "02.05.2024")
        self.assertEqual(kayit["belge_turu"], "karar_ozeti")

    def test_kvkk_baska_kunye_kabul_etmez(self):
        html = '<div class="news__detail-article"><h2>2024/25 sayılı karar özeti</h2></div>'
        with patch.object(kurum, "_sayfa", return_value=BeautifulSoup(html, "html.parser")):
            with self.assertRaises(LookupError):
                kurum.getir("kvkk", "1/2024-24")

    def test_semantik_puani_pasajla_baglar(self):
        adaylar = [{"id": "1", "baslik": "ihale teklif incelemesi A"}, {"id": "2", "baslik": "ihale teklif incelemesi B"}]
        vektorler = [np.array([[1, 0]]), np.array([[0, 1]]), np.array([[1, 0]])]
        with patch.object(kurum, "ara", return_value={"sonuclar": adaylar}), \
             patch.object(kurum, "getir", side_effect=[{"metin": "ihale teklif incelemesi A"}, {"metin": "ihale teklif incelemesi B"}]), \
             patch.object(semantik, "_vektorler", side_effect=vektorler):
            sonuc = semantik.ara("ihale teklif", "rekabet", "", 1, 1)
        self.assertEqual(sonuc["aday_sayisi"], 2)
        kayit, = sonuc["sonuclar"]
        self.assertEqual((kayit["id"], kayit["eslesen_pasaj"]), ("2", "ihale teklif incelemesi B"))
