# LanternDesk 工位规格

## 试车材料

`open FILM FILE` 提交 `{lot,due,pixels}`。`lot` 是冻结试车批，`due` 是绝对收片格，`pixels` 包含按原始顺序排列的四个 0–255 整数。标识最长 64 字节，字母、数字、点、下划线和连字号可用。

`feed FILM FILE` 提交 `{lot,source,count,bins}`。每个端点 `{upper,count}` 报告该端点和前一端点之间的整格区间质量。第一段从 0 开始。端点计入本段，分箱计数之和等于本报告覆盖的整个冻结试车总体。不同采集端可使用不同边界。相同 `source` 的原样重送可复用。`reports`、`coverage`、`instrument` 和 `cut` 能查看原始报告的细节。

## 计划和灯箱

`forecast FILM D` 回传 `{cutoff,certain,possible,total,eligible}`。`certain` 与 `possible` 是合并该片盒**所有相容报告**后、在时刻 `D` 或之前启动人数的严格区间包络：共享切点把同一冻结总体切成原子整数区间，整段不晚于 `D` 则全部计入保证值，整段晚于 `D` 则都不计，被 `D` 切穿的箱在不假设箱内位置时保证值不加、最大可能值加整段质量。所有截止时刻共用同一 `total` 分母；交换报告顺序或补送不改变累积量的同义切点结果等价。`eligible` 要求 `4*certain >= 3*total`（至少四分之三有保证）。`plan FILM` 或 `plan FILM --format preview|full` 建一份计划，`commit-plan FILM FILE` 安装计划并冻结报告。缩片用 3 个亮灯格，每相邻两点的整数平均为一个输出像素。精片用 5 个亮灯格，保有四点。激活后，同一物理片盒只按已有格式工作，原样重发计划可重试。

`wake FILM TIME` 记录实际首次开灯格。`expose FILM N` 按亮灯格推进。进入显影后可 `pause FILM N`，同时钟走过 N 格，已完成曝光量保留。`resume FILM` 续灯；接手门按剩余剂量核算：`box.now + (plan.duration - box.spent) <= due`，赶不上收片窗时业务拒绝且不产生新记录。`status` 回传持久状态，`timing` 分列墙钟和亮灯，`events` 核对操作记录。移交流程允许在命令之间关闭进程。

`pickup FILM` 对就绪片盒领取 `{film,format,at,width,pgm}`。回执内含 P2 单行灰度图，`at` 是实际完成格；**`at > due` 的制品即使计划证据正确也拒绝签收**（CLI 退出码 2、HTTP 400），且不写回执或 pickup 事件。已签收的回执可跨重启读回；同一物理片盒只登记一份制品，重复领取原样返回。把领取命令的 JSON 输出交给 `read-image FILE`，可在独立工作站解析像素和反差，读取时不需要片盒库。`compare-images FILE` 比较一组交接件（JSON 数组，至少两份且片盒标识一致），可将精片降到缩片共同精度再比较。GSB 1147 的两组工单对照、日常缩片默认策略与跨进程交班步骤见 [GSB-WALKTHROUGH.md](GSB-WALKTHROUGH.md)。

## HTTP

`GET /healthz` 是进程探针。只读工位状态用 `GET /strips/FILM/status` 及 `GET /strips/FILM/timing`。动作使用 `POST /strips/FILM/ACTION`，请求 JSON 与 CLI 的档案、数字或格式名相同。无参数动作发送 JSON `null`。`GET /strips` 列出片盒。CLI 业务拒绝返回退出码 2。HTTP 业务拒绝返回 400 和 `error` 对象。

## 试车示例

`strip.json` 由 `open` 读取；`coarse.json` 与任一 `near-*.json` 由 `feed` 读取。每次比较使用一个新片盒名字，每组内 `lot` 相同。两份 `near-*.json` 是两种分别发生的试车，`source` 相同，不能同时投进同一片盒。

```bash
export PYTHONPATH="$PWD/src"
python3 -m lanterndesk open sample examples/strip.json
python3 -m lanterndesk feed sample examples/coarse.json
python3 -m lanterndesk feed sample examples/near-strong.json
python3 -m lanterndesk plan sample --format full > /tmp/lantern-plan.json
python3 -m lanterndesk commit-plan sample /tmp/lantern-plan.json
python3 -m lanterndesk wake sample 2
python3 -m lanterndesk expose sample 5
python3 -m lanterndesk pickup sample > /tmp/lantern-sample.json
python3 -m lanterndesk read-image /tmp/lantern-sample.json
```
