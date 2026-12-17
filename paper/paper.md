---
title: "PRISM: extensible sidecar metadata and validation for research data"
tags:
  - research data management
  - metadata
  - validation
  - JSON schema
  - BIDS
  - psychology
authors:
  - name: Karl Koschutnig
    orcid: 0000-0001-6234-0498
    affiliation: "1"
  - name: Bernhard Weber
    orcid: 0000-0001-6598-7772
    affiliation: "2"
  - name: David Matischek
    orcid: 0009-0009-7882-4070
    affiliation: "2"
affiliations:
  - index: 1
    name: MRI-Lab Graz, Department of Psychology, University of Graz, Graz, Austria
  - index: 2
    name: Institute of Psychology, University of Graz, Graz, Austria
date: 17 December 2026
bibliography: paper.bib
---

# Summary

Research on human behavior is notoriously complex. A single testing session can generate survey responses, heart rate logs, eye-tracking records, and brain scans—all in different formats. On their own, raw data files rarely tell the whole story. A column of numbers from a questionnaire, for instance, is practically meaningless without knowing the exact question text, how response options were coded, which items were reverse-scored, or which language version was used.

The neuroimaging field addressed a similar challenge with the Brain Imaging Data Structure (BIDS) [@gorgolewski2016bids], which pairs data files with metadata (JSON sidecars), sets predictable file paths, and includes an official validator. However, BIDS relies on a centrally controlled vocabulary; if your study includes a novel measurement that the specification hasn't anticipated, there is no standardized way to describe it.

PRISM (Principled Research Information & Sidecar Model) builds on the strengths of BIDS and the FAIR data principles [@wilkinson2016fair], but opens up the vocabulary. In PRISM, file-naming rules, data modalities, and metadata contracts are built on flexible JSON schemas that any lab can extend. If you are using an unfamiliar instrument, you can describe and validate it immediately using a local template. Adding support for a new data type is straightforward: you provide a spreadsheet and a sample file, which are checked automatically and rolled into the broader specification. PRISM comes with a standalone validator, format converters, and PRISM Studio—a local app featuring both a graphical interface and a command-line tool. While its initial templates focus on psychological research, the underlying framework works across any scientific discipline.

# Statement of need

In practice, most behavioral data still relies on external codebooks—usually a stray spreadsheet or PDF listing question text, response options, and scoring rules. Because this documentation sits alongside the data rather than inside it, there’s no automated way to ensure it stays complete, up-to-date, or accurately reflects the recorded values. And since every lab uses its own custom layout, standard software tools can't reliably read them. Mismatches often pop up late, such as when a second analyst discovers that the recorded responses no longer match the original measurement scale.

While BIDS has successfully expanded across neuroimaging, adding formal extensions can take years. In the meantime, labs are constantly deploying new instruments, translations, short forms, and sensors that produce unstandardized data. Bringing imaging-grade rigor to these measurements requires two things. First, the description process needs to be open and flexible: labs should be able to document and validate a new instrument immediately, or propose a new modality through a brief, automated check. Second, dataset curation must be accessible to the researchers who actually collect the data, not just programmers. The tooling should take standard exports from Excel, CSV, SPSS, or survey platforms and guide users to a validated dataset through a straightforward graphical interface just as easily as through a script.

PRISM datasets remain fully valid BIDS datasets, simply declaring PRISM-specific metadata in `.bidsignore`. It is built for researchers, data stewards, and developers who need richer, machine-readable descriptions than a centralized standard can provide on its own.

# State of the field

Centralized lists—whether built into a standard's modality list or a curated database—are inherently bottlenecked. They work well enough for measurements that are already defined, but stall the moment researchers try something new. The core problem is scaling: centralized enumeration depends on maintainer bandwidth, not the actual variety of data being produced in the lab.

Even BIDS strays from its own design philosophy here. While imaging files get the full data-plus-sidecar treatment, the `phenotype/` directory falls back on a flat table with one row per participant. That layout quickly breaks down if an instrument is administered more than once across different sessions, runs, or variants. PRISM applies the sidecar model consistently: every single administration gets its own sidecar-described file, making the flat table an optional export rather than the bottleneck.

The closest existing effort is Psych-DS [@psychds], which pairs CSV files under `data/` with dataset-level JSON-LD metadata. However, Psych-DS focuses on broad dataset structure and file naming rather than enforcing a strict per-file or per-item contract, and it introduces a custom layout instead of staying compatible with BIDS. Meanwhile, DataLad [@halchenko2021datalad] handles dataset versioning and distribution without dictating file contents. PRISM integrates cleanly with DataLad, optionally tracking provenance for dataset updates and scoring recipes.

By standardizing the structure of a description while leaving its vocabulary open, PRISM eliminates unnecessary blockers. If you run into an unsupported instrument, a missing response option, or a novel measurement, you can fix it locally without waiting for upstream approval. True additions, like introducing an entirely new modality, simply follow a standard proposal path (outlined below).

# Software design

**Implementation.** PRISM is written in Python. The validation engine is published on PyPI as `prism-validator` (Python 3.10+), as a Docker image, and as a GitHub Action. It needs only `jsonschema`, `defusedxml`, and, for the optional BIDS pass, the official `bids-validator`, so it runs without the Studio stack (Figure 1). PRISM Studio (Python 3.14) is a local Flask application with a plain-JavaScript frontend; converters add `pandas` and readers for CSV, Excel, SPSS, R, and LimeSurvey archives. Every Studio action is a command-line command that Studio only triggers, and a parity test runs both on identical project copies and compares the files written.

![PRISM combines research data and schemas in one engine, creating and validating BIDS-compatible datasets through Studio or the command line.](prism_workflow.pdf)

**Workflow.** Importers turn surveys, participant tables, biometrics, physiology, biosamples, and environment data into sidecar-described files; recipes compute scores; exporters write CSV, SPSS, anonymized, and repository-ready packages.

**How validation works.** A run walks the dataset in four layers. *Structure*: file paths are matched against an entity grammar (allowed entities, order, suffixes, and extensions per modality). *Metadata*: every data file needs a JSON sidecar; sidecars are resolved through BIDS inheritance and validated against the modality's draft-07 JSON schema. *Content*: each value in a tabular file is checked against the sidecar's definition of its column (declared `Levels`, data type, numeric range), with `n/a` for missing data and instrument variants honoured. *Delegation*: with `--bids`, the official BIDS Validator runs over the same tree. Findings are errors or warnings, merged into one JSON report, with a non-zero exit status on errors.

**Rules live in data, not code.** Entity order, suffixes, extensions, and sidecar contracts are twelve versioned JSON schemas plus a rules file, six of them modalities, so adding a modality or a site-specific check means adding data: a new schema, a rules entry, or, for checks no schema can express, a Python module in the dataset's `validators/` directory, loaded as a plugin.

**Versions are pinned.** Each modality schema has its own version; `project.json` records the versions a project was authored under (`SchemaVersions`) and the term release (`TermsVersion`). New specification releases are downloaded without a Studio update (at most daily before a validation, or via `spec update`) but never change what a project uses: moving to a newer version is an explicit step that first re-validates the project's templates.

**The specification is a separate repository.** Schemas, the term registry, and the specification pages live in prism-specification (<https://github.com/MRI-Lab-Graz/prism-specification>) and are vendored into Studio as a hash-locked copy of a tagged release. A project's own additions (local terms and patches to an existing schema) stay in `code/specification/`, apply to that project's validation run only, and are treated as untrusted project data.

**Proposing a new modality.** Three routes cover three sizes of gap. A missing choice or measurement is a local term, valid immediately (`spec propose` shares it upstream). An instrument is a template in the project's library. A new kind of data, for example blood samples drawn alongside MRI, is proposed with `modality propose` or Studio's Propose page from a one-sheet workbook (name, suffix, extensions, columns) and a sample file. The check confirms that name and suffix are free in PRISM and BIDS; the tool writes the schema, an example sidecar, a test dataset, documentation, and registration instructions for a maintainer, and continuous integration fails when a registered modality lacks its documentation.

**Meaning travels as IDs.** Instruments, items, biometric measures, biosamples, and participant columns carry stable, resolvable IDs (`Term`, e.g. `prism:grip-strength.left`). Links to some thirty external vocabularies (among them SNOMED CT, LOINC, and ChEBI) live in a separate `mappings/` layer that can be corrected without a new schema version or any change to data files; columns that are not official terms produce notes, never errors.

**Nothing is written without a preview.** `--fix` repairs common issues and, with `--dry-run`, only reports; converters preview their output and report conflicts instead of overwriting. Participant data stays local: the only network calls download schemas and terms, and the opt-in environmental enrichment.

**Library and testing.** The bundled library is the psychology instance of the model, not the model itself: 23 questionnaire templates, one biometrics and one biosample template, and about 110 shared terms. About 7,900 test functions in more than 770 modules run in continuous integration with static analysis (`ruff`, `mypy`). A seeded generator builds a synthetic dataset of 59 deliberately hostile cases (for example session labels `ses-1`, `ses-01`, and `ses-pre`, which must stay distinct), whose documented outcomes 51 tests assert.

# Research impact statement

PRISM was built for, and used to prepare, the mixed-modality Austrian
NeuroCloud dataset *Creativity: a (white) matter of connectivity*
[@koschutnig2026creativity], whose metadata record names PRISM Studio as its
creation tool; the Austrian NeuroCloud (ANC) repository, which holds the CoreTrustSeal,
officially accepts PRISM-formatted datasets in its data format requirements
(<https://handbook.anc.plus.ac.at/terms/data_format_requirements/>). Beyond the developers' group, PRISM is used by the Department of
Biological Psychology at the University of Graz and by colleagues at the
University of Salzburg. It was presented to the Austrian research-data community
at CLARIAH-AT's *Tag der guten Daten 2026* (Graz, February 2026), and a graduate
seminar, *PRISM in Research Practice: Data Validation for Psychological Studies*
(PSY.91C), runs in the winter semester 2026/27, alongside hands-on workshops at
the institute. Issues from users outside the core team are tracked openly and addressed in releases. The repository provides tagged, archived releases
[@prism_software] (currently 1.27.1), cross-platform builds,
workshop materials, and example datasets.

# Conflict of interest

The authors declare no competing interests.

# AI usage disclosure

Code, tests, and documentation were developed with AI coding assistants, mainly Claude Code with Anthropic's Claude models and occasionally GitHub Copilot; the same tools helped draft this manuscript. AI-assisted commits carry `Co-Authored-By` trailers. The authors made every software-design and framing decision and reviewed the manuscript. The software was not read line by line; its correctness rests mainly on test-first development and automated tests in continuous integration. The authors accept full responsibility for the software and this paper. Details: `docs/AI_USAGE.md`.

# Acknowledgements

The authors thank the MRI-Lab Graz community for testing, issue reports, and
feedback, and the BIDS community for the standard on which PRISM builds.

# References
