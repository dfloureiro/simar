<div align="center">

<img src="site/icone.svg" width="112" alt="">

# SIMAR

**Water outages and waste collection disruptions in Loures and Odivelas, Portugal**

[![Notice collection](https://github.com/dfloureiro/simar/actions/workflows/recolher.yml/badge.svg)](https://github.com/dfloureiro/simar/actions/workflows/recolher.yml)

[Português](README.md) · **English**

### [Open the site →](https://dfloureiro.github.io/simar/?lang=en)

<img src="imagens/computador-en.png" height="420" alt="The site on a computer: outage status, parish map and list of notices">
&nbsp;
<img src="imagens/telemovel-en.png" height="420" alt="The site on a phone, in dark mode">

</div>

> [!NOTE]
> This page is **not official** and does not belong to SIMAR, the local water and waste service. If you have no water, call their emergency line: **+351 219 848 500**.

## What it shows

- 🚱 **Current outages**, with the expected end time
- 🗓️ **Planned outages**, with a street search and a calendar for your phone
- 🗺️ **Map** of the parishes in both municipalities
- 🗑️ **Waste collection disruptions** caused by strikes, bad weather or public holidays
- 📊 **History** of unplanned and planned outages in each area, and figures for the unplanned ones

Available in Portuguese and English. SIMAR's own notices stay in Portuguese. Your location and language are stored only in your browser.

## How it works

There is no server. Several times an hour, a [GitHub workflow](.github/workflows/recolher.yml) reads SIMAR's notices, updates the data and publishes the site to GitHub Pages.

| File | Purpose |
| --- | --- |
| [`recolher.py`](recolher.py) | Reads the [unplanned outages](https://www.simar-louresodivelas.pt/index.php/roturas-com-texto) and the notices published by SIMAR |
| [`site/index.html`](site/index.html) | The site, in a single file |
| [`site/historico.json`](site/historico.json) | When each unplanned outage entered and left SIMAR's list |
| [`site/programados.json`](site/programados.json) | The planned outages SIMAR has announced since 2023 |
| `site/dados.json` and `site/calendario/` | Current status and calendars, generated on every run |

### When in doubt, the site says so

- With no successful reading for over 90 minutes, it says it has no confirmation instead of claiming there are no outages.
- A notice it cannot interpret is shown as it is.
- An outage with no recognised location is shown to everyone.

### Keep in mind

- Locations, streets and dates come from free text, so reading can fail if the format changes.
- The length of an outage is the time it spent on SIMAR's list, which may differ from the time without water.
- For planned outages, only the announcement is known, not when the water came back.
- The figures only count unplanned outages and appear once at least 5 have ended.
- GitHub may delay or skip runs.

## Run it on your computer

You only need Python 3.11 or later.

```bash
python3 recolher.py
python3 -m http.server 8000 --directory site
```

Then open <http://localhost:8000>. To run the automated tests:

```bash
python3 -m unittest discover testes
python3 -m unittest discover testes_browser  # needs Google Chrome
```

## Help

Found a mistake or have an idea? [Open an issue](https://github.com/dfloureiro/simar/issues), in Portuguese or English.

## Support

If this site is useful to you, you can support my work on Liberapay:

<a href="https://liberapay.com/dfloureiro/donate"><img alt="Donate using Liberapay" src="https://liberapay.com/assets/widgets/donate.svg"></a>

## Credits

Notices: [SIMAR de Loures e Odivelas](https://www.simar-louresodivelas.pt/). Parish boundaries: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.

## License

© 2026 Diogo Loureiro. All rights reserved. The code is visible for transparency. If you would like to use it, [get in touch](https://github.com/dfloureiro/simar/issues).

This does not cover the notices, which belong to SIMAR, or the parish boundaries, which come from OpenStreetMap under the [ODbL license](https://opendatacommons.org/licenses/odbl/).
