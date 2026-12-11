# GSB 1147 对照演练与交班验机步骤

本文件复跑任务要求的完整链路：试车分箱证据 → 计划准入 → 实际开灯/显影/暂停 →
领取真实灰度图 → 签收窗对照 → 跨进程交班。可执行的自检脚本是
[`../scripts/gsb_walkthrough.sh`](../scripts/gsb_walkthrough.sh)，回归测试在
[`../tests/test_gsb_chain.py`](../tests/test_gsb_chain.py)。

全程只使用 Python 3.11 标准库；CLI 与 HTTP 入口共用同一个 `Workbench` 和同一个
SQLite 库。

## 1. 两组独立工单的证据结论

`examples/coarse.json`（源 `wide`，切点 4/6）分别与
`examples/near-strong.json`、`examples/near-uncertain.json`（源 `zoom`，切点 2/6）
配对，构成两个独立工单；每组两份报告来自同一冻结总体 `lot=deck-8`、分母都是 4。

分箱几何沿用工位规格：每个端点 `{upper,count}` 覆盖前一端点之后到 `upper` 的整格
区间，**端点计入本档（即 ≤ upper）**，第一段从 0 开始。合并所有相容报告在共享切点
上的累积人数后，得到原子区间与已知质量：

| 工单 | 原子区间 `[first,last] : mass` | `forecast(reports, 3)`（精片截止格 8−5） | `forecast(reports, 5)`（缩片截止格 8−3） |
|---|---|---|---|
| coarse + near-strong | `[0,2]:3`、`[3,4]:0`、`[5,6]:1` | **certain=3, possible=3, eligible=true** | certain=3, possible=4, eligible=true |
| coarse + near-uncertain | `[0,2]:2`、`[3,4]:1`、`[5,6]:1` | **certain=2, possible=3, eligible=false** | certain=3, possible=4, eligible=true |

算法在 `src/lanterndesk/forecast/admission.py:support_envelope`：

- 原子区间整体不晚于截止格（`last <= cutoff`）：质量同时计入保证值与最大可能值；
- 整体晚于截止格（`first > cutoff`）：两边都不计；
- 截止格切穿区间：现场只有分箱观测，**不得假设箱内人群位置**，保证值不加、最大可能值
  加整段质量。
- 分母始终是 `anchors()` 确认的冻结总体 4；`eligible = 4*certain >= 3*total`
  （至少四分之三有保证），与 `support_grade` 的向上取整阈值一致。
- 交换报告顺序、补送不改变共享累积量的同义切点（例如在已知切点 4 补一个 0 人档，
  或用 `{2:2,4:1,6:1}` 复述弱组已有切点）结果完全相同。
- 共享切点累积人数冲突、`lot` 或 `count` 不一致仍由 `histogram.snapshot/anchors`
  按原规则拒绝；同 `source` 原样重送仍幂等复用。

因此两组精片准入有实际区别：`near-strong` 在第 3 格截止点恰好有 3/4 保证（且
possible 也是 3，证据在决策边界上闭合），可上精片；`near-uncertain` 在第 3 格只有
2 人保证、最多 3 人，证据等级是 `need-narrower-report`，**精片被拒**；但它在第 5 格
截止点有 3 人保证，**仍可做缩片**并实际赶在第 5 格首轮阅片完成。

## 2. 日常默认策略与取舍（near-strong 工单）

同一 `near-strong` 片盒的两种交付都合规：

| 策略 | 计划 | 第 2 格开灯后剂量 | 实际完成格 `at` | 制品 | 阅片安排 |
|---|---|---|---|---|---|
| **日常默认：缩片 preview** | `plan --format preview`（3 亮灯格，截止 5） | wake=2 → expose 3 | **5** | 2 像素 `[116,24]`（相邻两点整数平均），反差 92 | **赶上第 5 格首轮阅片**，吞吐优先 |
| 按需精片 full（显式选择） | `plan --format full`（5 亮灯格，截止 3） | wake=2 → expose 5 | **7** | 4 个点位 `[12,220,18,30]`，峰值 220、反差 208 | 保留点位细节，但只能参加第 5 格之后的后续阅片 |

默认策略选定为**缩片**：日常工单优先保证第 5 格首轮阅片与收片窗余量；精片通过
`plan FILM --format full` 明确保留，用于需要点位细节的工单。两种格式都走同一套证据
门（`plan` 时复核 3/4 保证）和同一个签收窗（实际完成 `at <= due=8`）。

取舍用真实制品说明（脚本会生成并 `read-image`）：

- 缩片回执 `gsb-daily-preview-receipt.json`：
  `P2 / 2 1 / 255 / 116 24`，`read-image` 得 `pixels=[116,24]`、`tones.max_contrast=92`；
  原始四点 `[12,220,18,30]` 的相邻平均正是 `(12+220)//2=116`、`(18+30)//2=24`，
  220 高光点与 12 暗点的点位差异在缩片里被平均掉。
- 精片回执 `gsb-detail-full-receipt.json`：`at=7`、`width=4`、
  `pixels=[12,220,18,30]`、`peak=220`、`max_contrast=208`。
- `compare-images` 把精片降到缩片共同精度后与实际缩片逐站比较，两站 delta 均为 0。
  比较集是一组回执 JSON 数组；跨格式比较时两份文档使用同一工单片盒标识
  （脚本在离线比较文件中统一为 `gsb-strong-format-pair`），库内登记的回执仍各属各的
  物理片盒。

**收件台对一个物理片盒只登记一份制品**：`gsb-daily` 领取缩片后 `actions.pickup=1`；
原样重送缩片计划票只返回同一份计划（`commit-plan` 记录仍为 1）；再提交精片计划会被
`the physical strip already has a different plan` 拒绝；重复 `pickup` 返回同一张回执，
不会产生第二件制品。

## 3. 签收窗：正常启动 vs 第 4 格慢启动（同一获准精片证据）

两个独立片盒安装同构的获准精片计划（各自票据中的 `film` 字段不同，证据同为
`certain=3/possible=3/total=4/cutoff=3`），都从**实际领取入口**对照：

- `gsb-full-ok`：`wake 2` → `expose 5` → 完成格 7 ≤ due 8 → `pickup` 成功，回执
  `at=7` 的完整精片。
- `gsb-full-late`：`wake 4` → `expose 5` → 物理上在第 9 格才 `ready`（`box.now=9`）
  → `pickup` 业务拒绝（CLI 退出码 2，HTTP `POST /strips/gsb-full-late/pickup`
  带 JSON `null` 体返回 400）：
  `actual completion grid 9 is after receiving window due 8; late artifact cannot be signed for`。
  拒绝不写回执、不写 pickup 事件；换新进程再次领取仍被拒绝。计划证据本身正确
  （截止 3 的 3/4 保证），但**签收只认实际完成格**——这修复了“已获准片盒在接收窗
  关闭后仍被签收”的缺口，守门点在 `exposure/reader.py:delivery`。

## 4. 交班验机：跨进程接手已显影片盒

每次 CLI 调用都是独立进程、打开同一个 SQLite 库；脚本把以下每一步都作为单独的
`python3 -m lanterndesk --db <db> ...` 进程执行。

### 4a. 正常停灯（停 1 格）→ 赶上收片窗 → 领取完整精片

片盒 `gsb-hand-ok`（第 2 格开灯的合格精片）：

```bash
python3 -m lanterndesk --db "$DB" open   gsb-hand-ok examples/strip.json
python3 -m lanterndesk --db "$DB" feed   gsb-hand-ok examples/coarse.json
python3 -m lanterndesk --db "$DB" feed   gsb-hand-ok examples/near-strong.json
python3 -m lanterndesk --db "$DB" plan   gsb-hand-ok --format full > ticket.json
python3 -m lanterndesk --db "$DB" commit-plan gsb-hand-ok ticket.json
python3 -m lanterndesk --db "$DB" wake   gsb-hand-ok 2   # now=2, spent=0
python3 -m lanterndesk --db "$DB" expose gsb-hand-ok 3   # now=5, spent=3, phase=lit
python3 -m lanterndesk --db "$DB" pause  gsb-hand-ok 1   # now=6, spent=3, phase=dark
# —— 配置进程退出；以下全部由新进程用同一库接手 ——
python3 -m lanterndesk --db "$DB" delivery-time gsb-hand-ok
#   remaining=2, finish_if_continuous=8, remaining_fits=true
python3 -m lanterndesk --db "$DB" resume  gsb-hand-ok      # phase=lit, now=6, spent=3 保留
python3 -m lanterndesk --db "$DB" expose  gsb-hand-ok 2   # now=8, spent=5, ready
python3 -m lanterndesk --db "$DB" pickup  gsb-hand-ok > hand-ok-receipt.json
#   at=8, format=full, width=4, P2 单行 12 220 18 30（恰好 due 格，允许）
python3 -m lanterndesk --db "$DB" read-image hand-ok-receipt.json
python3 -m lanterndesk --db "$DB" bound-plan gsb-hand-ok          # 原票/摘要跨进程读回
python3 -m lanterndesk --db "$DB" commit-plan gsb-hand-ok ticket.json  # 原票原样重送
python3 -m lanterndesk --db "$DB" pickup gsb-hand-ok | cmp - hand-ok-receipt.json  # 原票读回一致
python3 -m lanterndesk --db "$DB" integrity gsb-hand-ok           # matches=true
```

接手可行性按**剩余剂量**计算：`resume` 的窗口门是
`box.now + (plan.duration - box.spent) <= due`（`permit/approval.py:permit_for_resume`），
而不是旧实现里的 `now + 全剂量`。停灯只走过时钟、保留已完成剂量，所以本例投影完成格
`6+2=8`，可以继续并实际领取完整精片。

### 4b. 停灯延长一格（停 2 格）→ 接手即赶不上 → 保持现场、无领取件

片盒 `gsb-hand-late` 同样 wake=2、expose=3，随后 `pause 2`：

```text
box = {phase: dark, now: 7, spent: 3, wake: 2}
delivery-time -> remaining=2, finish_if_continuous=9, remaining_fits=false
resume  -> 退出码 2: remaining exposure cannot finish inside the receiving window
pickup  -> 退出码 2: physical exposure is not ready（phase 仍为 dark）
status  -> receipt=null，box 原样保留
actions  -> 没有 pickup 事件；events 最后一条 verb=pause
integrity -> matches=true, changed=[]
```

失败的 `resume` 在同一 SQLite 事务里回滚，不追加事件、不改状态；现场记录（状态行与
`lamp_events`）跨进程完整可读，但不产生任何领取件。

## 5. 一键复跑与回归测试

```bash
# 一键对照（默认在 /tmp 下新建带时间戳的运行目录；全部自检断言通过才退出 0，
# 日志逐行打印 ok，末尾给出运行目录与关键回执路径）
bash scripts/gsb_walkthrough.sh

# 保留运行产物、固定 HTTP 端口
LANTERNDESK_RUN_DIR=/tmp/gsb-run LANTERNDESK_HTTP_PORT=23399 \
  bash scripts/gsb_walkthrough.sh

# 全量回归（含新增 test_gsb_chain：纯边界数学、准入差异、CLI 退出码、
# HTTP 400、真实子进程跨进程交班，以及对本脚本的端到端复跑）
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests -v
```

脚本覆盖：第 0 步原 `demo`；第 1 步两组证据数值与顺序/同义切点等价；第 2 步弱组精片
被拒、缩片交付到第 5 格；第 3 步日常缩片默认策略、唯一制品、原票重送、格式不可互换、
精片点位细节与 `compare-images`；第 4 步正常/慢启动从领取入口对照；第 5 步两个跨进程
交班盒；第 6 步 HTTP `healthz`、迟到领取 400、证据 POST。

## 6. 本次改动与沿用规则

改动仅三处业务守门/算法，外加脚本、文档与测试：

- `src/lanterndesk/forecast/admission.py`：`forecast` 改为合并**全部相容报告**的原子
  区间包络（certain/possible），删除只取档数最少报告并用箱中点的估计；返回结构与
  `eligible` 3/4 规则不变。
- `src/lanterndesk/exposure/reader.py`：`delivery` 增加实际完成格 `at > due` 拒签。
- `src/lanterndesk/permit/approval.py`：`permit_for_resume` 改为按剩余亮灯剂量核算窗口。

沿用未动：不相容报告拒绝（`histogram.snapshot/anchors/matched_inputs`）、计划安装后
冻结报告与物理片盒单一格式（`Workbench.commit-plan`）、计划票与回执的原字典幂等重送、
SQLite 单事务写入与 `integrity` 重建、CLI 退出码 2 / HTTP 400 的业务拒绝约定、
Python 3.11 标准库约束、`demo` 正常演练以及 CLI/HTTP 双入口。
