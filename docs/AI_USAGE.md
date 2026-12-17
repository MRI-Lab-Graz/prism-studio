# AI Usage Statement

PRISM Studio is developed with the help of AI coding assistants. This page
says what they did and what they did not do.

## Who decides

The ideas, the design and the review are human work. Karl Koschutnig
(project lead) conceived PRISM and PRISM Studio, decides what the software
does and how it is built (architecture, data model, specification, user
interface, scope). He sets the tasks, reads the results and decides what is
merged into `main`. He does not read every line of AI-written code in detail;
that is more than one person can do for a project of this size (see
Safeguards).

## What the AI tools did

Since September 2025 most of the code, tests and documentation were written
with AI coding assistants, mainly Claude Code (Anthropic) with the Claude
models Sonnet 5.5, Sonnet 5, Opus 5.5, Opus 4.5, 4.6 and 5, plus smaller use of
Haiku and Fable. GitHub Copilot was used occasionally. The same tools helped
draft the manuscript. They worked on tasks set by the project lead, who
checked, corrected or rejected their output.

Commits made with AI assistance carry a `Co-Authored-By` trailer naming the
model, so the extent of use can be read from the git history, for example with
`git log --grep "Co-Authored-By: Claude"`. Early work may name fewer models.

## Safeguards

- Correctness rests mainly on automated checks, not on line-by-line human
  reading: new features and bug fixes are written test-first, and the test
  suite and the validator checks run in continuous integration.
- Before a branch is merged, AI-assisted code reviews and an over-engineering
  audit are run on it, and the project lead reviews the outcome.
- Specification and design decisions are made by the project lead and
  contributors; contributions from other people are reviewed by the project
  lead.
- The authors accept full responsibility for the software, the
  documentation and the paper.

## About `CLAUDE.md`

The [`CLAUDE.md`](https://github.com/MRI-Lab-Graz/prism-studio/blob/main/CLAUDE.md)
file in the repository holds the project's rules for the AI assistant: which
architecture to follow, that tests come first, and which past mistakes not
to repeat. These rules were written from the project lead's decisions; the
file instructs the tool, it does not record work done by it.
