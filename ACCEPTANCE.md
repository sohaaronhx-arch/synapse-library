# Reproduction guide · 候选复验

Use a writable copy and disposable local paths. From a fresh extraction run the following.

```sh
python -B verify13.py --clean --http
python -B build.py
python -B test_authorized.py dist/Synapse.pyz
```

The first check includes the public inventory and licensed text, FTS corruption tests, 78 lifecycle checks, the unchanged managed read-only test and a real loopback authorised client. Without --http it skips only the HTTP suite. Use Node 18+ for the optional simulated DOM test `node test_desk.mjs`. Use a prepared Playwright and Chromium installation for `python -B test_browser.py`. CHROMIUM may specify a browser executable. SYN_SCREENSHOTS may point to an empty directory for screenshots of synthetic UI states. None of these testing tools are bundled. Use no production data. Never disable assertions.

| Review environment | Scope |
|---|---|
| Linux x86-64 | Local application, private copies, inventory, real loopback and headless Chromium |
| CPython 3.12 / SQLite 3.53 and CPython 3.13 / SQLite 3.46 | Same host, distinct profiles, exact canonical restore |
| Corruption, storage and process interruptions | Local fault injection and forced exits, no physical power test |
| Windows VM and device, ARM64, macOS, different physical disks | Unverified |
| Public candidate distribution | Intended for first public GitHub Pre-release; installation requires local Python |
| Rights and reporting | Owner has authorised publication; independent legal clearance and cross-account private report delivery/isolation not verified |

提供可重复运行的合成测试。实际浏览器流程使用隔离临时配置。Node 的模拟页面测试只辅助验证逻辑。测试设备是 Linux x86-64 云主机，不代表 Windows 或其他处理器。不同数据库版本的往返只涉及同一主机。压缩样本、历史资料及非发行故障脚本保留在私人复验记录中。测试通过范围不等同于任意硬件、任意输入下的保证。
