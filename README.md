# LanternDesk 暗房收片台

LanternDesk 用片盒的试车报告安排实际显影，并把交给阅片台的单行灰度图存成可移交的回执。需要 Python 3.11，使用标准库。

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
