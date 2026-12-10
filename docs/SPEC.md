# 故障步恢复协议

## 输入

`data/recovery.json` 为一次训练故障重放的示例。所有数值均为整型定点计数。键允许字母、数字、点、短横线和下划线。

- `checkpoint` 给出检查点 `name`、起始 `step`、以及按参数组组织的代表权重 `weights`。
- `replay` 包含 `name`、来源 `checkpoint`、目标 `step`、每组约束 `limit`、工作机支持的分母档 `factors` 和 `groups`。每个组有 `name`、`capture`、未缩放代表更新量 `delta` 及 `microbatches`。后者是微批标识到该组梯度平方范数的映射。实际权重字段便于离线核对写入，统计端的微批向量由采集端保管。
- `witnesses` 每行 `[replay, checkpoint, group, capture, microbatch_i, microbatch_j, dot]`。`dot` 是两条采集梯度在该参数组的带符号内积。微批对不分顺序。日志保留旧采集的记录，只认取自同一重放、检查点和采集指纹的证据。完全相同的重复记录可重送，冲突记录会在批级拒绝。
- `handoff` 含 `replay`、`checkpoint`、`step`、`delivery`、选择的 `groups`、统一缩放 `divisor` 和实际 `delta`。整型代表权重不支持非整数更新。工作机根据已装载包校对来源和完整的更新量，才修改检查点。

## API

使用 `GET /routes` 查询完整端点，业务 POST 的请求体是 JSON 对象。

| 端点 | 请求 | 响应 |
| --- | --- | --- |
| `GET /state` | 无 | 当前权重、步号、写次数 |
| `GET /reconcile` | 无 | 从起始检查点独立对账得到的差异 |
| `POST /preview` | `replay` | 各组门槛报告 |
| `POST /coverage` | `replay` | 按组给出采集齐备情况 |
| `POST /ingest` | `replay`, `witnesses` | 批次接收、重放、已存条数 |
| `POST /plan` | `replay`, `groups`, `divisor`, `delivery` | 可直接交给执行器的包 |
| `POST /apply` | `handoff` | 执行回执及当前检查点 |
| `POST /delivery` | `delivery` | 此交付标识的执行记录 |
| `POST /timeline` | `after`, `size` | 按写入序列取回回执 |

局部 GPGPU 训练栈对拍由上游的实际更新生产端完成。本台的小样执行器真实更新文件中的分组整数坐标，供离线演练、重启和回执核对。
