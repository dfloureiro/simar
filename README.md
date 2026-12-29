# SIMAR (protótipo)

**Site:** <https://dfloureiro.github.io/simar/>

Página que mostra os avisos dos SIMAR para os concelhos de Loures e Odivelas: cortes de água, por localidade, e falhas na recolha de lixo. **Não é oficial** e não pertence aos SIMAR.

## Experimentar

```bash
python3 recolher.py
python3 -m http.server 8000 --directory site
```

Depois abra <http://localhost:8000>. Só precisa de Python 3.11 ou mais recente. Para correr os testes: `python3 -m unittest discover testes`.

## Como funciona

- `recolher.py` lê duas fontes dos SIMAR: a página de [interrupções não programadas](https://www.simar-louresodivelas.pt/index.php/roturas-com-texto) e os avisos publicados, de onde tira os cortes programados e as falhas na recolha de lixo.
- `site/dados.json` tem o estado atual. `site/historico.json` guarda quando cada corte apareceu e desapareceu da lista dos SIMAR.
- `site/calendario/` tem um calendário de cortes programados por localidade, para subscrever no telemóvel. É gerado em cada recolha.
- `site/index.html` mostra tudo, sem servidor. O mapa usa os limites das freguesias do OpenStreetMap, simplificados. A localidade escolhida fica só no browser.
- `.github/workflows/recolher.yml` faz a recolha de 15 em 15 minutos e publica no GitHub Pages.

## Regras

- Se a última leitura com sucesso tiver mais de 90 minutos, a página diz que não tem confirmação, em vez de dizer que não há cortes.
- Um aviso que não se consiga interpretar é mostrado tal como está. Sem localidade reconhecida, aparece a toda a gente.

## Limitações

- As localidades e datas vêm de texto livre. A leitura pode falhar com um formato novo.
- Ainda não se sabe o que a página dos SIMAR mostra quando não há nenhum corte.
- As estatísticas só contam os cortes por avaria e só aparecem com 5 ou mais já terminados. As durações com falhas longas na recolha ficam de fora.
- A duração de um corte é o tempo que esteve na lista dos SIMAR, não o tempo real sem água.
- O GitHub pode atrasar ou saltar recolhas, e suspende-as em repositórios públicos sem atividade durante 60 dias.
