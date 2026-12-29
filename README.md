# Synapse Library · v1.0.0-rc.4

![Synapse Library mark](synext/mark.svg)

**First public pre-release · Source-available · LicenseRef-MITNC-1.0**

Project: Lan (蓝) · AI-assisted development.

[简体中文](README.zh-CN.md) · [First run](QUICKSTART.md) · [Moving a collection](MIGRATION.md) · [Client protocols](AI.md) · [Test record](ACCEPTANCE.md) · [Security](SECURITY.md)

An offline, independent knowledge library for one trusted local operator: lossless storage and compression, backup and recovery, versioned knowledge and evidence, withdrawal, migration and upgrade, a human graphical workbench, and individually scoped AI identities and read/write grants. Lightweight indexed or on-demand retrieval runs locally without reliance on the original development team’s account or a paid AI service. Keep evidence, time, context, dependencies, contradictions and corrections alongside records. Search in Chinese or English. Take a complete KCR backup before changing machines or software. The local web interface is in Chinese. The installation and migration guide includes English instructions.

## Try it

Use a fresh extract and Python 3.10+ with SQLite, FTS5 and zlib. Python 3.12 was used for the main acceptance run. No runtime pip packages, model, GPU, external account or network download are required.

```sh
python -B verify13.py --clean
python -B -X utf8 -m synext.desk
```

The first command checks the source inventory and runs synthetic tests. Use a writable copy. The second opens a local session. In the migration centre, explicitly create a test library or select a verified source. Closing the tab leaves the process running. Use the footer button to stop it. The optional command `python build.py` builds the offline entry points in dist/. A build creates files, so use --clean only on a fresh extract.

The desktop uses a stable catalogue at `~/SynapseLibrary`. Each collection has its own directory, identity and database. Keep original databases and backups in separate protected locations. Only approved local paths and authenticated backups should be opened. Backups are readable by anyone with file access.

## Scope

The full-text index is compared to a fresh replay by term, document, column and position during strict export. Incremental backups still require full trial recovery. The read-only model connector requires explicit host binding. Structured retrieval, bounded phrase matching and experimental rules have limited scope. No live language model, general understanding, autonomous self-improvement or physical power-loss guarantee is claimed.

[Licence](LICENSE) · [Third-party notices](THIRD_PARTY.md) · [Release notes](RELEASE.md). The MIT + NO CLAUDE License v1.0 retains its original exclusions; it is not standard MIT or OSI-approved open source. This is a release candidate, not the complete S.Y.N.A.P.S.E. AI core. Windows 11, ARM64, macOS, physical power-loss durability and cross-physical-disk migration remain unverified. GitHub private vulnerability reporting is enabled; independent end-to-end delivery and cross-account isolation have not been tested.

## Using a local AI client

With Python installed, open `Start.py` or the Windows launcher in `dist`. Once a library is active, use **AI 接入与权限**. Start with an expiring read grant. A second interface, [SYN-AUTH/1](API.md), supports individually authorised writes, verification requests and reversible history. Keep tokens outside prompts. Owners must confirm grants, backups and library switches. Each AI submission remains a candidate until independent review. Changing libraries invalidates the grants. Read the [operator and integration guide](QUICKSTART.md) first.

For an offline functional check including the local HTTP service, run `python -B verify13.py --clean --http` in a newly extracted directory. Optional browser tooling is separate. The reviewed source list and all package checks are documented in [ACCEPTANCE.md](ACCEPTANCE.md).
