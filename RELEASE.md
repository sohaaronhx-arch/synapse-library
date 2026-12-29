# Synapse Library v1.0.0-rc.4 · 首次公开候选版

**First public pre-release · Source-available · LicenseRef-MITNC-1.0**

This candidate adds explicit index preservation for copying, upgrades and full or incremental recovery. A configuration change needs confirmation. An unidentified old backup needs an explicit index choice. The new local SYN-AUTH/1 protocol supports independently scoped client identities, candidate submission, batch import, revision, withdrawal, review requests, evidence, dependencies and history. The original read-only port remains separate. The desktop includes an owner permissions page, an original SVG mark and a compact seven-page layout.

Read [MIGRATION.md](MIGRATION.md) before upgrading. Keep the original database and pre-upgrade backup. Start a new full backup. Old clients must be reauthorised after switching. Applications predating the new operation receipts cannot be assumed to replay the new journal. No selective migration or merging is provided. The source archive requires a compatible Python installation. [Acceptance](ACCEPTANCE.md) lists unverified platforms.

本候选版修复轻量库复制及恢复后索引模式变化的问题，增加所有者可控的 AI 授权读写。模型提交的版本默认待核实。原只读协议继续独立运行。升级请保留原件、新建全量备份，切换后重新核验授权。选择性迁移和多库合并不在可用功能内。请参阅[安装说明](QUICKSTART.md)和[授权说明](API.md)。

## Release scope · 发行边界

Project attribution: Lan (蓝), AI-assisted development. Source-available under the full MITNC-1.0 licence and exclusions; not standard MIT or OSI-approved. The owner has authorised the first public pre-release. The Linux x86-64 validation scope is described in ACCEPTANCE.md; Windows 11, ARM64, macOS, physical power loss and cross-physical-disk migration remain unverified. Private vulnerability reporting is enabled at [GitHub Security](https://github.com/sohaaronhx-arch/synapse-library/security); independent cross-account receipt and isolation have not been exercised. No response-time guarantee is made. The library is not a full AI core or evidence of general cognition.

仅为公开候选版。负责人 Lan（蓝）已授权发行；保留完整 MITNC-1.0 许可与排除条款。Windows 11、ARM64、macOS、物理断电耐久性、跨物理硬盘迁移及跨账号私密漏洞报告送达隔离流程均未完成实测。发行不代表通用认知或自主成长。
