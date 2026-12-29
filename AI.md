# Read-only model interface · 受限 AI 接口

Only a trusted host starts this process. Keep the session, file system, policy and desktop token outside the model. An untrusted model should only receive sanitised JSON. The local host binds the intended instance and current epoch shown in the centre. It must repeat that check after a switch, including rollback. The epoch is a freshness check, not a password.

```sh
python -B -X utf8 -m synext.desk --rpc --home ABSOLUTE_HOME --instance INSTANCE_HEX --epoch EPOCH_HEX --consumer reader
```

Send one UTF-8 JSON object per line. The default binding policy only accepts structured intent checks. Use an explicit trusted host policy of facts or search to allow the corresponding reads. Read capabilities first.

```json
{"op":"capabilities","protocol":"SYN-MANAGED/1","scope":"library","consumer":"reader"}
```

For a facts-enabled host, substitute actual values for INSTANCE, EPOCH and both revision arrays. Every request is pinned to the current revision. A timed request also needs time_kind set to logical_tick in the inner request.

```json
{"protocol":"SYN-MANAGED/1","scope":"library","consumer":"reader","instance":"INSTANCE","epoch":"EPOCH","request":{"op":"query","consumer":"reader","scope":"library","protocol":"SYN-PORT/2","revision":[8,"HASH"],"query":{"protocol":"SYN-KQ/1","scope":"library","revision":[8,"HASH"],"op":"fact","entity":"银杯","relation":"color"}}}
```

The envelopes keep SYN-KQ/1 and SYN-KQ-CHECK/1 separate. A match cannot enable persistent_write, execution_permission or release_authorized in the outer reply. Treat denied, invalid, stale and unsupported replies as non-answers. Recheck revision and scope after evidence changes. Stop on a missing or unexpected instance. Empty journals reject managed sessions. The unbound legacy desktop RPC entry is retired. Raw Python modules, operator commands and the human HTTP interface are privileged and must never be offered as model tools.

只有本机可信宿主能选定库、授权代次、调用者和策略。默认仅校验绑定，开放事实读取需宿主明确加上 `--policy facts`。切换后原进程拒绝旧请求，需核对实例和版本再启动新进程。检索结果、意图、证据和最终放行分开判断。外层不会给予执行、发布或写入授权。访问相同操作系统账户下的文件可绕过应用层隔离，须由设备管理员控制文件权限。

For a separately authorised local client see [SYN-AUTH/1](API.md). The RPC process and the model-facing HTTP endpoint have distinct policies and credentials. 需要新增、修订、逻辑撤回或请求核实时，请单独使用[授权接口](API.md)。原有只读策略不升级为写入权限。
