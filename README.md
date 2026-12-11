# LanternDesk 暗房收片台

LanternDesk 用片盒的试车报告安排实际显影，并把交给阅片台的单行灰度图存成可移交的回执。需要 Python 3.11，使用标准库。

## GSB 1147 对照复跑

`examples/coarse.json` 分别与 `near-strong.json`、`near-uncertain.json` 配对为两个独立工单：联合所有相容报告后，强证据组在精片截止格 3 有 3/4 保证（`certain=possible=3`）可上精片，弱证据组只有 2 人保证（`certain=2,possible=3`）精片被拒、但在缩片截止格 5 有 3 人保证仍可缩片。一键复跑证据对照、日常缩片默认策略、第 2 格开灯赶第 5 格阅片、第 4 格慢启动超窗拒签，以及停灯后跨进程交班：

```bash
bash scripts/gsb_walkthrough.sh
```

步骤、数值表与取舍说明见 [docs/GSB-WALKTHROUGH.md](docs/GSB-WALKTHROUGH.md)；对应回归测试在 `tests/test_gsb_chain.py`。

## 本机启动

```bash
export PYTHONPATH="$PWD/src"
python3 -m lanterndesk --db /tmp/lantern.sqlite demo fresh-strip
python3 -m lanterndesk --db /tmp/lantern.sqlite pickup fresh-strip > /tmp/lantern-receipt.json
python3 -m lanterndesk read-image /tmp/lantern-receipt.json
python3 -m unittest discover -s tests -v
```

`demo` 会打开一个新片盒，激活精片，显影和签收。重复演练时使用新的片盒编号。单独运行每步可以跨进程接续，也可用同一个库文件从 HTTP 查看当前状态。输入字段、物理工序和收片格式见 [工位规格](docs/SPEC.md)，源码入口与存储见 [工程结构](docs/DESIGN.md)。

```bash
python3 -m lanterndesk --db /tmp/lantern.sqlite serve
curl -fsS http://127.0.0.1:23370/healthz
curl -fsS http://127.0.0.1:23370/strips/fresh-strip/status
```

## Docker Compose

```bash
docker compose up --build -d
curl -fsS http://127.0.0.1:23370/healthz
docker compose exec -T app python -m lanterndesk demo compose-strip
docker compose down
```

容器使用 `/store/lantern.sqlite`，`down` 后卷仍保留片盒和回执。
