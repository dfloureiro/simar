"""Abre a página num Chrome a sério, com dados inventados, e confirma o que ela mostra.

    python3 -m unittest discover testes_browser

Precisa do Google Chrome (ou do Chromium). Todos os cenários correm numa só abertura do browser.
"""
import functools
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

SITE = Path(__file__).resolve().parent.parent / "site"
LISBOA = ZoneInfo("Europe/Lisbon")
LINK = "https://www.simar-louresodivelas.pt/index.php/arquivo/1"
CHROME = next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"))),
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def daqui_a(horas):
    return (datetime.now(timezone.utc) + timedelta(hours=horas)).isoformat(timespec="seconds")


def avaria(zona, fim=3, **outros):
    return {"freguesia": zona, "zona": zona, "zonas": [zona], "texto": "x", "visto_primeiro": daqui_a(-1),
            "fim_previsto": fim and daqui_a(fim), **outros}


def aviso(numero, zonas, inicio, fim, corte=True, **outros):
    return {"id": numero, "corte": corte, "titulo": "INTERRUPÇÃO" if corte else "CONSTRANGIMENTOS", "link": LINK, "zonas": zonas,
            "publicado": daqui_a(-30), "periodos": [{"inicio": daqui_a(inicio), "fim": daqui_a(fim)}],
            "ruas": [], "texto": f"Texto do aviso {numero}", "concluido": False, **outros}


def dados(cortes=(), avisos=(), por_ler=(), idade=0, **outros):
    lido = daqui_a(-idade)
    return {"ativos": {"verificado": lido, "erro": None, "cortes": list(cortes), "por_ler": list(por_ler)},
            "programados": {"verificado": lido, "erro": None, "avisos": list(avisos)},
            "lixo": [], "outros": [], "calendarios": {"": "todos.ics", "Unhos": "unhos.ics", "c:Loures": "concelho-loures.ics"}, **outros}


ESCREVER_RUA = "const p = $('procurar'); p.value = '%s'; p.dispatchEvent(new Event('input'));"
# nome: (parâmetros, dados, historico, programados, o que fazer depois de abrir)
CENARIOS = {
    "sem_cortes": ("", dados(), [], [], ""),
    "avaria": ("zona=Unhos", dados([avaria("Unhos")]), [], [], ""),
    "onde_uma": ("", dados([avaria("Camarate")]), [], [], ""),
    "onde_tres": ("", dados([avaria("Camarate"), avaria("Unhos")], [aviso(1, ["Sacavém"], -1, 2)]), [], [], ""),
    "onde_mistura": ("", dados([avaria("Camarate"), avaria("Pontinha")]), [], [], ""),
    "onde_quatro": ("", dados([avaria(z) for z in ("Camarate", "Unhos", "Sacavém", "Bucelas")]), [], [], ""),
    "onde_loures": ("", dados([avaria("Loures")]), [], [], ""),
    "onde_concelho": ("zona=c:Loures", dados(avisos=[aviso(1, ["Unhos", "Pontinha"], -1, 2)]), [], [], ""),
    "onde_sem_local": ("", dados([avaria("Camarate"), avaria("Unhos", zonas=[])]), [], [], ""),
    "onde_ingles": ("lang=en", dados([avaria("Camarate"), avaria("Unhos")]), [], [], ""),
    "avaria_noutra_zona": ("zona=Bucelas", dados([avaria("Unhos")]), [], [], ""),
    "avaria_atrasada": ("", dados([avaria("Unhos", -1)]), [], [], ""),
    "avaria_adiada": ("", dados([avaria("Unhos", 3, previsoes=["2026-01-05T13:00:00+00:00", None, "2026-01-05T16:00:00+00:00"],
                                        visto_primeiro="2026-01-05T10:00:00+00:00")]), [], [], ""),
    "avaria_com_cronologia": ("", dados([avaria("Unhos", 3, visto_primeiro="2026-01-05T12:00:00+00:00",
        previsoes=["2026-01-05T13:00:00+00:00", "2026-01-05T15:00:00+00:00", None, "2026-01-06T09:00:00+00:00"],
        previsoes_em=["2026-01-05T12:00:00+00:00", "2026-01-05T12:45:00+00:00", "2026-01-05T14:30:00+00:00", "2026-01-05T14:45:00+00:00"])]), [], [], ""),
    "aviso_sem_data": ("", dados(avisos=[aviso(1, ["Unhos"], 1, 2, periodos=[])]), [], [], ""),
    "uniao": ("zona=f:Moscavide e Portela", dados(calendarios={"f:Moscavide e Portela": "uniao-x.ics"}), [], [], ""),
    "sem_localidade": ("zona=Bucelas", dados([dict(avaria("Zona Nova"), zonas=[])]), [], [], ""),
    "desatualizado": ("", dados(idade=3), [], [], ""),
    "desatualizado_com_corte": ("", dados([avaria("Unhos")], idade=3), [], [], ""),
    "por_interpretar": ("", dados(por_ler=["Texto <b>estranho</b>"]), [], [], ""),
    "programado_a_decorrer": ("", dados(avisos=[aviso(1, ["Unhos"], -1, 2)]), [], [], ""),
    "programado_futuro": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34)]), [], [], ""),
    "proximo_entre_varios": ("", dados(avisos=[  # A: ontem e daqui a 4 dias; B: daqui a 2 dias
        aviso(1, ["Unhos"], -30, -26, periodos=[{"inicio": daqui_a(-30), "fim": daqui_a(-26)}, {"inicio": daqui_a(96), "fim": daqui_a(100)}]),
        aviso(2, ["Bucelas"], 48, 52)]), [], [], ""),
    "possivel_falta": ("", dados(avisos=[aviso(1, ["Unhos"], -1, 2, corte=False)]), [], [], ""),
    "sem_historicos": ("", dados([avaria("Unhos")]), None, None, ""),
    "sem_dados": ("", None, None, None, ""),
    "anteriores": ("zona=Unhos", dados(), [dict(avaria("Unhos"), visto_primeiro=daqui_a(-9), visto_ultimo=daqui_a(-5.2),
                                                desapareceu=daqui_a(-5), previsoes=[daqui_a(-6)])],
                   [aviso(1, ["Unhos", "Bucelas"], -40, -35), aviso(2, ["Unhos"], -3, 5, concluido=True),
                    aviso(3, ["Lousa"], -40, -35), aviso(4, ["Unhos"], 40, 45)], ""),
    "rua_encontrada": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, ruas=["Rua António Aleixo", "Rua Nova"])]), [], [],
                       ESCREVER_RUA % "antonio alei"),
    "rua_com_horario": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, ruas=["Rua Nova", "Rua Velha"], horarios={"Rua Nova": [1]}, periodos=[
        {"inicio": "2030-04-29T08:00:00+01:00", "fim": "2030-04-29T13:00:00+01:00"},
        {"inicio": "2030-04-30T14:00:00+01:00", "fim": "2030-04-30T20:00:00+01:00"}])]), [], [], ESCREVER_RUA % "rua nova"),
    "rua_sem_horario": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, ruas=["Rua Velha"], periodos=[
        {"inicio": "2030-04-29T08:00:00+01:00", "fim": "2030-04-29T13:00:00+01:00"},
        {"inicio": "2030-04-30T14:00:00+01:00", "fim": "2030-04-30T20:00:00+01:00"}])]), [], [], ESCREVER_RUA % "rua velha"),
    **{f"curta_{n}": ("zona=Unhos", dados(avisos=[aviso(1, ["Unhos", "Bucelas"], 30, 34, ruas=["Rua A", "Rua António Aleixo", "Travessa 1", "Rua 1", "Rua Júlio Borba"],
        locais={"Rua Júlio Borba": ["Bucelas"], "Rua A": ["Unhos"]}, horas_diferentes=True)]), [], [], ESCREVER_RUA % q)
       for n, q in enumerate(("rua a", "a", "Tv. 1", "Rua B", "julio borba", "rua"))},
    "prolongado": ("", dados(avisos=[aviso(1, ["Unhos"], -20, -2, ruas=["Rua Nova"], prolongado=True, aberto_ate=daqui_a(10), atualizacao="ATUALIZAÇÃO\nA obra continua. " + "Há autotanques em vários locais. " * 20 + "\nEsta água não pode ser utilizada para consumo humano.")]),
                   [], [aviso(1, ["Unhos"], -20, -2, prolongado=True, aberto_ate=daqui_a(10))], ESCREVER_RUA % "nova"),
    "consumo": ("", dados(avisos=[aviso(1, ["Unhos"], -5, 2, concluido=True, ruas=["Rua Nova"], consumo="A água permanece imprópria.", restricao_ate=daqui_a(90))]), [], [], ESCREVER_RUA % "nova"),
    "consumo_antigo": ("", dados(avisos=[aviso(1, ["Unhos"], -400, -396, concluido=True, consumo="A água permanece imprópria.", restricao_ate=daqui_a(-200))]), [], [], ""),
    "consumo_e_avaria": ("", dados([avaria("Bucelas")], [aviso(1, ["Unhos"], -9, -5, concluido=True, consumo="A água permanece imprópria.", restricao_ate=daqui_a(90))]), [], [], ""),
    "consumo_noutra_zona": ("zona=Bucelas", dados(avisos=[aviso(1, ["Unhos"], -9, -5, concluido=True, consumo="A água permanece imprópria.", restricao_ate=daqui_a(90))]), [], [], ""),
    "consumo_autotanque": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, consumo="Esta água não é potável.")]), [], [], ""),
    "prolongado_antes_da_hora": ("", dados(avisos=[aviso(1, ["Unhos"], -20, 2, prolongado=True, aberto_ate=daqui_a(10))]), [], [], ""),
    "prolongado_e_avaria": ("", dados([avaria("Bucelas")], [aviso(1, ["Unhos"], -20, -2, prolongado=True, aberto_ate=daqui_a(10))]), [], [], ""),
    "prolongado_ja_passou": ("", dados(avisos=[aviso(1, ["Unhos"], -40, -30, prolongado=True, aberto_ate=daqui_a(-1))]), [],
                             [aviso(1, ["Unhos"], -40, -30, prolongado=True, aberto_ate=daqui_a(-1))], ""),
    "possivel_falta_prolongada": ("", dados(avisos=[aviso(1, ["Unhos"], -20, -2, corte=False, prolongado=True, aberto_ate=daqui_a(10))]), [], [], ""),
    "horas_incertas": ("", dados(avisos=[aviso(1, ["Unhos"], -1, 2, ruas=["Rua Nova"], horas_diferentes=True)]), [], [], ESCREVER_RUA % "nova"),
    "horas_incertas_futuro": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, horas_diferentes=True)]), [], [], ""),
    **{f"tipo_{n}": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, ruas=["Travessa Paris", "Rua Paris Velha", "Rua Paris", "Praceta Paris"])]), [], [], ESCREVER_RUA % q)
       for n, q in enumerate(("paris", "rua paris", "beco paris"))},
    "rua_nao_encontrada": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34, ruas=["Rua Nova"])]), [], [], ESCREVER_RUA % "rua velha"),
    "mapa": ("", dados([avaria("Unhos")]), [], [], "document.querySelector('[data-f=\"Bucelas\"]').dispatchEvent(new MouseEvent('click', { bubbles: true }));"),
    "ingles": ("lang=en&zona=Unhos", dados([avaria("Unhos")]), [], [], ""),
    "trocar_lingua": ("zona=Unhos", dados([avaria("Unhos")]), [], [], "document.querySelector('[data-lingua=en]').click();"),
    "aviso_aberto": ("", dados(avisos=[aviso(1, ["Unhos"], 30, 34)]), [], [], """
        document.querySelector('#programados details').open = true;
        const novo = await (await janela.fetch('dados.json')).json();
        novo.programados.avisos.unshift(Object.assign({}, novo.programados.avisos[0], { id: 2, texto: 'Outro' }));
        const antes = janela.fetch;
        janela.fetch = u => u === 'dados.json' ? Promise.resolve(new janela.Response(JSON.stringify(novo))) : antes(u);
        document.dispatchEvent(new janela.Event('visibilitychange')); await esperar(300);"""),
}
ARNES = """<!doctype html><meta charset="utf-8"><pre id="resultado"></pre><script>
const esperar = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const r = {};
  for (const [nome, parametros, acao] of CENARIOS) {
    localStorage.clear();
    const f = window.document.createElement('iframe'); f.width = 390; f.height = 800;
    f.src = nome + '/index.html?' + (parametros.includes('lang=') ? '' : 'lang=pt&') + parametros;
    window.document.body.append(f); await new Promise(ok => f.onload = ok); await esperar(300);
    const janela = f.contentWindow, document = f.contentDocument, $ = id => document.getElementById(id);
    try {
      await new Function('janela', 'document', '$', 'esperar', 'return (async () => {' + acao + '})()')(janela, document, $, esperar);
      const texto = id => $(id).innerText.replace(/\\s+/g, ' ').trim();
      r[nome] = { tipo: $('estado').dataset.tipo, lingua: document.documentElement.lang, zona: $('zona').value,
        mapa: Object.fromEntries([...document.querySelectorAll('#mapa [data-f]')].map(c => [c.dataset.f, c.getAttribute('class') || ''])),
        abertos: [...document.querySelectorAll('details[open]')].map(d => d.dataset.aviso),
        anteriores: [...document.querySelectorAll('#historico li')].map(l => l.innerText.replace(/\\s+/g, ' ').trim()),
        calendarios: [...document.querySelectorAll('#avisos a')].map(a => decodeURIComponent(a.href)),
        largura: document.documentElement.scrollWidth };
      for (const id of ['resumo', 'ativos', 'programados', 'historico', 'ruaResultado', 'avisos']) r[nome][id] = texto(id);
    } catch (e) { r[nome] = { erro: String(e) }; }
    f.remove();
  }
  window.document.getElementById('resultado').textContent = 'PRONTO' + JSON.stringify(r);
})();
</script>"""


class Servidor(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class Estados(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(CHROME):
            if os.environ.get("CI"):
                raise RuntimeError("não há Chrome no GitHub: estes testes não podem ser saltados lá")
            raise unittest.SkipTest("Google Chrome não encontrado")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            raiz = Path(pasta) / "site"
            for nome, (_, *ficheiros, _) in CENARIOS.items():
                (raiz / nome).mkdir(parents=True)
                shutil.copy(SITE / "index.html", raiz / nome)
                for ficheiro, conteudo in zip(("dados", "historico", "programados"), ficheiros):
                    if conteudo is not None:
                        (raiz / nome / f"{ficheiro}.json").write_text(json.dumps(conteudo), "utf-8")
            lista = json.dumps([[nome, c[0], c[-1]] for nome, c in CENARIOS.items()])
            (raiz / "index.html").write_text(ARNES.replace("CENARIOS", lista), "utf-8")
            servidor = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Servidor, directory=raiz))
            threading.Thread(target=servidor.serve_forever, daemon=True).start()
            try:
                saida = subprocess.run(
                    [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--user-data-dir={pasta}/perfil",
                     "--virtual-time-budget=60000", "--dump-dom", f"http://127.0.0.1:{servidor.server_port}/"],
                    capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
            finally:
                servidor.shutdown()
                servidor.server_close()
        resultado = re.search(r'<pre id="resultado">PRONTO(.*?)</pre>', saida, re.S)
        if not resultado:
            raise RuntimeError("a página de testes não chegou ao fim: " + saida[:500])
        cls.r = json.loads(html.unescape(resultado[1]))

    def ver(self, nome):
        self.assertNotIn("erro", self.r[nome], nome)
        return self.r[nome]

    def confirmar(self, nome, tipo, *textos):
        v = self.ver(nome)
        self.assertEqual(v["tipo"], tipo, nome)
        for texto in textos:
            self.assertIn(texto, v["resumo"], nome)
        return v

    def test_estado_dos_cortes(self):
        self.confirmar("sem_cortes", "ok", "Sem cortes anunciados em Loures e Odivelas")
        v = self.confirmar("avaria", "corte", "Corte de água em Unhos", "Deve terminar")
        self.assertEqual({f for f, c in v["mapa"].items() if c}, {"Camarate, Unhos e Apelação"})
        self.confirmar("avaria_noutra_zona", "ok", "Sem cortes anunciados em Bucelas")
        self.confirmar("avaria_atrasada", "corte", "Devia ter terminado")
        self.confirmar("sem_localidade", "duvida", "sem localidade identificada")

    def test_nunca_diz_que_nao_ha_cortes_sem_saber(self):
        for nome in ("desatualizado", "por_interpretar", "sem_dados", "aviso_sem_data"):
            self.assertNotIn("Sem cortes", self.confirmar(nome, "duvida")["resumo"], nome)
        self.confirmar("desatualizado_com_corte", "corte", "pode estar desatualizada")
        self.assertIn("Texto <b>estranho</b>", self.ver("por_interpretar")["ativos"])

    def test_programados_e_possiveis(self):
        self.confirmar("programado_a_decorrer", "corte", "Corte de água")
        v = self.confirmar("programado_futuro", "ok", "Sem cortes a decorrer", "Próximo corte programado")
        self.assertEqual(v["mapa"]["Camarate, Unhos e Apelação"], "programado")
        v = self.confirmar("proximo_entre_varios", "ok")
        dia = (datetime.now(LISBOA) + timedelta(hours=48)).day
        self.assertRegex(v["resumo"], rf"Próximo corte programado: \w+, {dia} de")
        self.assertLess(v["programados"].index("Bucelas"), v["programados"].index("Unhos"))
        v = self.confirmar("possivel_falta", "duvida", "Possível falta de água")
        self.assertEqual(v["mapa"]["Camarate, Unhos e Apelação"], "programado")

    def test_previsao_alterada(self):
        self.assertIn("Previsão alterada: 13:00 → sem hora → 16:00", self.ver("avaria_adiada")["ativos"])
        self.assertNotIn("Previsão alterada", self.ver("avaria")["ativos"])

    def test_cronologia(self):
        v = self.ver("avaria_com_cronologia")["ativos"]
        self.assertIn("12:00 Detetado. Fim previsto: 13:00 12:45 Novo fim previsto: 15:00 14:30 Deixou de ter hora prevista "
                      "14:45 Novo fim previsto: 06/01 09:00", v)
        self.assertNotIn("Previsão alterada", v)

    def test_calendario_da_uniao(self):
        v = self.ver("uniao")
        self.assertIn("para Moscavide e Portela", v["avisos"])
        self.assertTrue(all("uniao-x.ics" in c for c in v["calendarios"]) and v["calendarios"], v["calendarios"])

    def test_sem_historicos_o_resto_funciona(self):
        self.assertEqual(self.confirmar("sem_historicos", "corte")["historico"], "")

    def test_cortes_anteriores(self):
        linhas = self.ver("anteriores")["anteriores"]
        self.assertEqual(len(linhas), 3)  # sem o de Lousa nem o que ainda não começou
        self.assertIn("Unhos Programado", linhas[0])  # concluído antes da hora
        self.assertIn("Unhos Avaria", linhas[1])
        self.assertIn("cerca de 4 h", linhas[1])
        self.assertIn("Também abrange Bucelas", linhas[2])

    def test_procurar_rua(self):
        v = self.ver("rua_encontrada")["ruaResultado"]
        self.assertIn("Rua António Aleixo", v)
        self.assertNotIn("Rua Nova", v)
        self.assertIn("Não encontrei essa rua", self.ver("rua_nao_encontrada")["ruaResultado"])

    def test_rua_mostra_so_o_seu_horario(self):
        v = self.ver("rua_com_horario")["ruaResultado"]
        self.assertIn("14:00", v)
        self.assertNotIn("08:00", v)
        v = self.ver("rua_sem_horario")["ruaResultado"]
        self.assertIn("vários horários", v)
        self.assertNotIn("08:00", v)

    def test_topo_diz_onde_falta_a_agua(self):
        for nome, titulo in (("onde_uma", "Corte de água em Camarate"), ("onde_tres", "3 cortes de água em Camarate, Unhos e Sacavém"),
                             ("onde_mistura", "2 cortes de água em Camarate e na Pontinha"), ("onde_quatro", "4 cortes de água em Loures e Odivelas"),
                             ("onde_loures", "Corte de água na freguesia de Loures"), ("onde_concelho", "Corte de água em Unhos"),
                             ("onde_sem_local", "2 cortes de água em Loures e Odivelas"), ("onde_ingles", "2 water outages in Camarate and Unhos")):
            v = self.confirmar(nome, "corte")
            self.assertTrue(v["resumo"].startswith(titulo + ("\n" if "\n" in v["resumo"] else "")), (nome, v["resumo"]))

    def test_prolongado(self):
        v = self.confirmar("prolongado", "duvida", "Intervenção prolongada", "ainda não confirmaram que a água voltou")
        self.assertNotIn("Corte de água", v["resumo"])
        self.assertIn("não pode ser utilizada para consumo humano", v["programados"])  # nunca se corta uma atualização
        self.assertIn("A obra continua.", v["programados"])
        self.assertIn("prolongado, sem previsão confirmada", v["ruaResultado"])
        self.assertNotIn("Unhos", v["historico"])  # não aparece nos dois sítios
        self.assertEqual(v["mapa"]["Camarate, Unhos e Apelação"], "programado")
        v = self.confirmar("prolongado_antes_da_hora", "corte", "Corte de água", "Intervenção prolongada, sem previsão confirmada")
        self.assertNotIn("Sem previsão de conclusão", v["resumo"])
        self.confirmar("prolongado_e_avaria", "corte", "Corte de água", "Há também uma intervenção prolongada")
        self.assertIn("A intervenção foi prolongada", self.confirmar("prolongado_ja_passou", "ok")["historico"])
        self.confirmar("possivel_falta_prolongada", "duvida", "Intervenção prolongada", "ainda não confirmaram")

    def test_consumo(self):
        v = self.confirmar("consumo", "duvida", "Atenção ao consumo da água", "pode não ser própria para beber")
        self.assertNotIn("Corte de água", v["resumo"])
        self.assertIn("A água permanece imprópria.", v["programados"])
        self.assertIn("o abastecimento já voltou", v["programados"])
        self.assertIn("já terminou, mas leia o aviso", v["ruaResultado"])
        self.assertEqual(v["mapa"]["Camarate, Unhos e Apelação"], "programado")
        v = self.confirmar("consumo_antigo", "duvida", "Restrição ao consumo da água por confirmar", "sem confirmação de que acabou")
        self.assertIn("Pode estar desatualizado", v["programados"])
        self.confirmar("consumo_e_avaria", "corte", "Corte de água", "pode não ser própria para beber")
        self.assertNotIn("beber", self.confirmar("consumo_noutra_zona", "ok")["resumo"])
        v = self.confirmar("consumo_autotanque", "ok", "Próximo corte programado")
        self.assertNotIn("beber", v["resumo"])
        self.assertIn("Água dos autotanques:", v["programados"])

    def test_horas_por_confirmar(self):
        v = self.confirmar("horas_incertas", "corte", "Horas por confirmar")
        self.assertIn("horas por confirmar", v["ruaResultado"])
        self.confirmar("horas_incertas_futuro", "ok", "Próximo corte programado", "Horas por confirmar")

    def test_tipo_de_via(self):
        todas, rua, beco = (self.ver(f"tipo_{n}")["ruaResultado"] for n in range(3))
        for nome in ("Rua Paris:", "Travessa Paris:", "Praceta Paris:"):
            self.assertIn(nome, todas)
            self.assertIn(nome, beco)  # não há nenhum beco: mostra o que há
        self.assertTrue(rua.startswith("Rua Paris:"), rua)
        self.assertNotIn("Travessa", rua)
        self.assertNotIn("Praceta", rua)

    def test_ruas_de_nome_curto(self):
        v = [self.ver(f"curta_{n}") for n in range(6)]
        self.assertTrue(v[0]["ruaResultado"].startswith("Rua A:"), v[0]["ruaResultado"])
        self.assertNotIn("Aleixo", v[0]["ruaResultado"])
        self.assertEqual((v[1]["ruaResultado"], v[5]["ruaResultado"]), ("", ""))
        self.assertTrue(v[2]["ruaResultado"].startswith("Travessa 1:"), v[2]["ruaResultado"])
        self.assertIn("Não há nenhuma rua só com esse nome", v[3]["ruaResultado"])
        self.assertIn("só aparece nos avisos de Bucelas", v[4]["ruaResultado"])
        self.assertIn("horas diferentes", v[0]["programados"])

    def test_mapa_escolhe_a_localidade(self):
        self.assertEqual(self.confirmar("mapa", "ok", "em Bucelas")["zona"], "Bucelas")

    def test_ingles(self):
        for nome in ("ingles", "trocar_lingua"):
            self.assertEqual(self.confirmar(nome, "corte", "Water outage in Unhos")["lingua"], "en")

    def test_aviso_aberto_continua_aberto(self):
        v = self.ver("aviso_aberto")
        self.assertEqual(v["programados"].count("Unhos"), 2)  # o aviso novo chegou mesmo à página
        self.assertEqual(v["abertos"], ["1"])

    def test_cabe_no_telemovel(self):
        for nome, v in self.r.items():
            self.assertLessEqual(v.get("largura", 0), 390, nome)


if __name__ == "__main__":
    unittest.main()
