import unittest
from unittest.mock import patch

from turk_hukuku_ictihat import yon

OLAY = "Kiracının adi yazılı tahliye taahhüdündeki tarihe itirazı var."
KONU = "tahliye taahhüdü"
TALEP = "itirazın kaldırılması"
K = dict(id="1", mahkeme="Yargıtay 1. Hukuk Dairesi", esas_no="2000/1", karar_no="2000/2", karar_tarihi="01.01.2000")
OLGU = "Adi yazılı tahliye taahhüdündeki tarihe kiracı itiraz etmiştir. "
LEHE = OLGU + "Bu nedenle itirazın kaldırılmasına karar verilmesi gerekirken davanın reddine karar verilmesi doğru değildir."
ALEYHE = OLGU + "İtirazın kaldırılması isteminin reddine karar verilmesi gerekirken aksi karar verilmesi doğru değildir."

def belge(p):
    return '1. Hukuk Dairesi 2000/1 E. , 2000/2 K.\n"İçtihat Metni"\n' + p + '\nSONUÇ: Kararın BOZULMASINA oybirliğiyle karar verildi.'

class YonTest(unittest.TestCase):
    def bak(self,paragraf,**kw):
        return yon.degerlendir(K,belge(paragraf),kw.get("olay",OLAY),KONU,TALEP)

    def test_iki_bozmada_farkli_talep_sonuclari(self):
        self.assertEqual(self.bak(LEHE)["talep_yonu"],"kabul")
        self.assertEqual(self.bak(ALEYHE)["talep_yonu"],"ret")
        self.assertEqual(self.bak(ALEYHE)["gerekce_paragrafi"],ALEYHE)

    def test_taraf_alt_mahkeme_ve_karsi_oy(self):
        for giris in ["Davacı vekili dilekçesinde ", "İlk derece mahkemesinin gerekçesi şöyledir: ", "KARŞI OY\n"]:
            self.assertIsNone(self.bak(giris+LEHE))
        self.assertIsNone(self.bak(LEHE.replace('doğru değildir.', 'doğru olmadığını ileri sürmüştür.')))

    def test_onamada_acik_talep_ve_gerekce(self):
        p = "İş sözleşmesinin feshi nedeniyle kıdem tazminatı talebinin reddine karar verilmesi yerindedir."
        m = belge(p).replace("BOZULMASINA", "ONANMASINA")
        row = yon.degerlendir(K, m, "İş sözleşmesinin feshi nedeniyle kıdem tazminatı isteniyor.", "kıdem tazminatı", "kıdem tazminatı")
        self.assertEqual((row["talep_yonu"], row["karar_turu"]), ("ret", "onama"))
        self.assertIsNone(yon.degerlendir(K, m.replace("yerindedir", "istendiği belirtilmiştir"), OLAY, KONU, TALEP))

    def test_karisik_ve_ilgisiz_sonuclar(self):
        self.assertIsNone(self.bak(LEHE+'\n'+ALEYHE))
        self.assertIsNone(self.bak(LEHE,olay="Hekim hatası üzerine doğan maluliyet ve ameliyat izleri"))
        self.assertIsNone(self.bak(LEHE.replace("itirazın kaldırılmasına", "bilirkişi raporu alınmasına")))
        self.assertIsNone(yon.degerlendir(dict(K,esas_no="1999/1"),belge(LEHE),OLAY,KONU,TALEP))
        self.assertIsNone(yon.degerlendir(K,belge(LEHE).replace("BOZULMASINA","ONANMASINA"),OLAY,KONU,TALEP))

    @patch.object(yon.consensus_kaynak,"karar")
    @patch.object(yon.consensus_kaynak,"ara")
    def test_yon_degistirme_ve_gizlilik(self,ara,karar):
        ara.return_value={"sonuclar":[K]}
        karar.return_value={"metin":belge(LEHE)}
        x=yon.ara(OLAY+" Özel tanık bilgisi.",KONU,TALEP,"talebe_karsi",1,8)
        self.assertEqual(x["aleyhe"][0]["id"],"1")
        self.assertFalse(x["lehe"])
        self.assertEqual(karar.call_count,1)
        self.assertNotIn("tanık",str(ara.call_args_list))
