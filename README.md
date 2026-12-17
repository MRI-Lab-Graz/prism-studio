<p align="center">
	<picture>
		<source media="(prefers-reduced-motion: reduce)" srcset="docs/img/prism_logo.png">
		<img src="docs/img/prism_logo_animated.webp" alt="PRISM Logo" width="560">
	</picture>
</p>

<h1 align="center">PRISM Studio</h1>

<p align="center"><strong>Principled Research Information & Sidecar Model</strong></p>

<p align="center">
	<img src="https://img.shields.io/badge/python-3.14-blue" alt="Python 3.14">
	<img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey" alt="Platform">
	<img src="https://img.shields.io/badge/BIDS-compatible-green" alt="BIDS compatible">
	<a href="https://prism-studio.readthedocs.io/en/latest/ONTOLOGY_READY.html"><img src="https://img.shields.io/badge/ontology-ready-blueviolet" alt="Ontology-ready"></a>
	<a href="https://doi.org/10.5281/zenodo.22809100"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.22809100.svg" alt="DOI"></a>
</p>

PRISM pairs every research data file with a JSON sidecar that explains it —
item wordings, response options, units, scoring — organized by subject,
session, and modality. Modalities, file-naming rules, and sidecar contracts
are JSON schemas, so the model extends to new instruments without code
changes, while staying compatible with standard BIDS tooling. PRISM is not
about one kind of data: it describes and enriches whatever a study collects.
It currently ships modalities for surveys, biometrics, physiology, biosamples
and environment data. **PRISM Studio** is the local web and CLI tool that
applies the model to validation, conversion, enrichment, and dataset
management.

**Missing a modality?** PRISM is open and dynamic: propose a new modality or a
new filename suffix with a short workbook and a synthetic sample, and it can ship
in the next release. See the
[proposal workflow](https://prism-studio.readthedocs.io/en/latest/MODALITY_WORKFLOW.html)
(or `docs/MODALITY_WORKFLOW.md`).

Full documentation, including a complete install and usage guide, is on
[ReadTheDocs](https://prism-studio.readthedocs.io). This README covers the
essentials to get running.

## Core Features

- Dataset validation and conversion
- PRISM Studio web interface, plus CLI workflows for terminal users
- Sidecar metadata for every modality (surveys, biometrics, physiology,
  biosamples, environment), not for questionnaires alone
- Local-first operation (data stays on your machine; the only exception is
  optional, off-by-default environment enrichment, which sends coordinates
  and dates — never participant data — to a public weather service)

## Feature Scope

| Tier | Meaning | Examples |
|------|---------|----------|
| **Core loop** | The primary supported workflow; breaking changes here get release notes and migration guidance. | Data conversion, dataset validation, DataLad-tracked provenance for mutations and recipe scoring, entity/filename rules ([`entities.schema.json`](docs/specs/entities.md)) |
| **Supported** | Deliberately-scoped bridges and integrations; stable, but intentionally narrower than the core loop. | BIDS `phenotype/` export/import bridge (lossy by design — see [ROADMAP.md](ROADMAP.md) Phase 1), recipe/derivative scoring |
| **Experimental** | Works, but has known rough edges or limited validation; use with care and report issues. | The Type-7 multiplexed decoder in the Varioport physio converter (flagged "QC required" in code) |

See [ROADMAP.md](ROADMAP.md) for the reasoning behind each scope decision.

The [Austrian NeuroCloud (ANC)](https://anc.plus.ac.at/) (CoreTrustSeal-certified)
officially accepts PRISM-formatted datasets alongside plain BIDS — see the
[data format requirements](https://handbook.anc.plus.ac.at/terms/data_format_requirements/).

## Installation

The installer uses Python 3.14. `install.sh` checks this automatically and, if your default
`python3` is another version, uses `uv` to find or install 3.14 for you — no manual Python install needed.

### Installer (recommended)

```bash
bash install.sh          # macOS/Linux
install.cmd               # Windows — double-click, or run from any shell
```

Get the code from the latest
[Release](https://github.com/MRI-Lab-Graz/prism-studio/releases) (the
**Source code** download) or with `git clone`. The installer creates a virtual
environment, installs the dependencies, and adds a **PRISM Studio** desktop
shortcut. It runs on your own machine, so it works on any Linux distribution
and needs no code signing. See the
[installation guide](https://prism-studio.readthedocs.io) for Windows
execution-policy notes and other platform-specific details. On Windows,
extract the ZIP first (don't run `install.cmd` from inside it).

### Pre-built binaries (no installation step)

Download the latest release for your platform from the
[Releases page](https://github.com/MRI-Lab-Graz/prism-studio/releases).

| Platform | Binary |
|----------|--------|
| macOS (Apple Silicon) | `prism-studio-macOS-AppleSilicon.zip` |
| Windows | `prism-studio-Windows.zip` |
| Linux | `prism-studio-Linux.zip` |

The binaries are not code-signed yet, so your OS may warn on first launch. Check that a
download is the one our build produced:

```bash
shasum -a 256 -c SHA256SUMS --ignore-missing      # Linux/macOS (Windows: Get-FileHash)
gh attestation verify prism-studio-Linux.zip --repo MRI-Lab-Graz/prism-studio
```

macOS: if Gatekeeper blocks the first launch, run `Prism Studio Installer.app`
from the extracted folder (fallback: `Open Prism Studio.command`). If Windows 11
**Smart App Control** blocks a download, see the guide's Troubleshooting
section; the installer above avoids both warnings.

## Quick Usage

After setup, activate the virtual environment (`source .venv/bin/activate`)
and run:

```bash
python prism-studio.py                    # Studio web app -> http://127.0.0.1:5001
python prism.py /path/to/dataset          # Validator (CLI)
python prism_tools.py --help              # Other tools (CLI)
```

**Use a Chromium-based browser** (Chrome, Edge, Brave) for Studio — Safari can
be noticeably slower for local apps like this, especially with iCloud Private
Relay enabled.

A slim Docker image with just the validation engine is also published on
every release (`ghcr.io/mri-lab-graz/prism-validator`), with a matching
GitHub Action — see the [documentation](https://prism-studio.readthedocs.io)
for both.

## Documentation

Full documentation is on [ReadTheDocs](https://prism-studio.readthedocs.io).

## AI usage

Most of the code was written with AI coding assistants (mainly Claude Code);
the ideas, design and decisions are human work, and correctness rests mainly on
the automated test suite. AI-assisted commits carry a `Co-Authored-By`
trailer. See the [AI usage statement](docs/AI_USAGE.md).

## Report an Issue

Use the `Issues` tab to report bugs or request features:
`https://github.com/MRI-Lab-Graz/prism-studio/issues`

Include these details so we can reproduce quickly:
- Your OS and Python version
- The exact command you ran
- The full error message or screenshot
- A small dataset example (if possible)

## Citation

If you use PRISM, please cite it — see `CITATION.cff` for metadata, or use the
DOI directly: [10.5281/zenodo.22809100](https://doi.org/10.5281/zenodo.22809100)
(always resolves to the latest release). A companion paper has been submitted
to JOSS; see [`paper/paper.md`](paper/paper.md) in the meantime.

## License

Copyright (C) 2026 PRISM contributors. The software is licensed under the GNU Affero General Public
License v3.0, see `LICENSE`; it was relicensed to AGPL-3.0 on 2026-02-06 with the consent of all
contributors (see `RELICENSE_AGREEMENT.md`).

**The bundled instrument library is content, not code, and AGPL-3.0 does not
apply to it.** The survey templates under `official/library/survey/` are a demonstration
template and the DASS; each carries its terms in its `Study.License` field. Other
instruments are used through your own library (`globalLibraryRoot` or
`personalLibraryPath` in the settings). See
[`official/library/NOTICE.md`](official/library/NOTICE.md) for provenance, terms and what you must check before
using an instrument.

**The PRISM specification is vendored from its own repository and is not AGPL-3.0.** The modality
schemas (`app/schemas/`, except `project`, `recipe.survey`, `tool-limesurvey`, `instrument-registry` and
`citation_cff/`), the term registry (`official/library/terms/`) and the specification pages
(`docs/specs/`, except `project.md`) are licensed CC BY 4.0; the check scripts in `scripts/specification/`
are MIT. See [`app/schemas/PRISM_SPECIFICATION_LICENSE`](app/schemas/PRISM_SPECIFICATION_LICENSE) and
[prism-specification](https://github.com/MRI-Lab-Graz/prism-specification).
