# Moving, upgrading and recovering · 知识迁移中心

## What belongs together

| Layer | Identifier | Purpose |
|---|---|---|
| Application | v1.0.0-rc.4 / 1.0.0rc4 | Replaceable software |
| Managed collection | SYN-LIBRARY/1 | Persistent instance ID, expected FTS configuration |
| SQLite storage | SYN-EXT-8 | One block.db per managed folder |
| Events | SYN-EXT-7 by default | Canonical journal. Earlier export profiles remain distinct. |
| Backup | KCR/1 and SYN-CHAIN/1 | Lossless blocks, chain receipts, end and instance |
| Model | SYN-MANAGED/1, SYN-PORT/2, SYN-KQ/1 | Read-only, new authorisation after every switch |

The local selector.sqlite holds a routing choice and previous pointer. Keep it private. A new installation can initialise its own selector and open or restore the collection. Do not carry the old selector to a different computer. Multiple copies of one instance can diverge. Compare the complete event endpoint, not just its number. A backup covers the knowledge journal, evidence and dependencies. It excludes other collections, prior backup files, session grants, interface settings and demonstration profiles.

## Human workflow

1. Close other writers. Keep the old application and original untouched. In the centre check the active path, identity, scope and versions. Recognised defaults include SynapseLibrary-CP005 through CP011, each under the user's home at library/block.db, and this application's Collection-xxxxxx folders. No recursive disk scan. Custom locations need explicit selection.
2. **Open** a previously managed block.db or **upgrade** a supported older file. Historical tests used CP005/006/007/011 generating storage profiles 4/6/7/8. An untagged file needs a verified copy and a new instance ID even if its storage profile is already 8. No conversion in place. The old version cannot be assumed to understand a tagged copy.
3. **Move** to a never-used absolute local folder whose parent exists. A transfer creates restore-point/full.kcr and a chain manifest before replay. Save its displayed pin separately. For **restore**, select the latest chain JSON and supply the independent 64-character lowercase SHA-256. All its original .kcr files must be in that folder. The latest local manifest shortcut uses the local selector's previous receipt. If the selector may be compromised, supply a separately verified pin instead.
4. Check the preview. Counts refer to item versions, acquisition rows, journal events and raw dependency-table rows. Repeated body digests and slots with several contenders are screening counts. They do not decide truth. The initial reserve is 8 MiB plus six times the input database or decoded stream size. It is an estimate and excludes unrelated system use. Missing values remain unknown. Free space may change.
5. **Prepare** validates all parts and their order, replays into a separate target and compares the restored canonical bytes and endpoint. For open and rollback the application validates the existing candidate by trial export. **Activate** separately, after checking the destination and retained recovery point. A changed file, current revision, authorisation epoch or target can invalidate the preview. Reconnect clients with the new grant.
6. **Rollback** selects the preceding managed location after revalidation. Only one previous pointer is automatic. Other copies stay on disk. For a first conversion, the old program may reopen the untouched original. Post-switch updates stay on their respective branches. Selective transfer and cross-library merge are unavailable.

## 中文操作与故障处理

- **迁移、换盘、升级**。先完全退出其他写入程序。确认已保存旧程序、旧库和可独立核对的备份。打开已有的受管库请选择 block.db。未登记实例的旧库请选择「迁移或升级旧知识库」。若要变更当前存储位置，选「复制当前库到新位置」。填写本地绝对路径，目标目录须尚不存在，上级目录必须可写。禁止符号链接、设备路径和网络共享。
- **预览与切换**。核对原库路径、实例号、事件终点和新位置。依赖栏按表行统计，重复正文按摘要统计，潜在冲突只表示同槽存在候选。空间按 8 MiB 加输入大小六倍预估。点击执行后先验证，保存恢复点的独立摘要，核对无误再点确认。撤销切换不删除已验证的副本。换库后需重新绑定 AI。
- **换机或重装**。优先用全量备份和完整增量链。保留 backups 下所有相关的 KCR 文件及最终 chain 清单，清单 SHA-256 在另一可信位置保存。新机器用新配置目录，选择从备份恢复，输入最新清单绝对路径和独立摘要。核对实例号、版本终点和关键事实并重启。不要沿用旧电脑的路由和授权。旧备份目录、演示库及界面设置不自动复制。
- **历史 KCR**。旧版没有链清单时，选择「从旧版 KCR 回执恢复」。提供备份目录、全量及逐段增量的完整可信 JSON 回执数组与单独保存的最终 end 数组。每段需要 file、scope、base、end、root、sha256 和 source_sha256。必须从零开始且前后相接。旧版缺少实例身份，恢复后新编号。没有独立摘要或回执时暂停，不能从可疑文件反推可信证明。
- **回滚**。可回到上一次已核验的库。只有一个自动回切位置，旧副本仍保留。首次升级须退回原程序时使用未改动的旧库。回滚不会合并两边的新增记录。
- **断开或失败**。不要删除日志、未发布目录或损坏文件。先重启确认当前生效路径和事件终点。若原库有 -journal、-wal 或 -shm，关闭所有写入端，保留数据库和日志的完整副本，由原版本处理恢复，再重新核验。选择器失效时改用新的配置目录并打开经核对的副本。磁盘不足、权限错误或目标冲突时换一个空闲位置，重新预览。摘要、索引、历史链或证据不符时隔离整套文件，只从另一份经验证的备份恢复。

A chain is limited to 2,048 parts and a 4 MiB manifest. Start a fresh full backup before these limits. Treat interrupted operations as uncertain until you have checked the active pointer and both copies. Never delete sidecars to force an open. POSIX publication needs same-filesystem hard links inside the target folder.

## Index policy and authority · 索引与授权

Light mode can scan verified records without an FTS table. It returns matches in record order and may take longer than indexed ranking. Search results remain subject to the original visibility and evidence checks. 轻量库可逐条校验并检索正文，不建立全文索引。其顺序与索引评分可能不同，大库搜索可能较慢。

The rc.4 KCR backup stores FTS and concept settings inside the externally pinned block index. The chain manifest carries the same settings. Mismatches, missing modules and mixed old/new chains stop the operation. Start a new full backup when upgrading. An old KCR with no recognised configuration requires the owner to choose light or full explicitly. The GUI displays any change and requests separate confirmation before creating the copy. This does not alter the source. Opening and rollback cannot change modes. Changing the FTS option preserves a known concept index. Bare JSONL has no index metadata. Record the exporter settings separately and specify `--index light` or `--index full` for `synext.desk --recover`, plus `--concepts` when needed. The raw CLI import into an existing target needs an explicit matching `--profile compact` (no FTS), `text` (FTS) or `full` (FTS and concept). Use configuration-bearing KCR backups for routine recovery.

rc.4 的索引配置受到归档根摘要及清单摘要双重约束。旧清单缺少配置时，核对原库后明确选择「轻量模式」或「全文索引」，再单独确认。原库有可选概念索引时，优先从原库升级。旧备份无从识别概念索引时，图形恢复只建立用户选择的检索模式。若需恢复旧概念索引，在独立环境中使用程序接口 `kcr8.restore(...,config=dict(fts=True,concepts=True))`，按原始记录选定两个布尔值。原始 JSONL 必须单独记录索引配置。升级后从新全量备份开始，禁止直接拼接新旧格式的增量段。

Each switch changes the authorisation epoch. Never copy selector.sqlite to another host as a grant. The selector stores policies, secret digests, access and denial logs. Keep it in protected local archives for audit. Durable mutation receipts, provenance and verification requests travel with the event journal. Fresh installations display historical identities without permissions. Inspect the identity and intended client independently before issuing a replacement grant. Older software cannot replay the new agent events. Keep an unopened pre-upgrade recovery point.

切换、回滚和恢复都会更换授权代次。未重新绑定前，旧凭据无法使用。换机后，历史身份没有权限。所有者核验身份、分类、委托版本及期限后再签发。请单独保护旧机 selector.sqlite 中的本机授权、访问和拒绝日志。不要将它迁入新机充当授权。知识变更回执、核实请求与来源随事件流一起恢复。旧版程序无法回放新的 agent 事件，回退时请使用升级前的副本。

## Independent reading · 独立读取

Close writers. Work on a verified copy. With a source checkout and a trusted terminal run `python -B -m synext --db ABSOLUTE_COPY --scope library head`, then `python -B -m synext --db ABSOLUTE_COPY --scope library export NEW.jsonl`. Verify the SHA-256 and end against independently protected records. The UTF-8 header gives scope, format, base and end. Events are ordered by id. A put uses data.digest. Its body appears once, at first occurrence. Resolve later occurrences by digest across the full chain. Preserve exact strings, raw bytes, UTC times, dependencies, previous links, retirement, invalidation and agent events. A raw record alone cannot certify a fact. For released answers use the checked read interface.

关闭写入端，先核对隔离副本。按上面的命令读取终点、导出规范 JSONL，并核对外部摘要。每个正文按首次出现的 digest 保存，增量可能引用前段的正文。按事件编号和原始字节留存全部分段。取值用字符串，勿用浮点数重写。只读查询使用 [AI.md](AI.md) 所述协议，不能把历史记录直接当作仍有效的事实。
