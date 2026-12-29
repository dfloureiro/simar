import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

PAGINA = (Path(__file__).resolve().parent.parent / "site" / "index.html").read_text("utf-8")
SEM_TRADUCAO = {"SIMAR", "WhatsApp", "English", "EN", "Português", "PT", "Língua / Language", "OpenStreetMap", ".", "219 848 500", "933 030 301", "800 100 250"}


class Textos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.textos, self.dentro, self.saltar = set(), False, 0

    def handle_starttag(self, tag, atributos):
        atributos = dict(atributos)
        if atributos.get("class") == "pagina":
            self.dentro = True
        if tag == "script":
            self.saltar += 1
        if self.dentro:
            self.textos |= {atributos[a] for a in ("placeholder", "aria-label") if atributos.get(a)}

    def handle_endtag(self, tag):
        if tag == "script":
            self.saltar -= 1

    def handle_data(self, dados):
        if self.dentro and not self.saltar and dados.strip():
            self.textos.add(dados.strip())


class Traducao(unittest.TestCase):
    def setUp(self):
        self.en = json.loads("{" + re.search(r"var EN = \{(.*?)\n  \};", PAGINA, re.S)[1] + "}")

    def test_tudo_traduzido(self):
        leitor = Textos()
        leitor.feed(PAGINA)
        no_codigo = {json.loads(f'"{x}"') for x in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', PAGINA)}
        self.assertGreater(len(no_codigo), 50)
        self.assertEqual((leitor.textos | no_codigo) - set(self.en) - SEM_TRADUCAO, set())

    def test_motivos_do_lixo(self):
        self.assertLessEqual({"greve", "mau tempo", "Natal e Ano Novo"}, set(self.en))

    def test_mesmos_valores(self):
        for pt, en in self.en.items():
            self.assertEqual(sorted(re.findall(r"\{\d\}", pt)), sorted(re.findall(r"\{\d\}", en)), pt)


if __name__ == "__main__":
    unittest.main()
