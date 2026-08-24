# 第三阶段：数据市场机制 Benchmark 与长序列实验

第三阶段保持 DVMK 的四层主结构不变，也不修改 Valuation 的指标函数形式。新增
Benchmark 是 Pricing 之上的研究实验编排能力：它读取已有 `value_results.json`，
复用同一组 Pricing 机制接口，在受控的报价策略、供需条件、时间轮次和随机重复下
比较市场结果。

## 1. 实验矩阵

一个配置可以定义：

```text
mechanism × bid policy × ordered round × repetition
```

其中 mechanism 仍由 `BaseMarketMechanism` registry 提供，bid policy 复用 Pricing
的 truthful、shaded 或 explicit entries 表达；round 可以修改真实价值、供给、需求
和 market context；repetition 为随机机制或 plugin 提供独立且可复现的 seed。

这使 Data-in-Market 研究可以固定上游 Distribution/Evaluation/Valuation，只改变机制；
也可以固定机制，把第二阶段构造的供应商异质、重叠、长尾、缺失或漂移数据的估值
结果作为不同实验输入。

一个 benchmark 还可以声明多个命名 `instances`，分别引用 IID、供应商重叠、长尾或
漂移场景所产生的 valuation artifact。`instance_id` 会保留在逐轮、序列和汇总产物中，
各输入文件分别记录 SHA-256，避免把不同数据条件在聚合时混为一组。

## 2. 真实价值与报价分离

Benchmark 同时保留：

- round-specific true value；
- reported/shaded bid；
- mechanism 自己报告的 welfare。

因此报价压低不会被误当成数据真实价值下降。Runner 会从 allocation 重新计算 true
welfare、reported welfare、buyer utility、payments、revenue 等指标。若组合分配或采购
结果无法与普通 buyer-product value 对齐，则明确报告 value coverage 不完整，而不是
把未知价值静默当作零并继续给出 IR 结论。

## 3. 通用机制性质检查

统一协议能可靠检查的性质包括：

- capacity feasibility；
- demand feasibility；
- non-negative payments；
- true value 覆盖完整时的 buyer IR；
- 明确提供 seller payout 时的 weak budget balance。

不能由统一结果接口识别的性质返回 `null/not_applicable`。这些检查不能替代 DSIC、
BIC、core、false-name resistance 或均衡分析；更强结论仍应由机制专用诊断、偏离实验
或形式证明给出。

## 4. 长序列实验

每个 mechanism-policy-repetition 组合形成独立序列。round 支持：

- 全局 value multiplier；
- buyer/product-specific multiplier；
- `active_buyers` / `active_products` 到达和退出；
- round-specific `bid_policy` 覆盖；
- 分轮供给、需求和市场上下文；
- cumulative 与 discounted 指标；
- diagnostics 到下一轮 market context 的显式状态传递。

例如 `contextual_bandit_posted_price` 可通过：

```yaml
state_handoff: [bandit_state]
```

连续学习。缺失状态路径会立即报错，不会静默重置。

## 5. 产物

主产物为 `dvmk.market_benchmark/v1`，并引用：

- `benchmark_runs.jsonl`：每次机制运行的配置维度、seed、指标、性质、allocation、
  payment 和原始 diagnostics；
- `benchmark_sequences.jsonl`：每条长序列的累计/折现指标；
- `market_benchmark.json`：维度、汇总统计、性质通过情况、artifact SHA-256 和
  DVMK 运行元数据。

直接运行：

```bash
dvmk benchmark \
  --config configs/benchmark/phase_three_market_benchmark.yaml \
  --output outputs/demo/market_benchmark
```

完整配置说明、指标语义和扩展边界见
[`src/dvmk/benchmark/README.md`](../src/dvmk/benchmark/README.md)。
