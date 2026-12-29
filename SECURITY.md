# Security and privacy · 安全与隐私

Use only a trusted, private, single-user local machine. The desktop listens on 127.0.0.1, checks Host, Origin and a per-process session token. Keep its full URL private. Stop it with the footer button. It is a privileged human interface. Never forward the port, expose it to a model or deploy it as a public server. No analytics, automatic update, scheduled job, remote account or external data transfer is required.

The databases, selector, recovery points, temporary files, logs and receipts are not encrypted by this application. Limit filesystem and browser access. Use trusted paths without concurrent writers. Paths are checked before use. This is not a sandbox against another process with the same rights racing or rewriting files. Open only your own authenticated databases and archives. File hashes detect a mismatch against trusted external pins. Authenticity cannot be inferred when both a receipt and its source are controlled by the same party.

If an incident occurs, stop writers, keep the original and all journal files, and use a separate location for recovery. Use a trusted earlier copy if the journal, evidence or FTS comparison fails. Do not share databases, full paths, credentials, links containing tokens or real personal evidence in reports. Supply version, platform, steps and a minimal fictional example privately to the maintainer. Use the GitHub private vulnerability reporting channel below; do not publish vulnerability details.

仅限可信本机单用户。切勿公开端口、完整会话网址、备份、凭据或真实知识记录。请限制本地文件访问权限并在独立位置保管可信摘要。遇到异常先停止写入、保留原件和全部日志，再到新目录恢复。报告问题仅提供经过脱敏的版本、平台、复现步骤和虚构样本。请使用下方 GitHub 私密报告渠道。

## Private reporting · 私密报告

GitHub Private Vulnerability Reporting is enabled for [sohaaronhx-arch/synapse-library](https://github.com/sohaaronhx-arch/synapse-library/security). Use Security → Report a vulnerability to contact the maintainer privately. The setting and owner advisory inbox have been verified; independent reporter submission, notifications, receipt and cross-account access isolation have not been exercised. No fixed response-time guarantee is made. Keep replies within the private advisory. If the private entry is unavailable, do not post details in Issues, public chats or forks.

请在 [GitHub Security](https://github.com/sohaaronhx-arch/synapse-library/security) 使用 Report a vulnerability。配置已启用，维护者收件入口已核实，但跨账号真实送达、通知及权限隔离尚未实测。暂无固定回复时限承诺。提供受影响版本及校验值、平台、预期和实际结果、影响范围、虚构样本及复现步骤；通过私密通告往返。切勿附上真实数据库、会话地址、密钥、真实知识或个人身份资料。

## Trust boundaries

The local /agent endpoint accepts bearer credentials only. Keep each key in the adapter's private secret storage. Anyone holding the key can use it. This protocol cannot identify the biological or organisational owner of a leaked key. Revoke immediately on suspicion. Never expose the port via a reverse proxy, browser automation, shared computer, remote desktop recording or a shared terminal. The owner URL includes a privileged session fragment and may remain in local history. Use a private browser profile. The authorised endpoint has no tools for bulk export, granting rights, evaluating code or changing desktop settings. A reader can still retain or accumulate the data it is allowed to see.

The local selector stores grant hashes and policy, policy changes, and validly framed access attempts reaching the dispatcher. Requests rejected at HTTP framing or origin checks are dropped before this log. Knowledge mutations and idempotency receipts commit together in the library. The selector is a separate file. Disk failure after primary commit may lose a selector entry or the response. Reconcile the durable receipt before retrying with the same ID. Never migrate selector credentials. Backups include provenance names, client-supplied sources, verification requests and historical versions. Treat all these as sensitive. This is a single-operator local service with no protection from denial of service by other local processes. An untrusted adapter must not run with the filesystem permissions of the library owner.
