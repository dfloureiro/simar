"""Avisos reais dos SIMAR, com o que se deve ler em cada um.

Quando aparecer um formato novo, junte o aviso a exemplos/avisos.json (como vem da API) com o resultado certo,
confirmado a ler o aviso. Se uma mudança no leitor alterar algum destes, veja primeiro se o erro não é dela.
"""
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import recolher as r

EXEMPLOS = Path(__file__).resolve().parent / "exemplos"


class AvisosReais(unittest.TestCase):
    def test_avisos(self):
        for exemplo in json.loads((EXEMPLOS / "avisos.json").read_text("utf-8")):
            aviso, esperado = exemplo["aviso"], exemplo["esperado"]
            with self.subTest(aviso=aviso["id"], titulo=aviso["title"]["rendered"]):
                self.assertEqual(r.assunto(r.texto_de(aviso["title"]["rendered"])), esperado["assunto"])
                if esperado["assunto"] == "agua":
                    lido = r.ler_aviso_agua(aviso)
                    lido.update(assunto="agua", periodos=[[p["inicio"], p["fim"]] for p in lido["periodos"]],
                                quantas_ruas=len(lido["ruas"]), primeira_rua=(lido["ruas"] or [None])[0])
                else:
                    publicado = datetime.fromisoformat(aviso["date"]).replace(tzinfo=r.LISBOA)
                    lido = dict(r.ler_gerais([aviso], publicado, esperado["assunto"])[0], assunto=esperado["assunto"])
                self.assertEqual({campo: lido[campo] for campo in esperado}, esperado)

    def test_titulos(self):
        for titulo, esperado in json.loads((EXEMPLOS / "titulos.json").read_text("utf-8")):
            with self.subTest(titulo=titulo):
                self.assertEqual(r.assunto(titulo), esperado)


if __name__ == "__main__":
    unittest.main()
