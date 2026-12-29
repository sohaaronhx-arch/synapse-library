# Local client protocol · 本机授权接口 SYN-AUTH/1

The desktop must be running. Use the endpoint shown in **AI 接入与权限** on the same machine. Only a trusted local adapter holds a credential. Keep models away from files, session URLs, headers and secrets. Use a separate operating-system boundary when a client is untrusted. This protocol requires no vendor account, model, library SDK or internet service. Use is subject to [MITNC-1.0](LICENSE), including §2.

## Owner workflow · 所有者控制

| Preset | 权限预设 | Included operations |
|---|---|---|
| P0 | 禁止访问，无凭据 | none |
| P1 | 查阅 | read, search, evidence, dependencies, history |
| P2 | 增加写入 | P1 + add, batch, verify |
| P3 | 增加修订 | P2 + revise |
| P4 | 增加逻辑撤回 | P3 + withdraw |
| P5 | 仅本机所有者 | policy, backup, migration, switch and independent review in desktop |

Presets initialise checkboxes. The saved list is authoritative. Categories are fact, document, experience, memory, hypothesis, rule and skill. Each grant is scoped to exactly one active library instance and one switch epoch. Choose 1 hour, 24 hours, 30 days or unlimited duration. Expiry follows the host clock. Verify that clock before granting access. Adjustments rotate the key. Revocation blocks subsequent requests, including retries. Previously returned data cannot be recalled. Each switch, including a rollback, needs an explicit rebind. Verify identity independently before taking over a historical principal. The old [read-only interface](AI.md) remains separate.

默认只能管理本人提交且仍有效的候选。另行委托时，所有者逐项填写记录编号，确认分类和操作，至多 32 个版本。委托只覆盖指定版本，不能自动扩展到同组观测。原始观测的修改会暂停依赖它的回答，替代版本仍须核实。实验分区、共用采集组和派生规则由所有者人工处理。只授予确有必要的权限。读取、检索和历史会返回相应范围内的记录内容，证据权限还会返回原始正文。

## HTTP envelope · 请求格式

Send a UTF-8 JSON object via POST to the displayed `http://127.0.0.1:PORT/agent` using `Content-Type: application/json`, one Content-Length and `Authorization: Bearer <credential>`. Use no browser Origin, cookies, redirects or proxies. Do not use the desktop session token. Only the numeric loopback host and current port are accepted. Maximum body length is 2,100,000 bytes. Unknown fields, duplicate keys and client-supplied identities, grades or review flags are rejected. Every message includes `protocol` set to `SYN-AUTH/1` and `op`. Use a single key per client. There is no anonymous discovery or global administrator API.

| op | Additional fields | Result |
|---|---|---|
| status | none | identity, scope, operations, delegated versions, expiry and current revision |
| search | text, optional kind and before | substring match on title, relation or value, up to 20 rows including withdrawn history |
| read | id | record state, grade, source, citation, digest, value and context |
| evidence | id | record plus original body and submission metadata |
| dependencies | id | visible direct parent IDs, filtered flag for restricted links |
| history | id, optional before | versions in the same entity/property/condition/category, previous links and withdrawal reasons |
| add | record | ids and candidate state |
| batch | records | 1–64 records in one transaction |
| revise | id, value, body, source, reason | new candidate id and previous id |
| withdraw | id, reason | logical withdrawal, original remains readable |
| verify | id, reason | owner review request only |

Use next_before as before on the next page. Record numbers are positive integers. A record requires entity and relation (up to 250 characters), value (4,096), body (2,000,000), source (2,048). Optional fields are kind (default fact), condition, lo (default 0) and hi (exclusive upper logical tick, default null). The byte limit also applies. Preserve precision by sending quantities as strings. Do not send aliases, SQL, executable instructions, confirmation flags or file paths for execution. The server supplies the identity. A request's citation remains a client assertion.

所有写操作（含 verify）须带当前 revision 数组和 request_id。编号使用 1 至 80 个 ASCII 字母、数字、点、下划线或短横线。每个身份的每个逻辑操作使用一个新编号。网络中断、超时或 503 后，使用相同凭据或重新核验的同一身份，重发完全相同的请求，包括原版本和编号。已提交操作返回原回执及 replayed=true，响应顶层 revision 对应当前版本。修改请求内容需重新获取版本并使用新编号。不要在冲突后盲目覆盖。任何批次中一项失败，整批回滚。

## Python adapter example · Python 示例

Run only in a private trusted terminal after creating an expiring P2 grant for facts. This example adds one fictional candidate. Switch to a disposable test library first. Replace the interactive secret prompt with a protected credential store for unattended use.

```python
import getpass, http.client, json, uuid

port = int(input("Local port? "))
key = getpass.getpass("Client credential? ")

def call(op, **fields):
    body = json.dumps(dict(protocol="SYN-AUTH/1", op=op, **fields)).encode()
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        c.request("POST", "/agent", body, {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key,
        })
        reply = json.loads(c.getresponse().read())
        if not reply["ok"]:
            raise RuntimeError(reply["error"], reply["message"])
        return reply
    finally:
        c.close()

status = call("status")
# Check status["result"]["instance"] against your trusted configuration.
if status["result"]["instance"] != input("Expected library ID? "):
    raise RuntimeError("Wrong collection")
request = dict(revision=status["revision"], request_id=uuid.uuid4().hex,
               record=dict(kind="fact", entity="Test scale", relation="mass",
                           value="0001.2300", body="Example sheet, row 1",
                           source="Synthetic example"))
saved = call("add", **request)
print(saved["result"])
```

For unattended writes, durably save the pending request in private storage before calling and keep its ID through retries. Protect that copy as knowledge. A valid long-term grant needs no manual approval per ordinary request.

## Results and errors · 结果与错误

Responses include ok and release_authorized=false. Success returns op, revision and result. A write receipt identifies the journal event. This is record access. Verify any conclusion independently. Inspect state for candidate, supported, suspended, conflict or withdrawn. Even a supported record cannot authorise publishing or executing anything. For checked answers use the existing structured read path.

| HTTP | Error | Response |
|---|---|---|
| 400 | invalid | Check names, types, size and required fields |
| 401 | unauthorized | Recheck binding, expiry and revocation with the owner |
| 403 | boundary, forbidden, protected | Check endpoint, allowed actions, kinds, ownership and delegated versions |
| 404 | unavailable | Unknown or out-of-scope record |
| 409 | stale, duplicate | Refresh the revision or reconcile reuse of an ID |
| 422 | integrity | Stop use of the affected record and ask the owner to inspect evidence |
| 503 | storage | Outcome may be unknown. Check storage and retry unchanged |

请求被拒绝时会返回 error 与 message。原始证据、历史和检索结果都可能包含未核实、相互矛盾或已经撤回的内容，不能直接用于事实放行。主库的操作与回执一起提交。选择器另存访问、拒绝和授权审计。主库提交后若选择器或通信失败，客户端可能没有收到成功回执。先核实库状态并以原编号重试，严禁直接换号重复提交。传输层拒绝、无效凭据和存储故障的日志有不同边界，详见 [SECURITY.md](SECURITY.md)。
