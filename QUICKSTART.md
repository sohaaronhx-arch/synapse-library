# Quick start · 快速体验

## First recording

1. Start the desktop as described in README.md. For a disposable profile add `--home` followed by an absolute path to a new private directory. A desktop needs a loopback connection. With `--no-open`, open the exact address printed by the program in a browser on the same computer. Keep the fragment private.
2. Choose 新建图书馆 (create). Check the suggested unused folder. Tick consent, then 检查并预览 (preview), 执行并验证 (prepare), 确认切换 (activate). Cancel leaves any completed copy in place.
3. Select 写入知识 (record). In a test collection, enter 银杯, alias silver cup, attribute 颜色 and value 蓝色. Use a fictional source and raw observation. To simulate a confirmed record, enter the same sample ID in both ID boxes and tick the review box. With no review, expect a candidate. Never confirm a generated claim solely on the basis of its wording.
4. Ask “What colour is silver cup?” in 问图书馆 or try “银杯是什么颜色？”. Inspect the underlying evidence. Add a second verified record with a different ID and conflicting colour. Expect a suspended answer. Under 查阅与修订, open the record and withdraw the mistaken observation with a reason.
5. Under 备份与状态, set the previous event number to 0, export a full backup, and save the manifest digest separately. Make a change and export again with the previous endpoint. Use [the recovery guide](MIGRATION.md) to restore into a new folder. Close and restart to check persistence.

## 中文体验

1. 用新目录试运行，在「知识迁移中心」选新建。核对位置、勾选授权，再按预览、验证和确认切换三个步骤操作。
2. 在「写入知识」填写测试对象银杯、别名 silver cup、属性颜色、取值蓝色。填写模拟来源及原始记录。用同一个虚构编号模拟采集记录及独立台账，勾选人工确认。真实资料必须另行核验。未核实的内容只进入候选状态。
3. 分别提问「银杯是什么颜色？」和 “What colour is silver cup?”。补一条编号不同、颜色相反的核实记录，观察回答暂停。到「查阅与修订」打开错误记录并说明原因后撤回，再次查询。
4. 在「备份与状态」填 0 做全量备份，另存清单摘要。修改后以上次终点为起点追加增量。按迁移说明还原到新位置，关闭服务再启动，复查路径和知识。

## Optional build

Use `python build.py` to produce the desktop and operator zipapps. The Windows desktop launcher can use the original source. The optional console and recovery scripts need the generated files. Source runs without setuptools. For an offline wheel build with pip and setuptools 77+ already installed, use `python -m pip wheel --no-deps --no-index --no-build-isolation .` from a separate clean copy. Do not run the raw operator CLI on a live managed library.

## Installation and permissions · 安装和授权

- Check the outer archive hash using an independently obtained digest. Extract to a new local folder. Use a Python installation with SQLite, FTS5 and zlib. To test the installation from that folder, run `python -B -m synext info`. The desktop launchers are `Start.py` and `dist/Start.cmd` on Windows. On Linux and macOS, run `python3 -B Start.py` if no file association exists. Windows and macOS remain unverified targets. Normal startup uses the operator's home directory. For a small machine choose 轻量模式 when creating a library. Keep the originals and verified backups when uninstalling or replacing software.
- 请先在独立位置核对外层 SHA-256，完整解压到全新本地目录。Windows 可用 `Get-FileHash -Algorithm SHA256 文件名`。从系统正常渠道安装支持 SQLite、FTS5 和 zlib 的 Python 3.10 以上版本。使用文件关联打开 Start.py，或双击 dist 目录里的 Start.cmd。Linux 和 macOS 也可运行 `python3 -B Start.py`。本轮 Windows 及 macOS 尚待实测。小内存设备可在新建时选择轻量模式，无需另装模型。卸载时请保留图书馆目录、可信备份和外部摘要。
- Open **AI 接入与权限**, name one client, select a preset, categories and duration, review the summary and confirm. Give the endpoint and one-time credential only to its trusted adapter. Use 调整或重新绑定 to rotate the secret. Use 撤销 for immediate revocation. A verification request appears under 待核实请求. Inspect the original evidence before 核实候选. Check the full audit via 本机访问与授权审计.
- 打开「AI 接入与权限」，按身份分别授权。核对操作、分类、期限，签发后只向对应本机适配器提供接入地址和一次显示的凭据。处理已有记录须另列版本编号并确认。调整或重绑会更换凭据。点击「撤销」后，下一次请求即失效。到「待核实请求」核对证据。可信来源和采集编号必须独立确认。首次练习请使用虚构数据。
