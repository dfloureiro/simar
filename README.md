<div align="center">

<img src="site/icone.svg" width="112" alt="">

# SIMAR

**Cortes de água e falhas na recolha de lixo em Loures e Odivelas**

[![Recolha de avisos](https://github.com/dfloureiro/simar/actions/workflows/recolher.yml/badge.svg)](https://github.com/dfloureiro/simar/actions/workflows/recolher.yml)

**Português** · [English](README.en.md)

### [Abrir o site →](https://dfloureiro.github.io/simar/)

<img src="imagens/computador.png" height="420" alt="O site num computador: estado dos cortes, mapa das freguesias e lista de avisos">
&nbsp;
<img src="imagens/telemovel.png" height="420" alt="O site num telemóvel, em modo escuro">

</div>

> [!NOTE]
> Esta página **não é oficial** e não pertence aos SIMAR. Para falta de água, ligue ao piquete: **219 848 500**.

## O que mostra

- 🚱 **Cortes a decorrer**, com a hora prevista para o fim
- 🗓️ **Cortes programados**, com procura por rua e calendário para o telemóvel
- 🗺️ **Mapa** das freguesias dos dois concelhos
- 🗑️ **Falhas na recolha de lixo**, por greve, mau tempo ou feriados
- 📊 **Histórico** das avarias e dos cortes programados em cada zona, e números sobre as avarias

Em português e inglês. A localidade e a língua que escolher ficam guardadas só no seu browser.

## Como funciona

Não há servidor. De 15 em 15 minutos, uma [tarefa do GitHub](.github/workflows/recolher.yml) lê os avisos dos SIMAR, atualiza os dados e publica o site no GitHub Pages.

| Ficheiro | Para que serve |
| --- | --- |
| [`recolher.py`](recolher.py) | Lê as [interrupções não programadas](https://www.simar-louresodivelas.pt/index.php/roturas-com-texto) e os avisos publicados pelos SIMAR |
| [`site/index.html`](site/index.html) | O site, num só ficheiro |
| [`site/historico.json`](site/historico.json) | Quando cada corte por avaria entrou e saiu da lista dos SIMAR |
| [`site/programados.json`](site/programados.json) | Os cortes programados que os SIMAR anunciaram, desde 2023 |
| `site/dados.json` e `site/calendario/` | Estado atual e calendários, gerados em cada recolha |

### Em caso de dúvida, o site di-lo

- Sem uma leitura com sucesso há mais de 90 minutos, avisa que não tem confirmação, em vez de dizer que não há cortes.
- Um aviso que não consiga interpretar é mostrado tal como está.
- Um corte sem localidade reconhecida aparece a toda a gente.

### A ter em conta

- As localidades, ruas e datas vêm de texto livre, por isso a leitura pode falhar com um formato novo.
- A duração de um corte é o tempo que esteve na lista dos SIMAR, que pode ser diferente do tempo sem água.
- Dos cortes programados só se sabe o que foi anunciado, não quando a água voltou.
- Os números só contam cortes por avaria e aparecem a partir de 5 já terminados.
- O GitHub pode atrasar ou saltar recolhas.

## Correr no seu computador

Só precisa de Python 3.11 ou mais recente.

```bash
python3 recolher.py
python3 -m http.server 8000 --directory site
```

Depois abra <http://localhost:8000>. Para correr os testes automáticos:

```bash
python3 -m unittest discover testes
python3 -m unittest discover testes_browser  # precisa do Google Chrome
```

## Ajudar

Encontrou um erro ou tem uma ideia? [Abra uma issue](https://github.com/dfloureiro/simar/issues).

## Apoiar

Se este site lhe for útil, pode apoiar o meu trabalho no Liberapay:

<a href="https://liberapay.com/dfloureiro/donate"><img alt="Doar através do Liberapay" src="https://liberapay.com/assets/widgets/donate.svg"></a>

## Créditos

Avisos: [SIMAR de Loures e Odivelas](https://www.simar-louresodivelas.pt/). Limites das freguesias: © colaboradores do [OpenStreetMap](https://www.openstreetmap.org/copyright).

## Licença

© 2026 Diogo Loureiro. Todos os direitos reservados. O código está visível por transparência. Se o quiser usar, [fale comigo](https://github.com/dfloureiro/simar/issues).

Isto não abrange os avisos, que são dos SIMAR, nem os limites das freguesias, que vêm do OpenStreetMap com a [licença ODbL](https://opendatacommons.org/licenses/odbl/).
