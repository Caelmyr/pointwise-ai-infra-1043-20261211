# Gramlift · 训练故障步重放台

## Local Python 3.11

在工程目录运行命令。使用 Python 3.11 标准库以及 Unix 文件锁。以下命令在临时工作目录读写检查点。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m gramlift demo
PYTHONPATH=src python3 -m gramlift bench --runs 200
PYTHONPATH=src python3 -m gramlift fault-replay --seed 1539 --trials 24
```

`demo` 导入恢复包，预览分组读数，生成一份单组更新，执行并重新打开检查点。`bench` 测量预览吞吐、p95 和 Python 分配峰值。`fault-replay` 在不同读数顺序与成对坐标方向下重新送入已登记证据。

## 本地工作目录

```bash
export PYTHONPATH=src
python3 -m gramlift --root .gramlift load
python3 -m gramlift --root .gramlift preview replay-13
python3 -m gramlift --root .gramlift group replay-13 aux
python3 -m gramlift --root .gramlift plan replay-13 core --divisor 1 --delivery leg-13 > /tmp/gramlift-plan.json
python3 -m gramlift --root .gramlift apply /tmp/gramlift-plan.json
python3 -m gramlift --root .gramlift state
python3 -m gramlift --root .gramlift delivery leg-13
```

`plan` 使用手工分组和统一缩放档生成可交给工作机的 JSON。`witnesses` 查询采集原件。`status` 联查当前检查点和已装载重放包。按 [SPEC](docs/SPEC.md) 查看字段、接口和响应。

## 故障步默认恢复（诊断驱动）

`preview` 现在按各微批的**实际叠加**报告每组未缩放合并梯度平方范数 `E = Σ‖mᵢ‖² + 2·Σ mᵢ·mⱼ`：证据齐备给精确 `combined_energy`，未齐给整数安全 `lower_bound`/`upper_bound`（柯西–施瓦茨，无浮点），状态为 `within` / `above` / `inconclusive`，等于门槛算在限内。只接受同重放、检查点、组和采集指纹的见证；调换微批对顺序、分批导入和重送相同记录诊断不变。

示例数据里三个组对角项都是 32，但结论不同：`aux` 只有旧采集 `a-old` 的记录 → 证据不足（界 `[0, 64]`，门槛 49）；`core` 内积 −8 方向相抵 → 精确 16，在限内；`head` 内积 +16 同向 → 精确 64，超限。

```bash
export PYTHONPATH=src
python3 -m gramlift --root .gramlift load data/recovery.json
python3 -m gramlift --root .gramlift preview replay-13
# 默认恢复：无需手工选档，自动从诊断决定缩放档与采用组并实际写入
python3 -m gramlift --root .gramlift recover replay-13 --delivery leg-auto-13
python3 -m gramlift --root .gramlift state
```

默认策略先最大化共用一个工作机档位的可证安全组数，并列时取最小分母以保留原幅度。本例档位 1 只能写 `core`，档位 2 三个组都可证安全（`aux` 靠缩放后安全上界 16 ≤ 49 入选，`head` 衰减到 16，`core` 为 4），因此采用分母 2、整数增量 `aux +4 / core −1 / head −4`，一次提交写完全部可写组；返回里含每档的依据和拒绝理由。

工作机提交绑定来源检查点、目标步号和完整更新，并按 `delivery` 标识幂等。回执在路上丢失时，重启后重送同一包会读回原回执（`deduped: true`），权重和写次数不变；同标识换内容、或已完成步换新标识再写都会被拒绝。CLI 与 HTTP 规则相同。用 `core` 全档（分母 1）单独验证该边界：

```bash
python3 -m gramlift --root .gramlift plan replay-13 core --divisor 1 --delivery leg-core > /tmp/core.json
python3 -m gramlift --root .gramlift apply /tmp/core.json     # 首次持久化，writes=1
python3 -m gramlift --root .gramlift apply /tmp/core.json     # 重启/重送：deduped=true，仍是同一张回执
python3 -m gramlift --root .gramlift delivery leg-core        # observed_writes 始终为 1
```

HTTP 等价入口为 `POST /recover`（体 `{"replay","delivery"}`）与 `POST /apply`（体 `{"handoff": ...}`）。

```bash
PYTHONPATH=src python3 -m gramlift --root .gramlift serve --port 21540
curl http://127.0.0.1:21540/healthz
```

可从实际入口复跑的测试：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Optional Docker Compose

```bash
docker compose up --build
```

单服务在端口 `21540` 提供同一 API。工作目录使用命名卷，保留已写检查点和采集证据。
