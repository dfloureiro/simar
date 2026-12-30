import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import recolher as r

AGORA = datetime(2026, 12, 29, 12, 30, tzinfo=r.LISBOA)


def pagina(conteudo):
    return ('<div><img src="/wp-content/uploads/2023/11/interrupcoes-002.jpg" alt="x"></div>\n'
            f'<div style="padding-top: 50px;">{conteudo}</div>')


def corte(zona, fim, freguesia="Camarate"):
    return (f"Interrupção no abastecimento de água na freguesia de {freguesia} na zona de {zona}  "
            f"com previsão de conclusão no dia {fim}<br><br>")


def aviso(titulo, texto, data="2026-12-28T09:00:00"):
    return {"id": 1, "date": data, "link": "https://www.simar-louresodivelas.pt/x",
            "title": {"rendered": titulo}, "content": {"rendered": f"<p>{texto}</p>"}}


class Ativos(unittest.TestCase):
    def test_formatos_reais(self):
        cortes, por_ler = r.ler_ativos(pagina(
            "Interrupção no abastecimento de água na freguesia de Camarate na zona de Camarate. Dada a complexidade "
            "técnica da resolução, prevê-se a conclusão no dia 29-12-2026 às 16h<br><br>" + corte("Camarate", "29-12-2026 às 13h")))
        self.assertEqual([c["fim_previsto"][:16] for c in cortes], ["2026-12-29T16:00", "2026-12-29T13:00"])
        self.assertEqual([c["zonas"] for c in cortes], [["Camarate"]] * 2)
        self.assertEqual(por_ler, [])

    def test_vazio_nao_tem_cortes(self):
        self.assertEqual(r.ler_ativos(pagina("")), ([], []))

    def test_frase_real_sem_cortes(self):
        self.assertEqual(r.ler_ativos(pagina("Não existe ocorrência de interrupção no abastecimento de água")), ([], []))

    def test_texto_desconhecido_nao_desaparece(self):
        for texto in ("Falta de água em Unhos", "Sem água em Unhos por interrupção no abastecimento",
                      "Não há interrupção no abastecimento de água em Loures, exceto em Unhos"):
            self.assertEqual(r.ler_ativos(pagina(texto)), ([], [texto]))

    def test_pagina_mudada_da_erro(self):
        with self.assertRaises(r.FormatoDesconhecido):
            r.ler_ativos("<html>manutenção</html>")

    def test_odivelas(self):
        self.assertEqual(r.ler_ativos(pagina(corte("Serra da Luz", "29-12-2026 às 13h", "Pontinha")))[0][0]["zonas"], ["Pontinha"])


class Localidades(unittest.TestCase):
    def test_variantes(self):
        for texto, esperado in {
            "STº ANTÓNIO DOS CAVALEIROS": "Santo António dos Cavaleiros",
            "Sto. António dos Cavaleiros": "Santo António dos Cavaleiros",
            "URB.CASAL DO MONTE – SANTO ANTÓNIO DOS CAVALEIROS": "Santo António dos Cavaleiros",
            "S. JOÃO DA TALHA": "São João da Talha",
            "SANTA IRIA DE AZOIA": "Santa Iria de Azóia",
            "Urbanização da Portela": "Portela",
            "PÓVOA DE STO. ADRIÃO": "Póvoa de Santo Adrião",
            "Freguesia de Odivelas": "Odivelas",
        }.items():
            self.assertEqual(r.zonas_em(texto), [esperado], texto)

    def test_casos_que_enganavam(self):
        for texto, esperado in {
            "PORTELA DA AZÓIA: Rua Nova": ["Santa Iria de Azóia"],
            "MOSCAVIDE E PORTELA": ["Moscavide", "Portela"],
            "uma rotura na Rua Cidade de Braga (Bairro das Lameiras), em Frielas, Loures.": ["Frielas"],
            "RUA CIDADE DE BRAGA | FRIELAS": ["Frielas"],
            "Com um investimento da Câmara Municipal de Loures": [],
            "Guerreiros e Lousa": ["Loures", "Lousa"],
            "Murteira – Loures": ["Loures"],
            "Bairro da Sete Quintas, Odivelas": ["Odivelas"],
            "Loures, Ramada e Caneças": ["Loures", "Caneças", "Ramada"],
        }.items():
            self.assertEqual(r.zonas_em(texto), esperado, texto)

    def test_nomes_de_ruas_e_rodape_nao_contam(self):
        self.assertEqual(r.zonas_em("Rua Cidade de Loures, Avenida de Moscavide\nnos concelhos de Loures e Odivelas\nOs SIMAR de Loures e Odivelas"), [])


class Programados(unittest.TestCase):
    def ler(self, texto, publicado="2026-10-20T09:00:00"):
        return [(p["inicio"][:16], p["fim"][:16]) for p in r.periodos(texto, datetime.fromisoformat(publicado))]

    def test_periodos(self):
        self.assertEqual(self.ler("ENTRE AS 8H30 E AS 16H DE DIA 12 DE NOVEMBRO (5ª FEIRA)"), [("2026-11-12T08:30", "2026-11-12T16:00")])
        self.assertEqual(self.ler("Das 9h às 13h do dia 5 de novembro"), [("2026-11-05T09:00", "2026-11-05T13:00")])
        self.assertEqual(self.ler("ENTRE AS 8H E AS 24H DE DIA 22 DE OUTUBRO"), [("2026-10-22T08:00", "2026-10-23T00:00")])
        self.assertEqual(self.ler("das 10h do dia 3 de novembro, às 02h do dia 4 de novembro"), [("2026-11-03T10:00", "2026-11-04T02:00")])
        self.assertEqual(self.ler("ENTRE AS 10H E AS 20H DE DIA 14 DE DEZEMBRO E AS 10H E AS 15H DE DIA 15 DE DEZEMBRO"),
                         [("2026-12-14T10:00", "2026-12-14T20:00"), ("2026-12-15T10:00", "2026-12-15T15:00")])

    def test_da_uma(self):
        self.assertEqual(self.ler("DA 1H ÀS 6H DO DIA 24 DE JUNHO", "2026-06-23T09:00:00")[0][0][-5:], "01:00")

    def test_passagem_de_ano(self):
        self.assertEqual(self.ler("entre as 9h e as 12h de dia 4 de janeiro", "2026-12-29T09:00:00"), [("2027-01-04T09:00", "2027-01-04T12:00")])

    def test_escolha(self):
        titulo = "INTERRUPÇÃO NO ABASTECIMENTO DE ÁGUA – "
        futuro, passado = "Entre as 9h e as 12h de dia 4 de janeiro", "Entre as 9h e as 12h de dia 28 de dezembro"
        ler = lambda *a: r.ler_programados([aviso(*a)], AGORA)
        self.assertEqual(ler(titulo + "UNHOS", futuro)[0]["zonas"], ["Unhos"])
        self.assertEqual(ler(titulo + "UNHOS", passado), [])
        self.assertEqual(ler(titulo + "RAMADA", futuro)[0]["zonas"], ["Ramada"])
        self.assertEqual(ler(titulo + "BAIRRO NOVO", futuro)[0]["zonas"], [])  # desconhecido: mostra-se
        self.assertEqual(ler(titulo + "UNHOS", "Hoje, sem hora")[0]["periodos"], [])
        self.assertEqual(ler("CONCURSO PÚBLICO", futuro), [])


    def test_ruas(self):
        self.assertEqual(r.ruas_em("BAIRRO X – Rua da Graça, Rua Dr. Agostinho Neto e Praceta João Villaret (nº 2, 4).\n"
                                   "Avenida da República nº 10; Lote 32"),
                         ["Rua da Graça", "Rua Dr. Agostinho Neto", "Praceta João Villaret", "Avenida da República"])


class Lixo(unittest.TestCase):
    def ler(self, titulo, texto, publicado, agora=AGORA):
        return r.ler_gerais([aviso(titulo, texto, publicado)], agora, "lixo")

    def test_validade(self):
        natal = "NATAL E ANO NOVO – CONSTRANGIMENTOS NA RECOLHA DE RESÍDUOS"
        a = self.ler(natal, "nos dias 25 de dezembro e 1 de janeiro não haverá recolha", "2026-12-22T11:52:00")[0]
        self.assertEqual((a["motivo"], a["ultimo_dia"]), ("Natal e Ano Novo", "2027-01-01"))
        greve = "CONSTRANGIMENTOS NA RECOLHA DE RESÍDUOS URBANOS – POR MOTIVOS DE GREVE"
        self.assertEqual(self.ler(greve, "dias 27 e 28 de dezembro", "2026-12-26T10:00:00"), [])
        self.assertEqual(self.ler(greve, "dia 29 de dezembro", "2026-12-26T10:00:00")[0]["motivo"], "greve")
        self.assertIsNone(self.ler("AVISO – RECOLHA DE MONOS", "na próxima semana", "2026-12-26T10:00:00")[0]["ultimo_dia"])

    def test_ignora_campanhas(self):
        self.assertEqual(self.ler("NOVA RECOLHA DE RESÍDUOS ORGÂNICOS", "a partir de hoje", "2026-12-28T10:00:00"), [])


class Assuntos(unittest.TestCase):
    def test_titulos_reais(self):
        for titulo, esperado in {
            "INTERRUPÇÃO NO ABASTECIMENTO DE ÁGUA- FRIELAS": "agua",
            "CONSTRANGIMENTOS NO ABASTECIMENTO DE ÁGUA – ENCOSTA DO MOURIGO E PEDERNAIS ( FAMÕES)": "agua",
            "ROTURA NA REDE DE ABASTECIMENTO DE ÁGUA – RUA CIDADE DE BRAGA | FRIELAS": "agua",
            "Rotura – Interrupção no abastecimento de água": "agua",
            "ATUALIZAÇÃO – Reparação de Rotura – PRIOR VELHO.": "agua",
            "Novo Canal para Comunicação de Roturas na via pública": None,
            "Constrangimentos no restabelecimento da rede após ocorrência de rotura- FAMÕES": "agua",
            "Trabalhos de manutenção no Reservatório do Bairro do Casal da Silveira, Famões": "agua",
            "AVISO À POPULAÇÃO – LOURES CONSTRANGIMENTOS NA RECOLHA DE RESÍDUOS VOLUMOSOS “MONOS”": "lixo",
            "AVISO DE TEMPO SEVERO CONSTRANGIMENTOS NA RECOLHA DE RESÍDUOS URBANOS": "lixo",
            "Intervenção na Rede de Abastecimento de Água no âmbito de requalificação": "agua",
            "ENCERRAMENTO DE BALCÕES DE ATENDIMENTO": "outro",
            "Encerrados dias 23, 24 e 31 de dezembro": "outro",
            "Alerta à população para falsas análises de água": "outro",
            "Alerta de e-mails falsos com valores a pagar aos SIMAR de Loures e Odivelas": "outro",
            "TOLERÂNCIA DE PONTO": "outro",
            "ALERTA DE TEMPO SEVERO | DEPRESSÃO MARTA": "outro",
            "NOTA DE ESCLARECIMENTO À POPULAÇÃO – QUALIDADE DA ÁGUA NOS CONCELHOS DE LOURES E ODIVELAS": "outro",
            "TRÊS NOVAS VIATURAS REFORÇAM PIQUETE DE ÁGUA DOS SIMAR": None,
            "COMUNICAÇÃO DE ROTURAS DE ÁGUA NA VIA PÚBLICA": None,
            "SIMAR INVESTEM NA REDE DE ABASTECIMENTO DE ÁGUA COM INTERVENÇÃO QUE ATRAVESSA A LINHA DO NORTE": None,
            "SIMAR RECEBEM SELO DE QUALIDADE EXEMPLAR DA ÁGUA PARA CONSUMO HUMANO 2026": None,
            "PROCEDIMENTOS CONCURSAIS EM FASE DE CANDIDATURA": None,
        }.items():
            self.assertEqual(r.assunto(titulo), esperado, titulo)

    def test_rotura_sem_data(self):
        rotura = aviso("ROTURA NA REDE DE ABASTECIMENTO DE ÁGUA – FRIELAS", "A reparar.", "2026-12-28T09:00:00")
        lido = r.ler_programados([rotura], AGORA)[0]
        self.assertEqual((lido["corte"], lido["zonas"], lido["periodos"]), (False, ["Frielas"], []))
        self.assertEqual(r.ler_programados([dict(rotura, date="2026-12-24T09:00:00")], AGORA), [])


class Calendario(unittest.TestCase):
    def test_ficheiros(self):
        avisos = r.ler_programados([aviso("INTERRUPÇÃO NO ABASTECIMENTO DE ÁGUA – UNHOS", "Entre as 9h e as 12h de dia 4 de janeiro: " + "Rua Ção, " * 20)], AGORA)
        with tempfile.TemporaryDirectory() as pasta:
            nomes = r.gravar_calendarios(Path(pasta), avisos)
            ler = lambda escolha: (Path(pasta) / nomes[escolha]).read_bytes()
            self.assertEqual(len(set(nomes.values())), len(r.ZONAS) + len(r.UNIOES) + 3)
            for escolha, quantos in {"": 1, "c:Loures": 1, "Unhos": 1, "f:Camarate, Unhos e Apelação": 1,
                                    "c:Odivelas": 0, "Loures": 0, "f:Moscavide e Portela": 0}.items():
                self.assertEqual(ler(escolha).count(b"BEGIN:VEVENT"), quantos, escolha)
            self.assertIn(b"DTSTART:20270104T090000Z", ler("Unhos"))
            self.assertTrue(all(len(linha) <= 75 for linha in ler("Unhos").split(b"\r\n")))
            self.assertIn("SUMMARY:Corte de água: Unhos", ler("Unhos").decode("utf-8"))
            ingles = (Path(pasta) / "en" / nomes["Unhos"]).read_text("utf-8")
            self.assertIn("X-WR-CALNAME:Water outages: Unhos", ingles)
            self.assertIn("SUMMARY:Planned water outage: Unhos", ingles)
            self.assertIn("DTSTART:20270104T090000Z", ingles)
            self.assertEqual({f.name for f in (Path(pasta) / "en").iterdir()}, set(nomes.values()))


class Recolha(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.site = Path(self.pasta.name)

    def correr(self, conteudo, minuto, avisos="[]"):
        def obter(url):
            valor = conteudo if url == r.URL_ATIVOS else avisos
            if isinstance(valor, Exception):
                raise valor
            return valor
        return r.recolher(self.site, obter, AGORA.replace(minute=minuto))

    def historico(self):
        return json.loads((self.site / "historico.json").read_text("utf-8"))

    def test_ciclo_de_vida(self):
        self.correr(pagina(corte("A", "29-12-2026 às 13h") + corte("A", "29-12-2026 às 16h")), 0)
        d = self.correr(pagina(corte("A", "29-12-2026 às 18h") + corte("A", "29-12-2026 às 13h")), 15)
        self.assertEqual([len(x["previsoes"]) for x in self.historico()], [1, 2])
        self.assertTrue(all(c["visto_primeiro"].startswith("2026-12-29T12:00") for c in d["ativos"]["cortes"]))
        self.correr(pagina(""), 30)
        self.assertTrue(all(x["desapareceu"].startswith("2026-12-29T12:30") for x in self.historico()))
        self.assertTrue(all(x["visto_ultimo"].startswith("2026-12-29T12:15") for x in self.historico()))
        self.correr(pagina(corte("A", "29-12-2026 às 20h")), 45)
        self.assertEqual(len(self.historico()), 3)

    def test_falha_nao_fecha_cortes_nem_avanca_a_hora(self):
        self.correr(pagina(corte("A", "29-12-2026 às 13h")), 0)
        for mau in (OSError("sem rede"), "<html>outra coisa</html>"):
            d = self.correr(mau, 15)
            self.assertEqual(len(d["ativos"]["cortes"]), 1)
            self.assertTrue(d["ativos"]["verificado"].startswith("2026-12-29T12:00"))
            self.assertIsNotNone(d["ativos"]["erro"])
            self.assertIsNone(self.historico()[0]["desapareceu"])

    # ---- Histórico dos programados ----
    TITULO = "INTERRUPÇÃO NO ABASTECIMENTO DE ÁGUA – "

    def programados(self):
        return json.loads((self.site / "programados.json").read_text("utf-8"))

    def recolher_avisos(self, *avisos, agora=AGORA):
        return r.recolher(self.site, lambda url: pagina("") if url == r.URL_ATIVOS else json.dumps(avisos), agora)

    def test_programado_antes_durante_e_depois(self):
        a = aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 4 de janeiro. Rua Nova, Rua Velha")
        for dia, hora, na_pagina in ((2, 10, 1), (4, 10, 1), (4, 13, 0), (20, 10, 0)):
            d = self.recolher_avisos(a, agora=datetime(2027, 1, dia, hora, tzinfo=r.LISBOA))
            self.assertEqual(len(d["programados"]["avisos"]), na_pagina, (dia, hora))
            self.assertEqual(len(self.programados()), 1)
        guardado = self.programados()[0]
        self.assertEqual(set(guardado), {"id", "corte", "titulo", "link", "publicado", "modificado", "zonas", "ruas", "horarios", "periodos", "concluido", "prolongado", "aberto_ate"})
        self.assertEqual((guardado["zonas"], guardado["ruas"]), (["Unhos"], ["Rua Nova", "Rua Velha"]))

    def test_programado_ja_acabado_na_primeira_vez(self):
        self.recolher_avisos(aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 3 de dezembro", "2026-12-01T09:00:00"))
        self.assertEqual(self.programados()[0]["periodos"][0]["inicio"][:16], "2026-12-03T09:00")

    def test_programado_alterado_nao_duplica(self):
        self.recolher_avisos(aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 4 de janeiro"))
        self.recolher_avisos(aviso(self.TITULO + "UNHOS", "Entre as 9h e as 18h de dia 5 de janeiro"))
        self.assertEqual([p["periodos"][0]["fim"][:16] for p in self.programados()], ["2027-01-05T18:00"])
        # A atualização já não diz a data: fica a que se sabia, mas passa a concluído.
        self.recolher_avisos(aviso(self.TITULO + "UNHOS", "Abastecimento totalmente restabelecido."))
        self.assertEqual([(p["periodos"][0]["fim"][:16], p["concluido"]) for p in self.programados()], [("2027-01-05T18:00", True)])

    def test_programado_que_sai_da_lista_fica_e_ordem(self):
        tarde = dict(aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 9 de janeiro"), id=1)
        cedo = dict(aviso(self.TITULO + "BUCELAS", "Entre as 9h e as 12h de dia 4 de janeiro"), id=2)
        self.recolher_avisos(tarde)
        self.recolher_avisos(cedo)
        self.assertEqual([p["id"] for p in self.programados()], [2, 1])

    def test_programado_sem_periodo_nao_se_guarda(self):
        self.recolher_avisos(aviso(self.TITULO + "UNHOS", "Hoje, sem hora"), aviso("CONCURSO PÚBLICO", "Entre as 9h e as 12h de dia 4 de janeiro"))
        self.assertFalse((self.site / "programados.json").exists())

    def test_programados_com_falha_ou_sem_mudancas_ficam_intactos(self):
        a = aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 4 de janeiro")
        self.recolher_avisos(a)
        ficheiro = self.site / "programados.json"
        antes, marca = ficheiro.read_bytes(), ficheiro.stat().st_mtime_ns
        self.recolher_avisos(a, agora=AGORA.replace(minute=45))
        for mau in (OSError("sem rede"), "<html>erro</html>"):
            d = self.correr(pagina(""), 50, mau)
            self.assertIsNotNone(d["programados"]["erro"])
        self.assertEqual((ficheiro.read_bytes(), ficheiro.stat().st_mtime_ns), (antes, marca))

    def test_programados_separados_das_avarias(self):
        self.recolher_avisos(aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 4 de janeiro"))
        self.assertEqual(self.historico(), [])

    def test_historico_que_so_ficou_no_site(self):
        self.correr(pagina(corte("A", "29-12-2026 às 13h")), 0)
        guardado = self.historico()  # é isto que está no git
        # Esta recolha é publicada, mas o envio para o git falha: A muda de previsão e B começa e acaba.
        self.correr(pagina(corte("A", "29-12-2026 às 15h") + corte("B", "29-12-2026 às 13h")), 15)
        self.correr(pagina(corte("A", "29-12-2026 às 15h")), 30)
        publicado = self.historico()
        guardado[0]["zonas"] = ["Unhos"]  # correção feita à mão no repositório
        juntos = r.juntar_historico(guardado, publicado)
        self.assertEqual([(x["zona"], len(x["previsoes"]), bool(x["desapareceu"])) for x in juntos], [("A", 2, False), ("B", 1, True)])
        self.assertEqual(juntos[0]["zonas"], ["Unhos"])
        # Uma cópia antiga ou diferente não estraga o que está guardado.
        self.assertEqual(r.juntar_historico(publicado, guardado), publicado)
        self.assertEqual(r.juntar_historico(publicado, []), publicado)
        self.assertEqual(r.juntar_historico(publicado, [dict(publicado[0], zona="Z")]), publicado)

    def test_juntar_ficheiros_publicados(self):
        a = dict(aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 9 de janeiro"), id=1)
        self.recolher_avisos(a)
        um = self.programados()
        with tempfile.TemporaryDirectory() as pasta:
            pasta = Path(pasta)
            r.juntar_publicados(pasta, self.site)  # sem ficheiros
            (pasta / "historico.json").write_text("<html>404</html>")
            (pasta / "programados.json").write_text(json.dumps([dict(um[0], titulo="antigo"), dict(um[0], id=2)]))
            r.juntar_publicados(pasta, self.site)
        self.assertEqual([(p["id"], p["titulo"]) for p in self.programados()], [(1, um[0]["titulo"]), (2, um[0]["titulo"])])
        self.assertEqual(self.historico(), [])

    def test_juntar_escolhe_a_versao_mais_recente(self):
        texto = "Entre as 9h e as {}h de dia 9 de janeiro"
        def versao(fim, modificado):
            return r.atualizar_programados([], [dict(aviso(self.TITULO + "UNHOS", texto.format(fim)), modified=modificado)])
        antiga, nova = versao(12, "2027-01-02T10:00:00"), versao(18, "2027-01-03T10:00:00")
        for guardado, publicado, fim in ((antiga, nova, "18:00"), (nova, antiga, "18:00")):
            r.gravar(self.site / "programados.json", guardado)
            with tempfile.TemporaryDirectory() as pasta:
                r.gravar(Path(pasta) / "programados.json", publicado)
                r.juntar_publicados(Path(pasta), self.site)
            self.assertEqual([p["periodos"][0]["fim"][11:16] for p in self.programados()], [fim])

    def test_dados_publicados_invalidos_sao_ignorados(self):
        self.correr(pagina(""), 0)
        bons = (self.site / "dados.json").read_bytes()
        with tempfile.TemporaryDirectory() as pasta:
            for mau in ("<html>200 mas não é JSON</html>", "[]", "{}", '{"ativos": {}, "programados": {}}', '{"ativos": null}'):
                (Path(pasta) / "dados.json").write_text(mau, "utf-8")
                r.juntar_publicados(Path(pasta), self.site)
                self.assertEqual((self.site / "dados.json").read_bytes(), bons, mau)

    def test_validar_antes_de_publicar(self):
        self.assertEqual(r.problemas(self.site), ["falta o dados.json"])
        self.correr(pagina(corte("A", "29-12-2026 às 13h")), 0)
        self.assertEqual(r.problemas(self.site), [])
        (self.site / "calendario" / "en" / "unhos.ics").unlink()
        self.assertEqual(r.problemas(self.site), ["faltam calendários"])
        self.correr(pagina(""), 15)
        for ficheiro, mau in (("historico", "{"), ("historico", '[{"zona": "A"}]'), ("programados", "[1]"), ("dados", "[]")):
            caminho = self.site / f"{ficheiro}.json"
            antes = caminho.read_text("utf-8") if caminho.exists() else "[]"
            caminho.write_text(mau, "utf-8")
            self.assertEqual(len(r.problemas(self.site)), 1, (ficheiro, mau))
            caminho.write_text(antes, "utf-8")
        self.assertEqual(r.problemas(self.site), [])

    def test_validar_os_campos_da_pagina(self):
        d = self.correr(pagina(corte("A", "29-12-2026 às 13h")), 0)
        self.assertTrue(r.dados_validos(d))
        for fonte, campo in (("ativos", "por_ler"), ("ativos", "cortes"), ("programados", "avisos"), ("programados", "erro")):
            mau = json.loads(json.dumps(d))
            del mau[fonte][campo]
            self.assertFalse(r.dados_validos(mau), campo)
        for campo in ("zonas", "fim_previsto", "visto_primeiro"):
            mau = json.loads(json.dumps(d))
            del mau["ativos"]["cortes"][0][campo]
            self.assertFalse(r.dados_validos(mau), campo)
        mau = json.loads(json.dumps(d))
        mau["ativos"]["cortes"][0]["fim_previsto"] = "amanhã"
        self.assertFalse(r.dados_validos(mau))
        d["ativos"]["cortes"][0]["fim_previsto"] = None  # os SIMAR nem sempre dizem quando acaba
        self.assertTrue(r.dados_validos(d))

    def test_ruas(self):
        for texto, ruas in (
                ("Avª. Luís de Camões nº60 (LT91)", ["Avenida Luís de Camões"]),
                ("Rua Vieira da Silva do nº23 ao nº53.", ["Rua Vieira da Silva"]),
                ("Rua da República nºs pares de 28 a 98 e nºs ímpares de 55 a 93", ["Rua da República"]),
                ("Al. do Porto Pinheiro, Bc. do Leal, Tv. da Prezinha", ["Alameda do Porto Pinheiro", "Beco do Leal", "Travessa da Prezinha"]),
                ("Rua de\nSão Mateus , Rua Nova", ["Rua de São Mateus", "Rua Nova"]),
                ("Praceta\nEtelvino Fernandes", ["Praceta Etelvino Fernandes"]),
                ("Beco do Cuco Rua Catarina Eufémia", ["Beco do Cuco", "Rua Catarina Eufémia"]),
                ("Rua Olivença e Bairro do Contador", ["Rua Olivença"]),
                ("Rua Particular à Rua das Giestas", ["Rua Particular à Rua das Giestas"]),
                ("Travessa da Rua Nova", ["Travessa da Rua Nova"]),
                ("Rua A, Rua E e Rua 1", ["Rua A", "Rua E", "Rua 1"]),
                ("Rua Portas do Sol, Estrada Nacional 115, Rua 25 de Abril LT3", ["Rua Portas do Sol", "Estrada Nacional 115", "Rua 25 de Abril"]),
                ("Rua de São Tomé e Príncipe", ["Rua de São Tomé e Príncipe"])):
            self.assertEqual(r.ruas_em(texto), ruas, texto)

    def test_conclusao(self):
        for texto, concluido in (
                ("Informamos que a intervenção na rede de abastecimento de água está concluída e o abastecimento de água normalizado.", True),
                ("Os trabalhos estão concluídos e o abastecimento de água totalmente restabelecido.", True),
                ("O abastecimento de água encontra-se, neste momento, normalizado.\nAgradecemos a compreensão.", True),
                ("O abastecimento de água encontra-se, neste momento, normalizado.\nNo entanto, nas zonas altas pode haver falhas.", False),
                ("Prevê-se que o abastecimento de água esteja normalizado pelas 17h.", False),
                ("O abastecimento de água será restabelecido às 18h.", False),
                ("O abastecimento de água ainda não está normalizado.", False),
                ("Quando os trabalhos estão concluídos, a água pode vir turva.", False),
                ("A intervenção será concluída no dia 14 de abril.", False)):
            self.assertEqual(r.esta_concluido(texto), concluido, texto)

    def test_titulo_e_texto_com_horas_diferentes(self):
        publicado = datetime(2026, 4, 10, tzinfo=r.LISBOA)

        def ler(titulo, texto):
            lidos, diferentes = r.periodos_do_aviso(titulo, texto, publicado)
            return [(p["inicio"][8:13], p["fim"][8:13]) for p in lidos], diferentes
        self.assertEqual(ler("Entre as 9h e as 24h de dia 14 de abril", "ENTRE AS 8H E AS 24H, NO DIA 14 DE ABRIL"), ([("14T08", "15T00")], True))
        self.assertEqual(ler("Entre as 8h e as 24h de dia 14 de abril", "ENTRE AS 8H E AS 24H, NO DIA 14 DE ABRIL"), ([("14T08", "15T00")], False))
        self.assertEqual(ler("Entre as 9h e as 17h de dia 14 de abril", "Vai faltar a água."), ([("14T09", "14T17")], False))
        # O título resume os dois períodos do texto: valem os do texto.
        self.assertEqual(ler("Entre as 8h e as 18h de dia 14 de abril", "14 DE ABRIL, ENTRE AS 8H E AS 13H: Rua A\n14 DE ABRIL, ENTRE AS 13H E AS 18H: Rua B"),
                         ([("14T08", "14T13"), ("14T13", "14T18")], False))

    def test_atualizacoes(self):
        aviso = {"id": 1, "date": "2026-03-06T10:00:00", "modified": "2026-03-11T09:00:00", "link": "x",
                 "title": {"rendered": "ATUALIZAÇÃO – Interrupção no Abastecimento de Água – Odivelas"}}
        original = "O ABASTECIMENTO SERÁ INTERROMPIDO ENTRE AS 8H E AS 24H, NO DIA 10 DE MARÇO.<br>Rua A"

        def ler(nova, **mudancas):
            a = r.ler_aviso_agua(dict(aviso, content={"rendered": (nova + "<br>***<br>" if nova else "") + original}, **mudancas))
            return a["periodos"][-1]["fim"][8:16], a["prolongado"], (a["aberto_ate"] or "")[8:16], a["concluido"]
        noite = "Dada a complexidade da obra, a intervenção prolongou-se durante a noite, estando prevista a conclusão durante esta manhã."
        self.assertEqual(ler(""), ("11T00:00", False, "", False))
        self.assertEqual(ler(noite), ("11T00:00", True, "12T09:00", False))
        self.assertEqual(ler(noite, modified="2026-05-01T09:00:00"), ("11T00:00", True, "12T00:00", False))  # correção muito depois
        self.assertEqual(ler("O horário previsto para normalização do abastecimento de água é pelas 3h30."), ("11T03:30", True, "", False))
        self.assertEqual(ler("Prevê-se a conclusão pelas 22h."), ("11T00:00", False, "", False))  # mais cedo: fica a hora anunciada
        self.assertEqual(ler("O corte será entre as 8h e as 20h do dia 10 de março."), ("10T20:00", False, "", False))
        self.assertEqual(ler("O abastecimento de água está normalizado."), ("11T00:00", False, "", True))
        self.assertEqual(ler(noite, modified="2026-03-07T09:00:00"), ("11T00:00", False, "", False))  # o corte ainda não começou

    def test_atualizacao_sem_separador_mostra_se_inteira(self):
        texto = "ATUALIZAÇÃO\nPrevê-se a normalização pelas 17h.\nA água não deve ser bebida.\nEntre as 9h e as 14h do dia 10 de março"
        a = r.ler_aviso_agua({"id": 1, "date": "2026-03-09T10:00:00", "modified": "2026-03-10T12:00:00", "link": "x",
                              "title": {"rendered": "Interrupção no Abastecimento de Água – Odivelas"}, "content": {"rendered": texto.replace("\n", "<br>")}})
        self.assertEqual(a["atualizacao"], texto)
        self.assertEqual((a["periodos"][0]["fim"][11:16], a["prolongado"]), ("17:00", True))

    def test_consumo(self):
        for nova, texto, frases, rede in (
                (None, "O abastecimento de água foi restabelecido. A água permanece imprópria para consumo humano.", "A água permanece imprópria para consumo humano.", True),
                (None, "Não beba água da torneira. Deve ferver a água antes de beber.", "Não beba água da torneira. Deve ferver a água antes de beber.", True),
                (None, "Há dois autotanques no Largo. Alertamos que esta água não pode ser utilizada para consumo humano.",
                 "Alertamos que esta água não pode ser utilizada para consumo humano.", False),
                (None, "Há dois autotanques no Largo. A água da torneira não deve ser utilizada para consumo.", "A água da torneira não deve ser utilizada para consumo.", True),
                (None, "Pedimos que não consumam a água.", "Pedimos que não consumam a água.", True),
                (None, "Os consumidores não precisam de fazer nada.", None, False),
                ("A água já pode ser consumida.", "A água já pode ser consumida.\n***\nA água é imprópria para consumo.", None, False),
                *((nova, nova + "\n***\nA água é imprópria para consumo.", nova + " A água é imprópria para consumo.", True) for nova in (
                    "A restrição ao consumo de água ainda não foi levantada.",)),
                *((nova, nova + "\n***\nA água é imprópria para consumo.", "A água é imprópria para consumo.", True) for nova in (
                    "A restrição ao consumo será levantada amanhã.",
                    "A restrição ao consumo foi levantada, exceto em Unhos.",
                    "A água volta a ser distribuída às 18h.")),
                ("A restrição ao consumo foi levantada. Em Unhos, a água continua imprópria.",
                 "A restrição ao consumo foi levantada. Em Unhos, a água continua imprópria.\n***\nObras", "Em Unhos, a água continua imprópria.", True),
                (None, "A água já não é própria para consumo.", "A água já não é própria para consumo.", True),
                *((nova, nova + "\n***\nObras na rede.", nova, True) for nova in (
                    "A água voltou a estar imprópria para consumo.", "Voltou a ser proibido o consumo da água.")),
                ("A água voltou a ser própria para consumo.", "A água voltou a ser própria para consumo.\n***\nA água é imprópria para consumo.", None, False),
                ("Já não é necessário ferver a água.", "Já não é necessário ferver a água.\n***\nDeve ferver a água.", None, False),
                ("A restrição ao consumo foi levantada.", "A restrição ao consumo foi levantada.\n***\nA água é imprópria para consumo.", None, False),
                (None, "Não há restrições ao consumo de água.", None, False),
                (None, "Haverá água para consumo humano no Largo.", None, False)):
            self.assertEqual(r.ler_consumo(nova, texto), (frases, rede), texto)
        self.assertEqual(r.assunto("ÁGUA IMPRÓPRIA PARA CONSUMO – UNHOS"), "agua")

    def test_restricao_ao_consumo_sobrevive_ao_corte(self):
        def avisos(frase):
            return [{"id": 1, "date": "2026-03-09T10:00:00", "modified": "2026-03-10T15:00:00", "link": "x",
                     "title": {"rendered": "Interrupção no Abastecimento de Água – Odivelas – entre as 9h e as 14h do dia 10 de março"},
                     "content": {"rendered": "O abastecimento de água foi restabelecido. " + frase}}]
        def lidos(frase, dia):
            return r.ler_programados(avisos(frase), datetime(2026, 3, dia, 16, tzinfo=r.LISBOA))
        restricao = "A água permanece imprópria para consumo humano."
        self.assertEqual([len(lidos(restricao, dia)) for dia in (10, 16, 28)], [1, 1, 1])  # não desaparece sozinha
        self.assertEqual(lidos(restricao, 28)[0]["restricao_ate"][:10], "2026-03-17")
        self.assertTrue(lidos(restricao, 11)[0]["concluido"])
        self.assertEqual(lidos("Agradecemos a compreensão.", 11), [])

    def test_restricao_com_titulo_generico(self):
        def ler(titulo, texto):
            aviso = {"id": 1, "date": "2026-03-09T10:00:00", "modified": "2026-03-09T10:00:00", "link": "x",
                     "title": {"rendered": titulo}, "content": {"rendered": texto}}
            agora = datetime(2026, 3, 9, 12, tzinfo=r.LISBOA)
            return len(r.ler_programados([aviso], agora)), len(r.ler_gerais([aviso], agora, "outro"))
        restricao = "Em Unhos, a água da torneira não deve ser utilizada para consumo humano."
        self.assertEqual(ler("AVISO À POPULAÇÃO", restricao), (1, 0))
        self.assertEqual(ler("Comunicado", restricao), (1, 0))
        self.assertEqual(ler("AVISO À POPULAÇÃO", "O balcão fecha às 12h."), (0, 1))
        self.assertEqual(ler("AVISO À POPULAÇÃO", "O risco é só no consumo de água não tratada, como a dos poços."), (0, 1))
        self.assertEqual(ler("Natal sustentável", "Devemos evitar consumir em excesso."), (0, 0))

    def test_aviso_prolongado_continua_na_lista(self):
        aviso = {"id": 1, "date": "2026-03-06T10:00:00", "modified": "2026-03-11T09:00:00", "link": "x",
                 "title": {"rendered": "ATUALIZAÇÃO – Interrupção no Abastecimento de Água – Odivelas"},
                 "content": {"rendered": "A intervenção prolongou-se.<br>***<br>ENTRE AS 8H E AS 24H, NO DIA 10 DE MARÇO"}}
        for dia, hora, quantos in ((11, 10, 1), (12, 8, 1), (12, 10, 0)):
            self.assertEqual(len(r.ler_programados([aviso], datetime(2026, 3, dia, hora, tzinfo=r.LISBOA))), quantos)

    def test_locais_das_ruas(self):
        zonas = ["Odivelas", "Olival Basto", "Póvoa de Santo Adrião"]
        texto = ("Obras na Rua Z.\nFREGUESIAS: ODIVELAS; PÓVOA DE SANTO ADRIÃO E OLIVAL BASTO\nZONAS ABRANGIDAS NA FREGUESIA DE ODIVELAS:\n"
                 "Odivelas: Rua A, Rua B.\nUrbanização da Codivel: Rua C.\nZONAS ABRANGIDAS NA FREGUESIA DE PÓVOA DE SANTO ADRIÃO E OLIVAL BASTO:\n"
                 "Olival Basto: Rua D, Rua B.\nPóvoa de Santo Adrião: Rua Júlio Borba, Rua Z.\nBAIRRO NOVO: Rua E")
        self.assertEqual(r.locais_das_ruas(texto, zonas), {
            "Rua A": ["Odivelas"], "Rua B": ["Odivelas", "Olival Basto"], "Rua C": ["Odivelas"], "Rua D": ["Olival Basto"],
            "Rua Júlio Borba": ["Póvoa de Santo Adrião"], "Rua E": ["Olival Basto", "Póvoa de Santo Adrião"]})
        # Sem cabeçalho próprio na linha, um bairro a seguir não é necessariamente da localidade anterior.
        self.assertEqual(r.locais_das_ruas("SACAVÉM: Rua A\nBAIRRO NOVO: Rua B", ["Sacavém", "Unhos"]), {"Rua A": ["Sacavém"]})
        self.assertEqual(r.locais_das_ruas(texto, ["Odivelas"]), {})

    def test_validar_horarios_e_locais(self):
        base = {"ruas": ["Rua A"], "periodos": [{}, {}]}
        for extra, bom in (({}, True), ({"horarios": {"Rua A": [0, 1]}, "locais": {"Rua A": ["Unhos"]}}, True),
                           ({"horarios": {"Rua A": [2]}}, False), ({"horarios": {"Rua A": [-1]}}, False), ({"horarios": {"Rua A": ["0"]}}, False),
                           ({"horarios": {"Rua A": []}}, False), ({"horarios": {"Rua B": [0]}}, False), ({"horarios": []}, False),
                           ({"locais": {"Rua A": "Unhos"}}, False)):
            self.assertEqual(r.aviso_coerente(dict(base, **extra)), bom, extra)

    def test_horarios_das_ruas(self):
        publicado = datetime(2026, 4, 20, tzinfo=r.LISBOA)

        def horarios(texto):
            return r.horarios_das_ruas(texto, publicado, r.periodos(texto, publicado))
        manha, tarde = "29 DE ABRIL, ENTRE AS 8H E AS 13H", "29 DE ABRIL, ENTRE AS 13H E AS 18H"
        self.assertEqual(horarios(f"Obras na Rua C.\n{manha}: Rua A.\n{tarde}:\nRua B\nRua A"), {"Rua A": [0, 1], "Rua B": [1]})
        self.assertEqual(horarios(f"{manha}: Rua A."), {})  # um só horário vale para todas
        # As ruas antes do horário: não se adivinha.
        self.assertEqual(horarios(f"Rua A\n{manha}\nRua B\n{tarde}"), {})

    def test_zonas_abrangidas_valem_mais_do_que_a_freguesia(self):
        uniao = "FREGUESIA: SANTO ANTÓNIO DOS CAVALEIROS E FRIELAS\n"
        self.assertEqual(r.zonas_do_aviso("Interrupção", uniao + "ZONAS ABRANGIDAS EM FRIELAS:\nRua A"), ["Frielas"])
        self.assertEqual(r.zonas_do_aviso("Interrupção", uniao + "ZONAS ABRANGIDAS: Rua A"), ["Frielas", "Santo António dos Cavaleiros"])

    def test_alerta_de_avisos_por_interpretar(self):
        def alerta(dia, hora, texto="Formato novo"):
            d = r.recolher(self.site, lambda url: pagina(texto) if url == r.URL_ATIVOS else "[]", datetime(2026, 12, dia, hora, 0, tzinfo=r.LISBOA))
            return bool(d["ativos"].get("alertar"))
        self.assertEqual([alerta(1, 8), alerta(1, 9), alerta(1, 10), alerta(1, 20), alerta(2, 9), alerta(2, 10)],
                         [False, True, False, False, True, False])
        self.assertFalse(alerta(2, 11, ""))      # resolvido
        self.assertFalse(alerta(2, 12))          # volta a contar do zero
        self.assertTrue(alerta(2, 13))

    def test_mudancas_de_previsao(self):
        for hora, minuto in ((13, 0), (13, 15), (15, 30), (16, 45)):
            d = self.correr(pagina(corte("A", f"29-12-2026 às {hora}h")), minuto)
        registo = self.historico()[0]
        self.assertEqual([p[11:16] for p in registo["previsoes"]], ["13:00", "15:00", "16:00"])
        self.assertEqual([p[11:16] for p in registo["previsoes_em"]], ["12:00", "12:30", "12:45"])
        self.assertEqual(d["ativos"]["cortes"][0]["previsoes"], registo["previsoes"])

    def test_mudanca_num_registo_antigo(self):
        self.correr(pagina(corte("A", "29-12-2026 às 13h")), 0)
        antigo = self.historico()
        antigo[0]["previsoes"].append("2026-12-29T14:00:00+00:00")
        del antigo[0]["previsoes_em"]
        (self.site / "historico.json").write_text(json.dumps(antigo))
        self.correr(pagina(corte("A", "29-12-2026 às 15h")), 30)
        self.assertEqual([p and p[11:16] for p in self.historico()[0]["previsoes_em"]], ["12:00", None, "12:30"])

    def test_leitura_incompleta_nao_fecha_avarias(self):
        self.correr(pagina(corte("A", "29-12-2026 às 13h") + corte("B", "29-12-2026 às 13h")), 0)
        # O aviso da zona B muda de formato: não se sabe se acabou.
        self.correr(pagina(corte("A", "29-12-2026 às 13h") + "Continua sem água a zona B"), 15)
        self.correr(pagina(corte("A", "29-12-2026 às 13h") + "Continua sem água a zona B"), 30)
        a, b = self.historico()
        self.assertEqual((a["desapareceu"], b["desapareceu"]), (None, None))
        self.assertNotIn("visto_ultimo", a)
        self.assertTrue(b["visto_ultimo"].startswith("2026-12-29T12:00"))
        # Quando volta a ler-se tudo e B não está, fecha com a última hora em que foi mesmo visto.
        self.correr(pagina(corte("A", "29-12-2026 às 13h")), 45)
        b = self.historico()[1]
        self.assertTrue(b["desapareceu"].startswith("2026-12-29T12:45"))
        self.assertTrue(b["visto_ultimo"].startswith("2026-12-29T12:00"))

    def test_avaria_que_volta_a_ler_se(self):
        self.correr(pagina(corte("B", "29-12-2026 às 13h")), 0)
        self.correr(pagina("Continua sem água a zona B"), 15)
        self.correr(pagina(corte("B", "29-12-2026 às 13h")), 30)
        self.assertEqual(len(self.historico()), 1)
        self.assertNotIn("visto_ultimo", self.historico()[0])

    def test_calendarios_sobrevivem_a_uma_falha(self):
        a = aviso(self.TITULO + "UNHOS", "Entre as 9h e as 12h de dia 4 de janeiro")
        self.recolher_avisos(a)
        for ficheiro in (self.site / "calendario").rglob("*.ics"):
            ficheiro.unlink()  # no GitHub, cada recolha começa sem eles
        d = self.correr(pagina(""), 30, OSError("sem rede"))
        for pasta in ("", "en/"):
            self.assertIn("BEGIN:VEVENT", (self.site / "calendario" / (pasta + d["calendarios"]["Unhos"])).read_text("utf-8"))

    def test_fontes_paradas(self):
        d = self.correr(pagina(""), 0)
        self.assertEqual(r.fontes_paradas(d, AGORA.replace(minute=50)), [])
        self.assertEqual(r.fontes_paradas(d, AGORA.replace(hour=14)), ["ativos", "programados"])
        self.assertEqual(r.fontes_paradas({}, AGORA), ["ativos", "programados"])

    def test_fontes_independentes(self):
        d = self.correr(pagina(""), 0, OSError("falhou"))
        self.assertIsNone(d["ativos"]["erro"])
        self.assertIsNone(d["programados"]["verificado"])


if __name__ == "__main__":
    unittest.main()
