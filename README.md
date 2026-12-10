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

```bash
PYTHONPATH=src python3 -m gramlift --root .gramlift serve --port 21540
curl http://127.0.0.1:21540/healthz
```

## Optional Docker Compose

```bash
docker compose up --build
```

单服务在端口 `21540` 提供同一 API。工作目录使用命名卷，保留已写检查点和采集证据。
