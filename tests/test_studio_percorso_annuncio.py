import unittest
from unittest.mock import patch, MagicMock
from types import SimpleNamespace
from dealfinder.web import studio_stock as S, studio_bot as B, studio_portali as P, studio_zernio as Z
from dealfinder.web import gestionale as G, gestionale_inserimento as GI, studio_tutto as T, gestionale_uscite as U
from dealfinder.integrazioni import foto_ai as FA

class Percorso(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.auto = dict(id=19, marca="Jaguar", modello="F-Pace", anno=2019, mese=2, km=88000, prezzo=17900,
                         stato="bozza", cambio="automatico", carburante="diesel", potenza_kw=132, targa="AB123CD")
    def test_bozza(self):
        with patch.object(S, "_auto", return_value=self.auto), patch.object(T,"_foto_ids",return_value=[1,2,3,4]), \
             patch.object(T,"_fornitore_foto",return_value=(object(),GI,FA)), patch.object(G,"genera_annuncio",side_effect=TimeoutError), \
             patch.object(G,"aggiorna_auto") as salva, patch.object(S,"avvia_preparazione",return_value={"frase":"Foto in corso"}) as avvia, \
             patch.object(S,"_portali_di") as portali:
            args, frase = S.prepara_pubblicazione(self.conn,1,dict(id=19,solo_bozza=True,foto_della_chat=False))
            self.assertIn("Jaguar",args["testi"]["titolo"])
            self.assertIn("88.000",args["testi"]["descrizione"])
            self.assertNotIn("AB123CD",str(args["testi"]))
            self.assertIn("senza inviare",frase)
            S.prepara_e_pubblica(self.conn,{"id":1},args)
            salva.assert_called_once()
            self.assertEqual(avvia.call_args.args[2:5],(19,True,False))
            portali.assert_not_called()
    def test_inserimento(self):
        c=self.conn
        c.execute.return_value.fetchone.return_value=None
        with patch.object(S,"_foto_chat",return_value=([b'a',b'b',b'c'],0)), patch.object(S,"_nuova_bozza",return_value=12), \
             patch.object(S,"_foto_bozza",return_value=3), patch.object(S,"_analizza",return_value={"targa":{"testo":"AB123CD","confidenza":1}}), \
             patch.object(GI,"_visura",return_value={"ok":True,"dati":dict(self.auto,prima_immatricolazione="2019-02-01")}), \
             patch.object(S,"_utente",return_value={"id":1}), patch.object(S,"_VT",return_value=SimpleNamespace(normalizza=lambda t:t,decifra=lambda t:t,valida=lambda t:True,cifra=str,impronta=str)):
            dati=dict(km=88000,prezzo=17900,pubblica=True,portali="Auto Scout",migliora_foto=True)
            a,t=S.prepara_aggiungi(c,1,dati)
            self.assertEqual(a["portali"],["autoscout24"])
            self.assertEqual(a["dati"]["mese"],2)
            self.assertIn("Jaguar",a["dati"]["titolo_annuncio"])
            self.assertNotIn("AB123CD",t)
            self.assertIn("AutoScout24",t)
            with self.assertRaisesRegex(S.D.Errore,"prezzo"):
                S.prepara_aggiungi(c,1,dict(dati,prezzo=None))
    def test_non_pubblicare_foto_fallite(self):
        self.conn.execute.return_value.fetchone.return_value={"auto_id":19,"passi":{"migliora":True,"pubblica":True}}
        with patch.object(S,"_auto",return_value=self.auto),patch.object(T,"prepara_migliora_foto",return_value=({},"")), \
             patch.object(T,"migliora_foto",return_value={"ok":False,"migliorate":0,"riassunto":"0 foto"}), \
             patch.object(S,"_portali_di") as porta,patch.object(S.D,"avviso"),patch.object(T,"registra"):
            self.assertEqual(S.lavora(self.conn,{"id":1},99)["stato"],"errore")
            porta.assert_not_called()
    def test_risposta_arrivata_durante_generazione(self):
        eseguiti=[]
        def rispondi(*a):
            eseguiti.append(a)
            if len(eseguiti)==1:
                B.nuovo_messaggio(4,8)
        with patch.object(B,"SINCRONO",False),patch.object(B,"_conn",return_value=MagicMock()),patch.object(B,"DORMI"), \
             patch.object(B,"rispondi",side_effect=rispondi),patch.object(B.threading,"Thread",side_effect=lambda **k:SimpleNamespace(start=k["target"])):
            B.nuovo_messaggio(4,8)
        self.assertEqual(len(eseguiti),2)
        self.assertNotIn((4,8),B._IN_CORSO)
    def test_post_accettato(self):
        with patch.object(Z,"_api",return_value=(202,{"post":{"id":"prova"}})) as api, \
             patch.object(Z,"_cifra",return_value=SimpleNamespace(togli=lambda t:{"zernio":"prova"})),patch.object(Z,"_dati_rete",return_value={}):
            r=Z.pubblica(self.conn,{},"instagram",{"id":12},{"url":"https://example.invalid/prova"})
            self.assertTrue(r["in_lavorazione"])
            self.assertEqual(r["zernio_post"],"prova")
            api.assert_called_once()

if __name__=="__main__":
    unittest.main()
