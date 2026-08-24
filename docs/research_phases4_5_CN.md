# 第四、第五阶段：策略仿真、统计比较与实验 Lineage

第四、第五阶段继续保持 `Distribution → Evaluation → Valuation → Pricing` 不变。
新增能力位于研究实验生态中：第四阶段让报价 policy 在重复市场中演化，第五阶段对第三
阶段 benchmark 做经过完整性校验的统计比较、性质压力审计和 lineage 汇总。

## 第四阶段

参与者只是 `buyer_id + products + strategy + JSON state`，不是业务账户或角色系统。
策略通过 `decide` 产生标准 Pricing `Bid`，通过 `observe` 接收可观测成交结果。当前包含
truthful、固定 shading、自适应 shading、epsilon-greedy shading 和预算 pacing。默认
buyer-product 独立维护状态；预算类 policy 可以使用 participant scope 接收精确买方总支付，
每次决策使用稳定派生 seed。

Runner 继续使用 Valuation artifact、Pricing registry、Benchmark outcome metrics 和显式
mechanism state handoff。每轮记录真实价值、bid、策略诊断、状态快照、allocation、payment、
性质检查和累计/折现指标。多产品成交无法从公共 PricingResult 识别逐产品支付时，输出
`null`，不会臆造支付拆分。

## 第五阶段

Analysis 在读取 benchmark JSONL 前检查路径未逃逸、SHA-256 和 record count。排行榜可以
要求 capacity、demand、非负支付、value coverage 等性质；不满足约束的 observation 被
显式计数和排除，全部失败的组为 ineligible。机制和报价策略比较采用同 instance/round/
repetition 的 paired difference，并输出 seeded percentile-bootstrap 区间及 wins/ties/losses。

失败性质会进入 `failure_witnesses.jsonl`。`lineage.json` 连接 analysis config、benchmark、
run/sequence artifacts、valuation inputs、valuation schemas 和 distribution IDs，使第一至
第五阶段的研究产物可以回溯。

运行：

```bash
dvmk simulate --config configs/simulation/phase_four_strategy_simulation.yaml

dvmk benchmark --config configs/benchmark/phase_three_market_benchmark.yaml
dvmk analyze --config configs/analysis/phase_five_market_analysis.yaml
```

策略仿真不是 equilibrium/no-regret 证明，bootstrap 区间也不能修复不独立的重复实验或
有偏的市场实例。实现保留这些研究边界，不输出超出公共协议可识别范围的机制结论。
