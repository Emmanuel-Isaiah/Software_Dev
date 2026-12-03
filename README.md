# Software_Dev

[![ci](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml/badge.svg)](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml)

Software projects and portfolio site of **Emmanuel Isaiah**, a software engineer focused on data and backend systems,
based in Waterloo, Ontario.

**Portfolio:** https://emmanuel-isaiah.github.io/Software_Dev/

| Project | What it is | Stack |
|---|---|---|
| [`recon-web/`](recon-web) | Browser app that reconciles a report against its source extract. [Live demo](https://emmanuel-isaiah.github.io/Software_Dev/recon-web/) | JavaScript, Node test runner |
| [`delivery-kpi-api/`](delivery-kpi-api) | REST API that tracks shipments and reports on-time delivery KPIs by carrier | Python, FastAPI, SQLAlchemy, Pydantic, Docker |
| [`rowguard/`](rowguard) | CLI and library that validates CSV extracts against YAML rules | Python, PyYAML, pytest |

Each folder has its own README with setup steps. All three are tested on every push by
[`.github/workflows/ci.yml`](.github/workflows/ci.yml).

The portfolio site itself (`index.html`, `styles.css`, `img/`) is hand-written HTML and CSS served by GitHub Pages
from the root of this repo.
