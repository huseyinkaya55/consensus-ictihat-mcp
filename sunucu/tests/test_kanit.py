import unittest
from unittest.mock import patch
import numpy as np
from turk_hukuku_ictihat import konu, semantik, denetim, yayinlar


class KanitTest(unittest.TestCase):
    def test_soru_ozel_verisini_gondermez(self):
        sorgular = konu.sorgular("Örneksoy için boş tahliye taahhüdü", "yargitay", "")
        self.assertGreater(len(sorgular), 1)
        self.assertNotIn("örneksoy", str(sorgular).lower())

    def test_negatif_aday_onerilmez(self):
        with patch.object(semantik, "_adaylar", return_value=[{"id":"1","baslik":"Futbol maçının sonucu"}]), \
             patch.object(semantik.kurum, "getir", return_value={"metin":"Futbol maçının sonucu"}), \
             patch.object(semantik, "_vektorler", side_effect=AssertionError):
            r = semantik.ara("İhale şartnamesi iptali", "rekabet", "ihale", 1, 3)
        self.assertEqual(r["sonuclar"], [])
        self.assertIn("uyari", r)

    def test_pasaj_birebir(self):
        t = "Kiracı tahliye  taahhüdünü\nimzaladı ve tarih boş bırakıldı."
        self.assertEqual(semantik._pasajlar(t,["tahliye","taahhüt","boş"])[0][0],t)

    def test_kunye_govdeden_alinmaz(self):
        t = 'Hukuk Genel Kurulu 2008/6-369 E. , 2008/394 K.\n"İçtihat Metni" 2008/369 E.'
        with patch.object(denetim.consensus_kaynak,"karar",return_value={"metin":t,"kaynak":"örnek"}):
            r=denetim.denetle("yargitay","1","uydurulmuş alıntı","2008/369","2008/394")
        self.assertFalse(r["esas_baslikta"])
        self.assertTrue(r["karar_baslikta"])
        self.assertFalse(r["alinti"]["birebir"])

    def test_alan_disi_kik_baglantisi(self):
        with self.assertRaises(ValueError):
            yayinlar.ekap_getir("https://example.com/karar")
