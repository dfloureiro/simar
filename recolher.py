#!/usr/bin/env python3
"""Recolhe os avisos dos SIMAR (cortes de água e recolha de lixo) e atualiza os ficheiros em site/.

    python3 recolher.py

Só usa a biblioteca padrão. Se uma fonte falhar, os últimos dados dela ficam como estavam e a hora
da última verificação não avança: a página mostra então que a informação pode estar desatualizada.
"""
import html
import json
import re
import sys
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SIMAR = "https://www.simar-louresodivelas.pt"
URL_ATIVOS = SIMAR + "/index.php/roturas-com-texto"
URL_AVISOS = SIMAR + "/wp-json/wp/v2/posts?per_page=50&_fields=id,date,modified,title,link,content"
SITE = Path(__file__).resolve().parent / "site"
LISBOA = ZoneInfo("Europe/Lisbon")

# Localidades de Loures e de Odivelas (as antigas freguesias, que é como os avisos as nomeiam).
ZONAS = {
    "Apelação": r"apelacao",
    "Bobadela": r"bobadela",
    "Bucelas": r"bucelas",
    "Camarate": r"camarate",
    "Fanhões": r"fanhoes",
    "Frielas": r"frielas",
    "Loures": r"loures|guerreiros",  # Guerreiros é um lugar da freguesia de Loures
    "Lousa": r"lousa",
    "Moscavide": r"moscavide",
    "Portela": r"portela(?! d[ae] azoia)",  # a Portela da Azóia fica em Santa Iria
    "Prior Velho": r"prior velho",
    "Sacavém": r"sacavem",
    "Santa Iria de Azóia": r"(?:santa|sta) iria(?: d[ae] azoia)?|portela d[ae] azoia",
    "Santo Antão do Tojal": r"(?:santo|sto) antao(?: do tojal)?",
    "Santo António dos Cavaleiros": r"(?:santo|sto) antonio d[aeo]s? cavaleiros",
    "São João da Talha": r"(?:sao|s) joao da talha",
    "São Julião do Tojal": r"(?:sao|s) juliao(?: do tojal)?",
    "Unhos": r"unhos",
    # Odivelas
    "Caneças": r"canecas",
    "Famões": r"famoes",
    "Odivelas": r"odivelas",
    "Olival Basto": r"olival (?:de )?basto",
    "Pontinha": r"pontinha",
    "Póvoa de Santo Adrião": r"(?:povoa de )?(?:santo|sto) adriao",
    "Ramada": r"ramada",
}
DE_ODIVELAS = ["Caneças", "Famões", "Odivelas", "Olival Basto", "Pontinha", "Póvoa de Santo Adrião", "Ramada"]
# Uniões de freguesias que se podem escolher na página, com um calendário próprio.
UNIOES = {
    "Camarate, Unhos e Apelação": ["Camarate", "Unhos", "Apelação"],
    "Moscavide e Portela": ["Moscavide", "Portela"],
    "Pontinha e Famões": ["Pontinha", "Famões"],
    "Póvoa de Santo Adrião e Olival Basto": ["Póvoa de Santo Adrião", "Olival Basto"],
    "Ramada e Caneças": ["Ramada", "Caneças"],
    "Sacavém e Prior Velho": ["Sacavém", "Prior Velho"],
    "Santa Iria de Azoia, São João da Talha e Bobadela": ["Santa Iria de Azóia", "São João da Talha", "Bobadela"],
    "Santo Antão e São Julião do Tojal": ["Santo Antão do Tojal", "São Julião do Tojal"],
    "Santo António dos Cavaleiros e Frielas": ["Santo António dos Cavaleiros", "Frielas"],
}
VIAS = (r"\b(?:rua|r|avenida|av|praceta|pct|praca|largo|lg|travessa|tv|trav|alameda|al|estrada|escadinhas?|beco|bc|calcada|azinhaga)"
        r"\b[^,;:.\n|–-]*")
MESES = {m: i for i, m in enumerate(
    "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split(), 1)}


class FormatoDesconhecido(Exception):
    """A página dos SIMAR mudou e já não se sabe ler."""


def limpar(texto):
    """Minúsculas, sem acentos nem ordinais; mantém as quebras de linha."""
    texto = re.sub(r"\b(st)(?=[ºª])", r"\1o", texto, flags=re.I)  # Stº António
    texto = texto.replace("º", "").replace("ª", "")
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[ \t\xa0]+", " ", texto)


def texto_de(fragmento):
    fragmento = re.sub(r"<(script|style)\b.*?</\1>", "", fragmento, flags=re.S | re.I)
    fragmento = re.sub(r"<(?:br|/p|/div|/li|/h\d)\b[^>]*>", "\n", fragmento, flags=re.I)
    texto = html.unescape(re.sub(r"<[^>]+>", "", fragmento)).replace("\xa0", " ")
    linhas = (re.sub(r"\s+", " ", linha).strip() for linha in texto.split("\n"))
    return "\n".join(linha for linha in linhas if linha)


def zonas_em(texto):
    """Devolve as localidades nomeadas no texto, sem contar nomes de ruas."""
    texto = re.sub(r"\bs\. ?(?=joao|juliao)", "s ", limpar(texto))
    texto = re.sub(r"\bst([ao])\. ?", r"st\1 ", texto)
    # "nos concelhos de Loures e Odivelas" ou "os SIMAR de Loures e Odivelas" não dizem onde é o corte.
    texto = re.sub(r"\b(?:concelhos?|municipios?|camaras?(?: municipa(?:l|is))?|simar|servicos [^.\n]*?)(?: de)? (?:loures(?: e(?: de)? odivelas)?|odivelas)\b", " ", texto)
    # Em "em Frielas, Loures." o Loures é o concelho.
    outras = "|".join(padrao for nome, padrao in ZONAS.items() if nome not in ("Loures", "Odivelas"))
    texto = re.sub(rf"(\bem (?:{outras})) ?, ?(?:loures|odivelas)(?= ?[.;\n]|$)", r"\1", texto)
    texto = re.sub(VIAS, " ", texto)
    return [nome for nome, padrao in ZONAS.items() if re.search(rf"\b(?:{padrao})\b", texto)]


def ler_ativos(pagina):
    """Lê os cortes não programados. Devolve (cortes, textos que não se conseguiu interpretar)."""
    bloco = re.search(r'interrupcoes-\d+\.jpg.*?</div>\s*<div[^>]*>(.*?)</div>', pagina, re.S)
    if not bloco:
        raise FormatoDesconhecido("não encontrei o bloco dos cortes na página dos SIMAR")
    cortes, por_ler = [], []
    for parte in re.split(r"(?:<br\s*/?>\s*){2,}", bloco.group(1)):
        texto = re.sub(r"\s+", " ", texto_de(parte)).strip()
        if not texto:
            continue
        local = re.search(r"na freguesia d[aeo]s? (.+?) na zona d[aeo]s? (.+?)"
                          r"(?=\s*(?:\.\s|\.$|com previs|prev[êe]-se|$))", texto, re.I)
        if not local:
            # Sem cortes, os SIMAR escrevem "Não existe ocorrência de interrupção no abastecimento de água".
            if not re.match(r"(?:de momento,? )?nao (?:ha|existem?|se registam?) (?:qualquer |quaisquer |nenhuma )?"
                            r"(?:ocorrencias? de )?interrup\w+ no abastecimento(?: de agua)?\.?$", limpar(texto)):
                por_ler.append(texto)
            continue
        freguesia, zona = local.group(1).strip(), local.group(2).strip()
        zonas = zonas_em(freguesia + "\n" + zona)
        fim = re.search(r"dia (\d{1,2})-(\d{1,2})-(\d{4}) às (\d{1,2})[h:]?(\d{2})?", texto, re.I)
        cortes.append({"freguesia": freguesia, "zona": zona, "zonas": zonas, "texto": texto,
                       "fim_previsto": instante(*map(int, (fim[3], fim[2], fim[1], fim[4], fim[5] or 0))) if fim else None})
    return cortes, por_ler


def instante(ano, mes, dia, hora, minuto=0):
    base = datetime(ano, mes, dia) + timedelta(hours=hora, minutes=minuto)  # aceita as 24h
    return base.replace(tzinfo=LISBOA).isoformat()


def periodos(texto, publicado):
    """Extrai os períodos de um aviso programado, como "entre as 8h30 e as 16h de dia 12 de novembro"."""
    t = re.sub(r"\([^)]*\)", " ", limpar(texto))
    t = re.sub(r"\s+", " ", t)
    hora, mes = r"(\d{1,2})h(\d{2})?", "|".join(MESES)
    horas = rf"(?:as|da|a) {hora},?(?: e)? (?:as|ate as) {hora}"
    achados = []
    for m in re.finditer(rf"{horas}[ ,–-]*(?:(?:de|no|do) )?dia (\d{{1,2}})(?: de)? ({mes})", t):
        achados.append((m[5], m[6], m[1], m[2], m[3], m[4]))
    for m in re.finditer(rf"(\d{{1,2}}) de ({mes}),? (?:entre |d){horas}", t):
        achados.append((m[1], m[2], m[3], m[4], m[5], m[6]))
    achados = [(d, m, h1, m1, d, m, h2, m2) for d, m, h1, m1, h2, m2 in achados]
    # "das 10h do dia 3 de novembro, às 2h do dia 4 de novembro"
    dia = rf"[ ,–-]*(?:de|no|do) dia (\d{{1,2}}) de ({mes})"
    for m in re.finditer(rf"as {hora}{dia},?(?: e)? (?:as|ate as) {hora}{dia}", t):
        achados.append((m[3], m[4], m[1], m[2], m[7], m[8], m[5], m[6]))
    resultado = set()
    for dia1, mes1, h1, m1, dia2, mes2, h2, m2 in achados:
        # O aviso não diz o ano: é o da publicação, ou o seguinte se o mês já ficou para trás.
        ano1, ano2 = (publicado.year + (MESES[nome] < publicado.month - 6) for nome in (mes1, mes2))
        try:
            inicio = instante(ano1, MESES[mes1], int(dia1), int(h1), int(m1 or 0))
            fim = instante(ano2, MESES[mes2], int(dia2), int(h2), int(m2 or 0))
        except ValueError:
            continue
        if datetime.fromisoformat(fim) <= datetime.fromisoformat(inicio):  # por exemplo, das 22h às 6h
            fim = (datetime.fromisoformat(fim) + timedelta(days=1)).isoformat()
        resultado.add((inicio, fim))
    return [{"inicio": i, "fim": f} for i, f in sorted(resultado)]


# Títulos dos avisos de água. Nem todos dizem "interrupção": há "constrangimentos", "rotura"…
AVISO_AGUA = (r"interrupcao no abastecimento|^rotura|^intervencao na rede de abastecimento|reparacao d[aeo]s? roturas?|manutencao no reservatorio|"
              r"\b(?:constrangimentos?|perturbac\w+|condicionamentos?|falta|suspensao|cortes?)\b.*\b(?:agua|abastecimento|rede)\b|"
              r"\bagua\b.*\bimpropria|\bnao (?:beber|consumir)\b.*\bagua|restric\w+ .*\bconsumo\b.*\bagua")
OUTRO_AVISO = r"encerramento|^encerrad|alerta\b.*\b(?:populacao|falsos?|falsas)\b|balc(?:ao|oes)|tolerancia de ponto|tempo severo|esclarecimento|aviso a populacao"
# Tipos de via e as abreviaturas que os SIMAR usam: "Avª. Luís de Camões" passa a "Avenida Luís de Camões".
ABREVIATURAS = {"Avenida": r"Av[ªa]?\.?", "Travessa": r"(?:Tv|Trav)\.?", "Largo": r"Lg\.?", "Praceta": r"Pct[ªa]?\.?",
                "Alameda": r"Al\.", "Beco": r"Bc\.?"}
TIPO_VIA = (r"(?:Rua|Avenida|Praceta|Praça|Largo|Travessa|Alameda|Estrada|Escadinhas?|Beco|Calçada|Azinhaga|"
            + "|".join(ABREVIATURAS.values()) + ")")
# O que vem depois do nome: "nº 2", "do nº23 ao nº53", "nºs pares de 28 a 98", "LT3", "lote 12"…
NUMEROS_DE_PORTA = (r"\s+(?:(?:d[aeo]s?|com|e|entre|os?)\s+)*"
                    r"(?:n\.?[º°ª]s?|n[os]{0,2}\.?(?=\s*\d)|n[úu]meros?\s+\d|(?:[ií]m)?pares\s+(?:d[eo]|\d)|lotes?\b|lt\.?\s*\d|portas?\s+(?:n|\d)).*$")


def juntar_linhas(texto):
    """Une os nomes partidos entre duas linhas, como "Rua de" + "São Mateus" ou "Praceta" + "Etelvino Fernandes"."""
    texto = re.sub(rf"(\b{TIPO_VIA})[ \t]*\n[ \t]*(?=\w)", r"\1 ", texto, flags=re.I)
    return re.sub(rf"(\b{TIPO_VIA}(?:\s+[^\s,;:]+)*?\s+d[aeo]s?)[ \t]*\n[ \t]*(?=[A-ZÀ-Ý])", r"\1 ", texto, flags=re.I)


def ruas_em(texto):
    """Lista as ruas nomeadas num aviso, sem os números de porta."""
    abreviatura = r"\b(?:Dr|Dra|Prof|Eng|Gen|Sta|Sto|St|Av|[A-Z])\. ?"
    texto = juntar_linhas(texto)
    ruas = []
    for m in re.finditer(rf"\b{TIPO_VIA}\s(?:{abreviatura}|[^,;:.\n(–])+", texto, re.I):
        for rua in re.split(rf"\s+e\s+(?={TIPO_VIA}\s)|(?<!\sd[aeo])(?<!\s[àa])\s+(?=Rua\s)", m[0], flags=re.I):
            rua = re.sub(r"\s+e\s+(?:o\s+)?(?:Bairro|Urbanização|Casal|Quinta|Vivendas?)\s.*$", "", rua, flags=re.I)
            rua = re.sub(NUMEROS_DE_PORTA, "", rua, flags=re.I)
            # Restos no fim, como em "Rua Vieira da Silva do nº23", sem estragar a "Rua A" nem a "Rua E".
            rua = re.sub(r"^(\S+\s.*?\S)(?:\s+(?:d[aeo]s?|e|ao?|até|com|entre))+$", r"\1", rua.strip(" -."), flags=re.I)
            rua = re.sub(r"^(\S+\s+(?!Nacional\b)\S+\s.*?)\s+\d+$", r"\1", rua, flags=re.I)
            for tipo, curto in ABREVIATURAS.items():
                rua = re.sub(rf"^{curto}\s+", tipo + " ", rua, flags=re.I)
            if len(rua.split()) > 1 and not re.search(r"^\S+\s+(?:d[aeo]s?|da|n[ºo°]?)$", rua) and rua not in ruas:
                ruas.append(rua)
    return ruas


def zonas_do_aviso(titulo, texto):
    """As localidades de um aviso. "ZONAS ABRANGIDAS EM FRIELAS:" vale mais do que a linha "FREGUESIA:", que dá
    o nome da união de freguesias inteira ("SANTO ANTÓNIO DOS CAVALEIROS E FRIELAS")."""
    if any(zonas_em(m) for m in re.findall(r"^(?:zonas|locais) abrangid[ao]s (em [^:\n]+)", limpar(texto), re.M)):
        texto = re.sub(r"^\s*freguesias?\s*:.*$", "", texto, flags=re.I | re.M)
    return zonas_em(titulo + "\n" + texto)


def esta_concluido(texto):
    """Diz se o aviso informa que a água já voltou. Uma previsão ("será normalizado", "espera-se que") não conta,
    nem um "normalizado, no entanto…": na dúvida, o corte continua a aparecer até à hora anunciada."""
    frases = re.split(r"[.\n]+\s*", limpar(texto))
    for frase, seguinte in zip(frases, frases[1:] + [""]):
        if (re.search(r"\btrabalhos estao concluidos|\babastecimento(?: de agua)?\b.{0,40}\b(?:normalizado|restabelecido|reposto)\b", frase)
                and not re.search(r"\b(?:prev\w+|sera|seja|esteja|esper\w+|apos|quando|ate|podera|nao|parcialmente|ainda|mas)\b", frase)
                and not re.match(r"(?:no entanto|contudo|porem|todavia)\b", seguinte)):
            return True
    return False


def periodos_do_aviso(titulo, texto, publicado):
    """Os períodos do aviso, e se o título e o texto dão horas diferentes para o mesmo corte.

    Nesse caso fica um só período, do início mais cedo ao fim mais tarde, e a página pede para confirmar. Se o
    título resumir vários períodos do texto, valem os do texto.
    """
    data = datetime.fromisoformat
    lidos, diferentes = periodos(texto, publicado), False
    for p in periodos(titulo, publicado):
        if p in lidos:
            continue
        mesmos = [q for q in lidos if data(p["inicio"]) < data(q["fim"]) and data(q["inicio"]) < data(p["fim"])]
        if len(mesmos) > 1:
            continue
        diferentes = diferentes or bool(lidos)
        for q in mesmos:
            lidos.remove(q)
            p = {"inicio": min(p["inicio"], q["inicio"], key=data), "fim": max(p["fim"], q["fim"], key=data)}
        lidos.append(p)
    return sorted(lidos, key=lambda p: (p["inicio"], p["fim"])), diferentes


def separar_atualizacao(titulo, texto, publicado):
    """Separa a atualização do aviso original: os SIMAR escrevem-na no topo, antes de uma linha como "***".

    Devolve (atualização ou None, texto original, o que se mostra). Sem separador não se sabe onde acaba: só o
    primeiro parágrafo conta para as horas, mas mostra-se o texto todo, para não esconder nenhuma advertência.
    """
    linhas = texto.split("\n")
    anunciada = "atualizacao" in limpar(titulo + "\n" + linhas[0])
    for i, linha in enumerate(linhas):
        if i and re.fullmatch(r"\W*[*_–—-]{3,}\W*", linha.strip()):
            nova, original = "\n".join(linhas[:i]).strip(), "\n".join(linhas[i + 1:])
            return (nova, original, nova) if anunciada or periodos(original, publicado) else (None, texto, None)
    if limpar(linhas[0]).startswith("atualizacao") and len(linhas) > 2:
        return "\n".join(linhas[:2]), "\n".join(linhas[2:]), texto
    return None, texto, texto if anunciada else None


BEBER = r"\bconsumo\b|\bconsum(?:ir|am?|id[ao]s?)\b|\bbeb(?:er|am?|id[ao])\b|potavel|\bferv"

SEM_PROBLEMA = r"\bja nao (?:e|sera) (?:necessari|precis)\w+|\bja nao ha\b|\bnao (?:ha|existem?) (?:qualquer |quaisquer )?(?:restric|risco|problema)\w*"

def levanta_restricao(frase):
    """Se a frase diz claramente que já se pode beber a água. Com qualquer ressalva ("ainda não foi levantada",
    "será levantada", "exceto em Unhos"), não conta."""
    t = limpar(frase)
    return bool((re.search(SEM_PROBLEMA, t) or re.search(r"\bja (?:pode|e (?:segur|propri|potavel))|volt\w+ a (?:ser|poder|estar)|levantad", t))
                and re.search(BEBER, t)
                and not re.search(r"\b(?:nao|ainda|quando|ate|apos|enquanto|so|sera|podera|prev\w+|esper\w+|exceto|salvo|mas|mantem|permanece|continua|parcial\w*|impropri\w+|proibid[ao]s?|interdit[ao]s?)\b",
                                  re.sub(SEM_PROBLEMA, "", t)))


def ler_consumo(nova, texto, so_agua=False):
    """Procura advertências sobre beber a água. Devolve (frases ou None, se é a água da rede).

    Os SIMAR avisam muitas vezes que a água dos autotanques não é potável. Isso mostra-se, mas não quer dizer que
    a da torneira também não o seja. Uma restrição só acaba se a atualização o disser, sem nenhuma advertência
    pelo meio: na dúvida, mantém-se. Com `so_agua`, só contam as frases que falam de água.
    """
    def procurar(texto):
        achadas, rede, autotanque = [], False, False
        for frase in filter(None, map(str.strip, re.split(r"(?<=[.!?])\s+|\n", texto))):
            # "Não existe qualquer problema" não é uma advertência, nem a "água não tratada" dos poços é a da rede.
            t = re.sub(SEM_PROBLEMA, "", limpar(frase)).replace("nao tratada", "")
            autotanque = autotanque or bool(re.search(r"autotanque|cisterna", t))
            if (so_agua and not re.search(r"\bagua", t)) or levanta_restricao(frase):
                continue
            if re.search(r"\bimpropri", t) or (re.search(BEBER, t) and re.search(r"\bnao\b|\bevit|interdi|proib|\bferv", t)):
                achadas += [frase] if frase not in achadas else []
                rede = rede or not autotanque or bool(re.search(r"torneira|\brede\b|permanece|continua|mantem|ainda", t))
        return achadas, rede

    achadas, rede = procurar(texto)
    if rede and nova and any(map(levanta_restricao, re.split(r"(?<=[.!?])\s+|\n", nova))) and not procurar(nova)[1]:
        return None, False
    return " ".join(achadas) or None, rede


def aplicar_atualizacao(nova, lidos, modificado):
    """Muda os períodos lidos conforme a atualização. Devolve (se foi prolongado, até quando fica em aberto ou None).

    Só se muda a hora quando a atualização a diz com clareza. Se só disser que os trabalhos continuam, o corte fica
    em aberto, sem hora de fim, até um dia depois da última alteração do aviso: os SIMAR nem sempre avisam que acabou.
    """
    data = datetime.fromisoformat
    comecados = [p for p in lidos if data(p["inicio"]) <= modificado]
    if not comecados:
        return False, None
    atual = comecados[-1]
    fim = data(atual["fim"])
    t = limpar(nova)
    for frase in re.split(r"[.\n]+\s", t + " "):
        horas = re.findall(r"\b(?:pelas|ate as|cerca das|as) (\d{1,2})(?:h|:)(\d{2})?", frase)
        if horas and re.search(r"normaliz|conclu|restabelec|resolvid|termin", frase) and not re.search(r"\bdia \d", frase):
            h, m = horas[-1]
            novo = data(instante(fim.year, fim.month, fim.day, int(h) % 24, int(m or 0)))
            if novo <= fim:
                novo += timedelta(days=1)
            if novo - fim <= timedelta(hours=12):  # mais do que isso é uma hora antes do fim, não um prolongamento
                atual["fim"] = novo.isoformat()
                return True, None
            return False, None
    if re.search(r"\bprolong|\batras|\bcomplexidade|\bcontinua|mais tarde|(?:sem|nao temos).{0,20}previsao", t):
        ultima = modificado if fim < modificado < fim + timedelta(days=2) else fim
        return True, (ultima + timedelta(days=1)).isoformat()
    return False, None


def locais_das_ruas(texto, zonas):
    """Num aviso com várias localidades, diz em quais fica cada rua: {rua: [localidades]}.

    Um cabeçalho sozinho na linha ("FREGUESIA DE BUCELAS:") vale até ao seguinte, incluindo os bairros. Um com
    ruas à frente ("SACAVÉM: Rua A") só vale para essas ruas. As ruas sem localidade certa ficam de fora.
    """
    if len(zonas) < 2:
        return {}
    locais, incertas, geral, atual = {}, set(), [], []
    for linha in juntar_linhas(texto).split("\n"):
        ruas = ruas_em(linha)
        antes = re.split(rf"\b{TIPO_VIA}\s", linha, maxsplit=1, flags=re.I)[0].strip() if ruas else linha.strip()
        cabecalho = antes.endswith((":", "–", "-")) if ruas else bool(antes) and len(antes) < 90 and not antes.endswith((".", ",", ";"))
        if cabecalho:
            suas = [z for z in zonas_em(antes) if z in zonas]
            if not ruas and suas and not re.match(r"(?:locais|local|freguesias?) ?:|motivo|data|na sequencia", limpar(antes)):
                geral = suas
            atual = suas or geral
        for rua in ruas:
            if atual:
                locais[rua] = sorted(set(locais.get(rua, []) + atual))
            else:
                incertas.add(rua)
    return {rua: onde for rua, onde in locais.items() if rua not in incertas and len(onde) < len(zonas)}


def horarios_das_ruas(texto, publicado, lidos):
    """Quando um aviso tem vários períodos, diz quais são os de cada rua: {rua: [posições em `lidos`]}.

    Uma linha com data e horas vale para as ruas dela e das linhas seguintes, até haver outra. Se um horário
    não tiver ruas a seguir, o aviso está escrito de outra maneira e não se liga nenhuma. As ruas sem horário
    ficam de fora: a página manda ler o aviso, em vez de adivinhar.
    """
    if len(lidos) < 2:
        return {}
    def dentro(p):  # quando o período foi alargado, por o título dizer outras horas
        data = datetime.fromisoformat
        return [i for i, q in enumerate(lidos) if data(q["inicio"]) <= data(p["inicio"]) and data(p["fim"]) <= data(q["fim"])]
    horarios, atuais, com_ruas = {}, [], True
    for linha in juntar_linhas(texto).split("\n"):
        novos = [i for p in periodos(linha, publicado) for i in ([lidos.index(p)] if p in lidos else dentro(p))]
        if novos:
            if not com_ruas:
                return {}
            atuais, com_ruas = novos, False
        for rua in ruas_em(linha):
            if atuais:
                com_ruas = True
                horarios[rua] = sorted(set(horarios.get(rua, []) + atuais))
    if not com_ruas:
        return {}
    return horarios


def assunto(titulo):
    """Diz de que trata um aviso: "agua", "lixo", "outro" ou None (notícias, concursos, campanhas)."""
    t = limpar(titulo)
    if re.search(r"recolha de (?:residuos|monos|lixo)", t):
        return "lixo" if re.search(r"constrangimento|aviso|suspens|perturba|condicionad|greve", t) else None
    return "agua" if re.search(AVISO_AGUA, t) else "outro" if re.search(OUTRO_AVISO, t) else None


def ler_gerais(avisos, agora, qual):
    """Escolhe os avisos de um assunto ("lixo" ou "outro") que ainda valem."""
    escolhidos = []
    for aviso in avisos:
        titulo = texto_de(aviso["title"]["rendered"])
        if assunto(titulo) != qual or ler_aviso_agua(aviso):  # com uma restrição ao consumo, vai para os avisos de água
            continue
        texto = texto_de(aviso["content"]["rendered"])
        publicado = datetime.fromisoformat(aviso["date"]).replace(tzinfo=LISBOA)
        # Vale até ao último dia mencionado; sem datas, durante uma semana.
        ultimo = None
        for dia, mes in re.findall(rf"\b(\d{{1,2}}) de ({'|'.join(MESES)})\b", limpar(titulo + "\n" + texto)):
            try:
                data = datetime(publicado.year + (MESES[mes] < publicado.month - 6), MESES[mes], int(dia), tzinfo=LISBOA)
            except ValueError:
                continue
            ultimo = max(ultimo or data, data)
        if ultimo and "a partir de" in limpar(texto):  # só diz quando começa
            ultimo = max(ultimo, publicado + timedelta(days=2))
        fim = max(ultimo, publicado) + timedelta(days=1) if ultimo else publicado + timedelta(days=7)
        fim = fim.replace(hour=0, minute=0, second=0)
        if fim <= agora:
            continue
        t = limpar(titulo + "\n" + texto)
        motivo = ("greve" if "greve" in t else "Natal e Ano Novo" if "natal" in limpar(titulo)
                  else "mau tempo" if re.search(r"depressao|tempo severo|meteorolog", t) else None)
        escolhidos.append({"id": aviso["id"], "titulo": titulo, "link": aviso["link"], "publicado": publicado.isoformat(),
                           "motivo": motivo, "ultimo_dia": (fim - timedelta(days=1)).date().isoformat() if ultimo else None,
                           "fim": fim.isoformat(), "texto": texto})
    return escolhidos


def so_destas(ruas, valores):
    return {rua: valores[rua] for rua in ruas if rua in valores}


def ler_aviso_agua(aviso):
    """Lê um aviso de água, já acabado ou não. Devolve None se o aviso for de outro assunto."""
    titulo = texto_de(aviso["title"]["rendered"])
    texto = texto_de(aviso["content"]["rendered"])
    e_agua = assunto(titulo) == "agua"
    # Um "Aviso à população" pode trazer no texto uma restrição ao consumo.
    if not e_agua and not ler_consumo(separar_atualizacao(titulo, texto, datetime.fromisoformat(aviso["date"]).replace(tzinfo=LISBOA))[0],
                                      titulo + "\n" + texto, so_agua=True)[1]:
        return None
    texto = re.split(r"\nEstamos a trabalhar, todos os dias", texto)[0]
    publicado = datetime.fromisoformat(aviso["date"]).replace(tzinfo=LISBOA)
    modificado = datetime.fromisoformat(aviso.get("modified") or aviso["date"]).replace(tzinfo=LISBOA)
    nova, original, mostrar = separar_atualizacao(titulo, texto, publicado)
    lidos, diferentes = periodos_do_aviso(titulo, original, publicado)
    prolongado, aberto_ate = False, None
    data = datetime.fromisoformat
    for p in periodos(nova or "", publicado):  # um horário completo na atualização vale mais do que o original
        velhos = [q for q in lidos if data(p["inicio"]) < data(q["fim"]) and data(q["inicio"]) < data(p["fim"])]
        prolongado = prolongado or any(data(p["fim"]) > data(q["fim"]) for q in velhos)
        lidos, diferentes = sorted([q for q in lidos if q not in velhos] + [p], key=lambda q: data(q["inicio"])), False
    ruas, zonas, concluido = ruas_em(texto), zonas_do_aviso(titulo, texto), esta_concluido(mostrar or texto)
    consumo, da_rede = ler_consumo(nova, titulo + "\n" + texto, so_agua=not e_agua)
    horarios = horarios_das_ruas(original, publicado, lidos)
    if nova and not concluido and not prolongado:
        prolongado, aberto_ate = aplicar_atualizacao(nova, lidos, modificado)
    # A água pode voltar e continuar a não se poder beber. Uma semana depois da última
    # alteração ou do fim do corte, a página passa a dizer que a restrição é antiga e está por confirmar.
    restricao_ate = (max([modificado] + [data(p["fim"]) for p in lidos]) + timedelta(days=7)).isoformat() if da_rede else None
    return {
        "id": aviso["id"], "corte": "interrupcao no abastecimento" in limpar(titulo), "titulo": titulo,
        "link": aviso["link"], "publicado": publicado.isoformat(), "modificado": aviso.get("modified"),
        "zonas": zonas, "periodos": lidos, "horas_diferentes": diferentes,
        "ruas": ruas, "horarios": so_destas(ruas, horarios),
        "locais": so_destas(ruas, locais_das_ruas(texto, zonas)), "texto": texto,
        "concluido": concluido, "atualizacao": mostrar, "consumo": consumo, "restricao_ate": restricao_ate, "prolongado": prolongado, "aberto_ate": aberto_ate,
    }


def ler_programados(avisos, agora):
    """Escolhe os avisos programados que ainda não acabaram."""
    programados = []
    for lido in filter(None, map(ler_aviso_agua, avisos)):
        if lido["restricao_ate"]:
            pass  # fica enquanto não for levantada, mesmo com o corte acabado
        elif lido["periodos"]:
            if max(datetime.fromisoformat(f) for f in [p["fim"] for p in lido["periodos"]] + [lido["aberto_ate"]] if f) < agora:
                continue
        elif agora - datetime.fromisoformat(lido["publicado"]) > timedelta(days=7 if lido["corte"] else 3):
            continue  # sem data legível, só se mostra enquanto é recente; uma rotura resolve-se depressa
        programados.append(lido)
    return sorted(programados, key=lambda p: p["periodos"][0]["inicio"] if p["periodos"] else p["publicado"])


CAMPOS_GUARDADOS = ("id", "corte", "titulo", "link", "publicado", "modificado", "zonas", "ruas", "horarios", "periodos", "concluido", "prolongado", "aberto_ate")


def atualizar_programados(guardados, avisos):
    """Junta ao histórico os avisos de água com data legível, um registo por aviso, sem o texto.

    Um aviso alterado substitui o que estava guardado. Um que já não venha na lista fica como estava.
    """
    por_id = {g["id"]: g for g in guardados}
    for lido in filter(None, map(ler_aviso_agua, avisos)):
        registo = {campo: lido[campo] for campo in CAMPOS_GUARDADOS}
        if not registo["periodos"]:
            if registo["id"] not in por_id:
                continue
            registo["periodos"] = por_id[registo["id"]]["periodos"]  # a alteração tirou a data: fica a que se sabia
        por_id[registo["id"]] = registo
    return sorted(por_id.values(), key=lambda g: (datetime.fromisoformat(g["periodos"][0]["inicio"]), g["id"]))


def atualizar_historico(historico, cortes, agora, anterior=None, incompleta=False):
    """Abre, atualiza e fecha registos. O fim é a primeira verificação em que o corte já não aparece.

    `anterior` é a hora da verificação com sucesso antes desta: a última em que o corte ainda lá estava.
    Com uma leitura `incompleta` (há textos por interpretar) não se fecha nada: o corte que falta pode ser um
    deles. Guarda-se só quando foi visto pela última vez, para a duração não sair maior do que se sabe.
    """
    agora_iso = agora.isoformat(timespec="seconds")
    abertos = [r for r in historico if not r["desapareceu"]]
    por_casar = list(cortes)
    casados = []
    for exato in (True, False):  # primeiro os que têm a mesma previsão, depois os que a mudaram
        for corte in list(por_casar):
            for registo in abertos:
                if (registo["freguesia"], registo["zona"]) != (corte["freguesia"], corte["zona"]):
                    continue
                if exato and registo["previsoes"][-1] != corte["fim_previsto"]:
                    continue
                abertos.remove(registo)
                por_casar.remove(corte)
                casados.append((registo, corte))
                break
    for registo, corte in casados:
        if registo["previsoes"][-1] != corte["fim_previsto"]:
            # previsoes_em diz quando se viu cada previsão; nos registos antigos só se sabe a primeira.
            registo.setdefault("previsoes_em", [registo["visto_primeiro"]] + [None] * (len(registo["previsoes"]) - 1))
            registo["previsoes"].append(corte["fim_previsto"])
            registo["previsoes_em"].append(agora_iso)
        corte["previsoes"], corte["previsoes_em"] = list(registo["previsoes"]), registo.get("previsoes_em")
        corte["visto_primeiro"] = registo["visto_primeiro"]
        registo.pop("visto_ultimo", None)  # tinha deixado de se conseguir ler, mas voltou
    for registo in abertos:
        registo.setdefault("visto_ultimo", anterior or registo["visto_primeiro"])
        if not incompleta:
            registo["desapareceu"] = agora_iso
    for corte in por_casar:
        corte["visto_primeiro"] = agora_iso
        corte["previsoes"], corte["previsoes_em"] = [corte["fim_previsto"]], [agora_iso]
        historico.append({"freguesia": corte["freguesia"], "zona": corte["zona"], "zonas": corte["zonas"],
                          "visto_primeiro": agora_iso, "desapareceu": None,
                          "previsoes": [corte["fim_previsto"]], "previsoes_em": [agora_iso]})
    return historico


def juntar_historico(guardado, publicado):
    """Recupera o que foi publicado no site mas não chegou a ficar no repositório.

    O histórico só cresce: o publicado só serve se for a continuação do guardado.
    """
    def quem(r):
        return r["freguesia"], r["zona"], r["visto_primeiro"]

    def avanco(r):
        return bool(r["desapareceu"]), len(r["previsoes"]), r.get("visto_ultimo") or ""

    if [quem(r) for r in publicado[:len(guardado)]] != [quem(r) for r in guardado]:
        return guardado
    # As zonas do repositório ganham sempre, porque podem ter sido corrigidas.
    juntos = [dict(p, zonas=g["zonas"]) if avanco(p) > avanco(g) else g for g, p in zip(guardado, publicado)]
    return juntos + publicado[len(guardado):]


def e_texto(v):
    return isinstance(v, str) and bool(v)


def e_data(v):
    try:
        return datetime.fromisoformat(v).tzinfo is not None
    except (TypeError, ValueError):
        return False


def ou_nada(teste):
    return lambda v: v is None or teste(v)


def lista_de(teste):
    return lambda v: isinstance(v, list) and all(map(teste, v))


def com_campos(**campos):
    """Um objeto com estes campos, cada um a passar no seu teste. Pode ter outros."""
    return lambda v: isinstance(v, dict) and all(nome in v and teste(v[nome]) for nome, teste in campos.items())


def aviso_coerente(a):
    """As ruas de "horarios" e "locais" existem, e os horários apontam para períodos do aviso."""
    horarios, locais = a.get("horarios", {}), a.get("locais", {})
    return (ou_nada(e_data)(a.get("aberto_ate")) and ou_nada(e_data)(a.get("restricao_ate")) and ou_nada(e_texto)(a.get("consumo"))
            and ou_nada(e_texto)(a.get("atualizacao"))
            and isinstance(horarios, dict) and isinstance(locais, dict) and {*horarios, *locais} <= set(a["ruas"])
            and all(v and lista_de(lambda i: e_numero(i) and 0 <= i < len(a["periodos"]))(v) for v in horarios.values())
            and all(v and lista_de(e_texto)(v) for v in locais.values()))


def e_logico(v):
    return isinstance(v, bool)


def e_numero(v):
    return isinstance(v, int) and not isinstance(v, bool)


# Os campos que a página usa sem confirmar se existem. Se a página passar a usar outro, junte-o aqui.
e_periodo = com_campos(inicio=e_data, fim=e_data)
AVISO = dict(id=e_numero, titulo=e_texto, link=e_texto, publicado=e_data)
PROGRAMADO = dict(AVISO, corte=e_logico, concluido=e_logico, zonas=lista_de(e_texto), ruas=lista_de(e_texto),
                  periodos=lista_de(e_periodo))
GERAL = dict(AVISO, texto=e_texto, motivo=ou_nada(e_texto), ultimo_dia=ou_nada(e_texto), fim=e_data)
CORTE = dict(freguesia=e_texto, zona=e_texto, zonas=lista_de(e_texto), visto_primeiro=e_data)
dados_validos = com_campos(
    ativos=com_campos(verificado=ou_nada(e_data), erro=ou_nada(e_texto), por_ler=lista_de(e_texto),
                      cortes=lista_de(com_campos(**CORTE, texto=e_texto, fim_previsto=ou_nada(e_data)))),
    programados=com_campos(verificado=ou_nada(e_data), erro=ou_nada(e_texto),
                           avisos=lista_de(lambda v: com_campos(**PROGRAMADO, texto=e_texto)(v) and aviso_coerente(v))),
    lixo=lista_de(com_campos(**GERAL)), outros=lista_de(com_campos(**GERAL)))
historico_valido = lista_de(com_campos(**CORTE, desapareceu=ou_nada(e_data),
                                       previsoes=lambda v: bool(v) and lista_de(ou_nada(e_data))(v)))
programados_validos = lista_de(lambda v: com_campos(**PROGRAMADO)(v) and bool(v["periodos"]) and aviso_coerente(v))


def problemas(site=SITE):
    """Lista o que impede o site de ser publicado. Vazia se estiver tudo bem."""
    maus = []
    for nome, valido in (("dados", dados_validos), ("historico", historico_valido), ("programados", programados_validos)):
        caminho = site / f"{nome}.json"
        try:
            if not valido(json.loads(caminho.read_text("utf-8"))):
                maus.append(f"{nome}.json não tem a forma esperada")
        except FileNotFoundError:
            if nome == "dados":  # os históricos só existem depois do primeiro corte
                maus.append("falta o dados.json")
        except (OSError, ValueError, AttributeError, TypeError) as erro:
            maus.append(f"{nome}.json inválido: {erro}")
    if not maus:
        ficheiros = json.loads((site / "dados.json").read_text("utf-8")).get("calendarios") or {}
        if not ficheiros or not all((site / "calendario" / pasta / f).exists() for f in ficheiros.values() for pasta in ("", "en")):
            maus.append("faltam calendários")
    return maus


def juntar_publicados(pasta, site=SITE):
    """Junta aos ficheiros do repositório os que foram descarregados do site para `pasta`."""
    try:
        dados = json.loads((pasta / "dados.json").read_text("utf-8"))
    except (OSError, ValueError):
        dados = None
    if dados_validos(dados):
        gravar(site / "dados.json", dados)
    else:
        print("::warning::O dados.json publicado não existe ou é inválido: ignorado")

    def ler(caminho):
        try:
            dados = json.loads(caminho.read_text("utf-8"))
            return dados if isinstance(dados, list) else []
        except (OSError, ValueError):
            return []

    guardado = ler_json(site / "historico.json", [])
    juntos = juntar_historico(guardado, ler(pasta / "historico.json"))
    if juntos != guardado:
        gravar(site / "historico.json", juntos)
        print("::notice::Histórico recuperado do site publicado")
    programados = ler_json(site / "programados.json", [])
    por_id = {p["id"]: p for p in programados}
    for p in ler(pasta / "programados.json"):
        # Um aviso já conhecido só se troca se os SIMAR o tiverem alterado depois.
        if p["id"] not in por_id or (p.get("modificado") or "") > (por_id[p["id"]].get("modificado") or ""):
            por_id[p["id"]] = p
    if list(por_id.values()) != programados:
        gravar(site / "programados.json", sorted(por_id.values(), key=lambda g: (datetime.fromisoformat(g["periodos"][0]["inicio"]), g["id"])))
        print("::notice::Cortes programados recuperados do site publicado")


def acompanhar_por_ler(antes, por_ler, agora):
    """Diz há quanto tempo há avisos por interpretar e se está na altura de avisar (ao fim de 1 h, depois 1 vez por dia)."""
    if not por_ler:
        return {}
    desde = antes.get("por_ler_desde") or agora.isoformat(timespec="seconds")
    ultimo = antes.get("ultimo_alerta")
    alertar = (agora - datetime.fromisoformat(desde) >= timedelta(hours=1)
               and (not ultimo or agora - datetime.fromisoformat(ultimo) >= timedelta(days=1)))
    return {"por_ler_desde": desde, "alertar": alertar, "ultimo_alerta": agora.isoformat(timespec="seconds") if alertar else ultimo}


def descarregar(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; simar-avisos/0.1)"})
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        return resposta.read().decode("utf-8")


def ler_json(caminho, omissao):
    return json.loads(caminho.read_text("utf-8")) if caminho.exists() else omissao


def gravar(caminho, dados):
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", "utf-8")
    temporario.replace(caminho)


def nome_ficheiro(zona):
    return re.sub(r"[^a-z]+", "-", limpar(zona)).strip("-") + ".ics"


TEXTOS = {
    "pt": {"tudo": "Cortes de água: Loures e Odivelas", "concelho": "Cortes de água: concelho de {}", "zona": "Cortes de água: {}",
           "corte": "Corte de água: ", "falta": "Possível falta de água: ", "sem_zona": "ver aviso", "original": "",
           "horas": "O título e o texto do aviso dão horas diferentes. Confirme no site dos SIMAR.\n\n",
           "aberto": "Intervenção prolongada, sem previsão confirmada.\n\n"},
    "en": {"tudo": "Water outages: Loures and Odivelas", "concelho": "Water outages: municipality of {}", "zona": "Water outages: {}",
           "corte": "Planned water outage: ", "falta": "Possible water disruption: ", "sem_zona": "see notice",
           "original": "Original notice, in Portuguese:\n\n",
           "horas": "The notice's title and text give different times. Check the SIMAR website.\n\n",
           "aberto": "Work extended, with no confirmed end time.\n\n"},
}


def calendario(nome, avisos, lingua="pt"):
    """Um calendário iCalendar com os cortes programados."""
    textos = TEXTOS[lingua]
    sufixo = "" if lingua == "pt" else "-" + lingua

    def escapar(s):
        return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    def dobrar(linha):  # no máximo 75 octetos por linha, sem partir caracteres
        partes, atual = [], ""
        for c in linha:
            if len((atual + c).encode()) > 73:
                partes.append(atual)
                atual = ""
            atual += c
        return "\r\n ".join(partes + [atual])

    def utc(iso):
        return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//simar-avisos//PT", "X-WR-CALNAME:" + escapar(nome),
              "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for a in avisos:
        for n, p in enumerate(a["periodos"]):
            linhas += ["BEGIN:VEVENT", f"UID:simar-{a['id']}-{n}{sufixo}@simar-avisos", "DTSTAMP:" + utc(a["publicado"]),
                       "DTSTART:" + utc(p["inicio"]), "DTEND:" + utc(p["fim"]),
                       "SUMMARY:" + escapar(textos["corte" if a["corte"] else "falta"] + (", ".join(a["zonas"]) or textos["sem_zona"])),
                       "DESCRIPTION:" + escapar((textos["aberto"] if a.get("aberto_ate") else "") + (textos["horas"] if a.get("horas_diferentes") else "") + textos["original"] + a["texto"] + "\n\n" + a["link"]), "URL:" + a["link"], "END:VEVENT"]
    return "\r\n".join(map(dobrar, linhas + ["END:VCALENDAR"])) + "\r\n"


def gravar_calendarios(pasta, avisos):
    """Um ficheiro por localidade, união de freguesias e concelho, e um com tudo, em português e, na subpasta en, em inglês.

    Devolve {escolha na página: ficheiro}. O nome do ficheiro é igual nas duas línguas.
    """
    escolhas = {"": ("tudo", "", list(ZONAS), "todos.ics")}
    for concelho in ("Loures", "Odivelas"):
        zonas = [z for z in ZONAS if (z in DE_ODIVELAS) == (concelho == "Odivelas")]
        escolhas["c:" + concelho] = ("concelho", concelho, zonas, "concelho-" + nome_ficheiro(concelho))
    for zona in ZONAS:
        escolhas[zona] = ("zona", zona, [zona], nome_ficheiro(zona))
    for uniao, zonas in UNIOES.items():
        escolhas["f:" + uniao] = ("zona", uniao, zonas, "uniao-" + nome_ficheiro(uniao))
    ativos = [a for a in avisos if not a["concluido"]]
    for lingua, destino in (("pt", pasta), ("en", pasta / "en")):
        destino.mkdir(parents=True, exist_ok=True)
        for tipo, local, zonas, ficheiro in escolhas.values():
            # Sem localidade reconhecida, o aviso vai para todos os calendários.
            meus = [a for a in ativos if not a["zonas"] or set(a["zonas"]) & set(zonas)]
            nome = TEXTOS[lingua][tipo].format(local.replace(" e ", " and ") if lingua == "en" else local)
            (destino / ficheiro).write_bytes(calendario(nome, meus, lingua).encode())
    return {escolha: ficheiro for escolha, (_, _, _, ficheiro) in escolhas.items()}


def recolher(site=SITE, obter=descarregar, agora=None):
    agora = agora or datetime.now(LISBOA)
    agora_iso = agora.isoformat(timespec="seconds")
    dados = ler_json(site / "dados.json", {})
    dados.setdefault("ativos", {"verificado": None, "erro": None, "cortes": [], "por_ler": []})
    dados.setdefault("programados", {"verificado": None, "erro": None, "avisos": []})
    dados.setdefault("lixo", [])
    dados.setdefault("outros", [])
    dados.pop("localidades", None)
    dados["tentativa"] = agora_iso

    try:
        cortes, por_ler = ler_ativos(obter(URL_ATIVOS))
        historico = atualizar_historico(ler_json(site / "historico.json", []), cortes, agora,
                                        dados["ativos"]["verificado"], incompleta=bool(por_ler))
        gravar(site / "historico.json", historico)
        dados["ativos"] = {"verificado": agora_iso, "erro": None, "cortes": cortes, "por_ler": por_ler,
                           **acompanhar_por_ler(dados["ativos"], por_ler, agora)}
    except Exception as erro:  # rede, formato: a página avisa que não há confirmação
        dados["ativos"]["alertar"] = False
        dados["ativos"]["erro"] = f"{type(erro).__name__}: {erro}"
    try:
        publicados = json.loads(obter(URL_AVISOS))
        guardados = ler_json(site / "programados.json", [])
        novos = atualizar_programados(guardados, publicados)
        if novos != guardados:  # sem mudanças não se mexe no ficheiro, para não criar commits vazios
            gravar(site / "programados.json", novos)
        avisos = ler_programados(publicados, agora)
        lixo, outros = (ler_gerais(publicados, agora, qual) for qual in ("lixo", "outro"))
        dados["lixo"], dados["outros"] = lixo, outros
        dados["programados"] = {"verificado": agora_iso, "erro": None, "avisos": avisos}
    except Exception as erro:
        dados["programados"]["erro"] = f"{type(erro).__name__}: {erro}"

    # Mesmo que a leitura falhe: os calendários não ficam no repositório e, sem eles, quem os subscreveu
    # recebia um erro. Saem dos últimos avisos lidos com sucesso.
    dados["calendarios"] = gravar_calendarios(site / "calendario", dados["programados"]["avisos"])

    gravar(site / "dados.json", dados)
    return dados


def fontes_paradas(dados, agora, limite=timedelta(hours=1)):
    """Diz que fontes estão há demasiado tempo sem uma leitura com sucesso."""
    return [fonte for fonte in ("ativos", "programados")
            if not dados.get(fonte, {}).get("verificado")
            or agora - datetime.fromisoformat(dados[fonte]["verificado"]) > limite]


if __name__ == "__main__":
    if sys.argv[1:] == ["--verificar"]:  # usado no fim da tarefa do GitHub
        atuais = ler_json(SITE / "dados.json", {})
        paradas = fontes_paradas(atuais, datetime.now(LISBOA))
        for f in paradas:
            print(f"::error::Há mais de uma hora sem conseguir ler: {f}. {atuais.get(f, {}).get('erro') or ''}")
        alertar = atuais.get("ativos", {}).get("alertar")
        if alertar:
            print(f"::error::Há avisos por interpretar há mais de uma hora: {atuais['ativos']['por_ler']}")
        sys.exit(1 if paradas or alertar else 0)
    if sys.argv[1:] == ["--validar"]:  # antes de guardar e publicar
        maus = problemas()
        for mau in maus:
            print(f"::error::{mau}. O site fica como estava.")
        sys.exit(1 if maus else 0)
    if sys.argv[1:2] == ["--juntar"]:  # usado no início da tarefa do GitHub
        juntar_publicados(Path(sys.argv[2]))
        sys.exit(0)
    d = recolher()
    print(f"{len(d['ativos']['cortes'])} cortes ativos, {len(d['programados']['avisos'])} programados, "
          f"{len(d['lixo'])} sobre lixo, {len(d['ativos']['por_ler'])} por interpretar")
    erros = [d[f]["erro"] for f in ("ativos", "programados") if d[f]["erro"]]
    for e in erros:
        print("ERRO", e, file=sys.stderr)
    sys.exit(1 if erros else 0)
