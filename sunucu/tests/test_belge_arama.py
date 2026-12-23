import unittest
from unittest.mock import patch

from turk_hukuku_ictihat import belge_arama as arama


class BelgeAramaTest(unittest.TestCase):
    def test_dergi_sayfa_sirasi_ve_birebir_pasaj(self):
        belge = {"sayi": 2, "kaynak": "https://www.sigortatahkim.org/ornek.pdf"}
        sayfalar = ("", "DEĞER\nKAYBI örneği", "İkinci değer kaybı örneği")
        with patch.object(arama, "_dergi", return_value=(belge, sayfalar)):
            sonuc = arama.dergide_ara(2, "değer kaybı", 2, 1)
            self.assertEqual(sonuc["eslesen_sayfa_sayisi"], 2)
            self.assertEqual(sonuc["metinsiz_sayfalar"], [1])
            es = sonuc["sonuclar"][0]
            self.assertEqual(es["pdf_sayfasi"], 3)
            self.assertIn(es["pasaj"], arama.dergi_sayfasi(2, 3)["metin"])
            with self.assertRaises(LookupError):
                arama.dergi_sayfasi(2, 1)
            with self.assertRaises(ValueError):
                arama.dergi_sayfasi(2, 0)

    def test_mevzuat_ifadesi_ve_sayfalama(self):
        belge = {"metin": "a.b aXb a.b", "kaynak": "örnek"}
        with patch.object(arama.yayinlar, "mevzuat_getir", return_value=belge):
            r = arama.mevzuat_icinde("7", "a.b", 2, 1)
            self.assertEqual(r["toplam"], 2)
            self.assertEqual(r["sonuclar"][0]["sira"], 2)
            self.assertEqual(arama.mevzuat_icinde("7", "a.b", 3, 1)["sonuclar"], [])
            with self.assertRaises(ValueError):
                arama.mevzuat_icinde("7", " ", 1, 1)
