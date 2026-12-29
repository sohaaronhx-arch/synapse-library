# Third-party notices and provenance

The source package contains the Synapse Library Python modules, local HTML, CSS, JavaScript, launchers and synthetic tests. It uses no bundled Python interpreter, SQLite engine, operating-system libraries, web fonts, models or third-party JavaScript runtime. No third-party pip packages are required for normal operation.

| External component | Purpose | Upstream notice |
|---|---|---|
| CPython 3.10+ and standard library | Runtime including sqlite3, zlib and hashlib | [Python licence and incorporated notices](https://docs.python.org/3/license.html) |
| SQLite with FTS5 | Storage and full text | [SQLite copyright and public-domain statement](https://sqlite.org/copyright.html) |
| zlib | Compression through Python | [zlib notice](https://zlib.net/zlib_license.html) |
| setuptools 77+ | Optional wheel build | [MIT](https://github.com/pypa/setuptools/blob/main/LICENSE) |
| Node.js 18+ | Optional simulated DOM test | [Node and component notices](https://github.com/nodejs/node/blob/main/LICENSE) |
| Playwright for Python and Chromium | Optional real browser test | [Apache 2.0](https://github.com/microsoft/playwright-python/blob/main/LICENSE) and [Chromium notices](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) |

The installed runtime and linked libraries retain their own terms and notices. Nothing here re-licenses them. Keep their matching notices if building a future distribution that includes them. This package ships none of these components.

The project licence text is the exact upstream [MITNC-1.0 file](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE). Its original copyright line refers to the upstream text. This does not attribute the project's code to that upstream organisation. Project attribution: Lan (蓝), with AI-assisted development. The project owner authorises publication under MITNC-1.0 to the extent of rights held; this statement is not an independent legal determination of all contributor rights. No alternate licence is offered.

本候选包仅含图书馆源码、界面、启动脚本和合成测试。运行时与可选工具由本机提供，各自沿用上游授权。项目署名 Lan（蓝），AI 辅助研发。负责人已授权在其有权许可的范围内按 MITNC-1.0 发行；不代表独立的逐项权属鉴定。许可证原文及排除条款均已保留。

The book and bookmark mark (synext/mark.svg) is an original geometric drawing for this candidate. No downloaded artwork, fonts or icon packs are bundled. The source uses system fonts. The unmodified upstream text is identified by SHA-256 2090f6c6012b88de074e5c60de0a0fcd54bccae4b6250be747ebe0e90c9dfb71 and Git blob 52c7eee9b8e8f71d992f3824ba33809580a2261d. The licensing exclusions and independent-user provisions in Section 2 govern use. The project is Source-available.
