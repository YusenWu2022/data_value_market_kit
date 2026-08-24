![Data worth pipeline](logo.PNG)

# Data Value Market Kit（DVMK）

DVMK 是一个配置驱动的数据市场参考实现，现包含四个彼此解耦、又能通过标准文件接口串联的层：

```text
真实数据集 / 数据目录 / 数据分布构造函数
  -> 数据分布层：命名数据源 + 可复现 provenance manifest
  -> 评估层：按模态计算质量指标 -> evaluation vector
  -> 估值层：结合买方与任务 -> value scalar
  -> 定价层：市场机制 + bids + 供需 -> allocation + payment
```

原有的“评估 → 估值 → 定价”三阶段用法保持兼容；新增的数据分布层是可选前置层。四层均通过落盘产物连接，因此可以跑完整 pipeline，也可以从任意中间产物开始。

英文说明见 [README.md](README.md)。

## 1. 安装

所有命令都应在仓库根目录执行：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
dvmk --help
```

Windows PowerShell 的激活命令为 `.venv\Scripts\Activate.ps1`。

可选依赖：

```bash
python -m pip install -e ".[video]"    # OpenCV、scikit-image、视频工具
python -m pip install -e ".[dataops]"  # pandas、scikit-learn、cleanlab
python -m pip install -e ".[datasets]" # Hugging Face Datasets
python -m pip install -e ".[llm]"      # LiteLLM judge
python -m pip install -e ".[all]"      # 全部可选依赖
```

最小 demo 只依赖 PyYAML，不需要 GPU。

## 2. 五分钟跑通四层

```bash
dvmk run --config configs/pipeline/distribution_end_to_end.yaml
```

产物结构：

```text
outputs/distribution_demo/
├── distribution/
│   ├── distribution_manifest.json
│   └── *.jsonl
├── evaluation/
│   ├── evaluation_vector.json
│   └── metric_results.json
├── valuation/value_results.json
├── pricing/payments.json
└── reports/report.md
```

逐层运行同一个流程：

```bash
# 1. 构造/物化数据分布。
dvmk distribute \
  --config configs/distribution/minimal_multimodal.yaml \
  --output outputs/demo/distribution

# 2. 从 manifest 读取并校验数据，然后评估。
dvmk evaluate \
  --config configs/evaluation/multimodal_minimal.yaml \
  --distribution-manifest outputs/demo/distribution/distribution_manifest.json \
  --output outputs/demo/evaluation

# 3. 把 evaluation vector 转为买方/任务相关的 value。
dvmk value \
  --config configs/valuation/minimal_user_task_value.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/demo/valuation

# 4. 运行市场机制。
dvmk price \
  --config configs/pricing/second_price_market.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/pricing
```

原三层 demo 仍然可运行：

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

## 3. 数据分布层

数据分布层把不同来源统一成命名 JSONL 与 `distribution_manifest.json`。manifest 中包含 schema 版本、随机种子、provider、字段、样本数、SHA-256、变换审计信息和 split 信息；文件路径相对 manifest 解析，因此整个目录可以一起移动。评估层默认检查样本数与哈希，避免上游数据在评估前被静默替换。

### 3.1 内置 provider

| Provider | 数据来源/构造方式 | 依赖 |
|---|---|---|
| `dataset.local` | 本地或 HTTP(S) 的 JSONL、JSON、CSV、TSV、text | core |
| `dataset.huggingface` | Hugging Face Hub 或本地 builder；支持 split/revision/streaming | `.[datasets]` |
| `dataset.sklearn` | sklearn 内置真实数据集、OpenML name/id | `.[dataops]` |
| `synthetic.parametric` | 参数统计分布、相关高斯组、线性/阈值/logistic 标签关系 | core |
| `synthetic.sklearn` | classification、regression、blobs、moons、circles | `.[dataops]` |

`synthetic.parametric` 可构造 categorical、Bernoulli、uniform、integer、normal、lognormal、exponential、beta、gamma、triangular、Poisson、sequence、UUID 和 constant 字段。

### 3.2 分布变换

按 YAML 顺序支持：

- `filter`、`sample`、`bootstrap`：经验分布筛选与重采样；
- `label_shift`：按目标类别比例重采样；
- `covariate_shift`：通过指数倾斜重要性重采样构造协变量偏移；
- `missingness`：构造可控 MCAR 风格缺失；
- `numeric_noise` / `measurement_noise`：数值测量噪声；
- `label_noise` / `concept_shift`：标签或条件关系变化；
- `shuffle`、`duplicate`：顺序与重复实验。

这些是透明、可复现的 benchmark 构造器；生产研究仍应说明为什么某种变换能代表真实部署变化。

### 3.3 Split

| Method | 用途 |
|---|---|
| `random` / `iid` | 普通 IID train/validation/test |
| `stratified` | 在各 split 中近似保持标签比例 |
| `group` / `domain` | 按用户、医院、站点、地区等整体隔离，避免泄漏 |
| `temporal` / `stream` | 按时间生成过去/未来或持续学习 experience |
| `predefined` | 保留数据提供方或 benchmark 给出的官方 split |

无额外依赖的合成偏移示例：

```bash
dvmk distribute \
  --config configs/distribution/synthetic_shifted_tabular.yaml \
  --output outputs/demo/synthetic_distribution
```

`configs/distribution/` 还提供经验 bootstrap、sklearn Iris 真实目录数据以及 Hugging Face 本地 JSON builder 示例；后两者分别需要 `.[dataops]` 和 `.[datasets]`。

完整配置、接口与开源实践调研见 [数据分布层说明](src/dvmk/distribution/README.md)。

### 3.4 开源实践覆盖

本层综合但不复制以下项目的做法：

- Hugging Face Datasets：多格式、多模态、流式目录数据加载；
- OpenML / scikit-learn：可复现的数据目录查询与经典 `make_*` 构造器；
- WILDS：真实世界 distribution shift 与官方 split；
- DomainBed：domain-first 组织和 held-out domain 评估；
- Avalanche：按时间/experience 组织持续学习 stream；
- SDV：从真实表学习合成分布、metadata 与 constraints。

DVMK 不重新分发这些项目的数据。使用者仍须检查具体数据集的许可证、访问条款、隐私要求以及是否允许再分发或销售。

## 4. 四层文件接口

| 层 | 输入 | 主输出 | 下游 |
|---|---|---|---|
| Distribution | provider/dataset YAML | `distribution_manifest.json` + JSONL | Evaluation |
| Evaluation | 直接 JSONL 和/或 distribution manifest | `evaluation_vector.json` | Valuation |
| Valuation | evaluation vector + buyer/task/rights/cost | `value_results.json` | Pricing |
| Pricing | values + bids/supply/demand/mechanism | `payments.json` | 业务系统/报告 |

Evaluation vector 是可复用的质量表示，不是价格：

```json
{
  "product_id": "demo_multimodal_pack",
  "metrics": {
    "text_diversity": 0.70,
    "image_format_quality": 0.95,
    "multimodal_integrity": 1.0
  }
}
```

估值层进一步结合具体买方、任务权重、授权权利和采用成本。同一数据产品可对不同买方产生不同 value。定价层再结合 bids、供需与机制规则，产生 allocation、payment、seller revenue、welfare 和 diagnostics。

## 5. 评估层

最小内置指标：

| 模态 | Metric | 作用 |
|---|---|---|
| Text | `text.lexical_diversity` | 文本 token 多样性 |
| Image | `image.metadata_quality` | 宽高与格式 metadata |
| Audio | `audio.metadata_quality` | 时长、采样率、格式、声道 |
| Video | `video.motion_metadata` | 时长、fps、分辨率、运动 metadata |
| Multimodal | `multimodal.package_integrity` | 必需模态完整性 |

Cleanlab、embedding MMD、LiteLLM 与原始视频分析属于可选依赖能力，详见 [evaluation README](src/dvmk/evaluation/README.md)。

仅运行原始视频配置：

```bash
python -m pip install -e ".[video]"
dvmk evaluate \
  --config configs/evaluation/video_cv_quality.yaml \
  --output outputs/demo/video_evaluation
```

注意：仓库中的 video JSONL 是 metadata 示例。原始视频指标会根据配置与文件可用性给出 diagnostics；要获得有意义的 CV 得分，应把 `path` 指向真实视频。

## 6. 多格式用户需求导入与偏好估值

估值配置不再要求把所有 buyer/task 都手写在一个 YAML 中。`valuation.requirements` 和可重复使用的 CLI 参数 `--requirements` 支持 JSON、YAML、JSONL/NDJSON、CSV、TSV；多个来源按顺序合并，相同 `user_id`/`task_id` 的后续记录覆盖前面的字段，配置文件内联内容最后生效。

```yaml
valuation:
  requirements:
    - path: ../../exports/buyers.csv
      column_mapping: {buyer: user_id, type: record_type}
    - path: ../../exports/tasks.jsonl
    - path: ../../exports/preferences.yaml
```

```bash
dvmk value \
  --config configs/valuation/reflective_symbolic_value.yaml \
  --eval-vector examples/data/formal_value_evaluation.json \
  --requirements exports/latest_preferences.jsonl \
  --output outputs/reflective_value
```

CSV/TSV 用 `record_type=user|task|preference|rights|cost` 区分记录；`rights_bundle.multiplier` 这样的点号列会自动展开为嵌套对象。JSONL 每行可以是一条 typed record。task 可用 `user_id`/`user_ids` 绑定买方，user 可用 `task_ids` 绑定任务；否则 runner 保持原有的 `users × tasks` 笛卡尔积。用户或任务内的 `rights_bundle`/`cost_context` 会覆盖全局值。

新增 `valuation.reflective_symbolic`，可同时消费两类偏好：

```yaml
# 绝对 rating
- metrics: {accuracy: 0.92, coverage: 0.80, privacy_risk: 0.10}
  rating: 9.0

# pairwise preference
- preferred: {accuracy: 0.92, coverage: 0.80, privacy_risk: 0.10}
  rejected: {accuracy: 0.78, coverage: 0.72, privacy_risk: 0.35}
```

算法先构造一次项、平方项和交互项，再联合优化归一化 rating loss 与 Bradley–Terry pairwise loss，并使用 L1/L2、单调约束和确定性剪枝控制复杂度。每轮 self-reflection 审计 pairwise accuracy、rating RMSE、单调性与活跃项数量；规则模式会移除造成单调性失败的非线性交互，并在无改进时降低学习率。最终会输出类似 `sigmoid(c + w1*accuracy + w2*coverage + w3*accuracy*coverage)` 的形式化表达，而不是不可审计的黑盒权重文件。

`reflection_mode: rules` 无额外依赖。`llm`/`hybrid` 模式通过 LiteLLM 让大模型基于当前表达与审计结果提出 `remove_terms`、`monotonicity`、`rationale` 三类 JSON 修订；实现会过滤其他字段，绝不会执行模型生成的 Python/代码。生产使用时应先去除偏好日志中的个人与敏感信息，固定 provider/model/temperature，并保存 `formal_value_model.reflection_history`。

完整字段、合并规则、分段模型、验证建议及故障排查见 [估值层详细说明](src/dvmk/valuation/README.md)。随仓库可直接运行的示例是 `configs/valuation/reflective_symbolic_value.yaml`，输入位于 `examples/requirements/`。

## 7. 机制设计定价扩展

新增三个可通过统一 `dvmk price` runner 使用的 research-oriented 机制：

| 机制 | 适用市场 | 核心算法 | 重要边界 |
|---|---|---|---|
| `pricing.core_selecting_auction` | 数据互补、组合包 bid | 精确子集 winner determination；VCG 起点；联盟 core 约束 water-filling 修正 | 非 DSIC；指数复杂度，仅适合小市场 |
| `pricing.contextual_bandit_posted_price` | 重复销售、有限价格档 | 每个 product-price arm 的 ridge/LinUCB 转化率学习；收入 UCB 选价 | context 可操纵时不能声称激励相容 |
| `pricing.proportional_share_procurement` | 固定预算采购供应商数据 | contribution/cost 排序、proportional-share 准入、二分临界支付 | 假设单参数成本和公开可加贡献 |

组合拍卖会枚举每个 bidder coalition 的 seller-revenue core 不等式。典型例子中，一个整包 bid 为 100，两个互斥单品 bid 各为 70：单品方案以 welfare 140 获胜，但 VCG 总支付只有 60，会被整包联盟阻塞；core-selecting 支付会把两人的总支付抬到 100，同时检查 payment 不超过 winner bid。`diagnostics` 给出 VCG 起点、core uplift、binding coalition、最大 core deficit、IR 和复杂度。

上下文动态定价会把每轮的 `(A, b, trials)` 状态写到 `diagnostics.bandit_state`，下一批把它放入 `market_context.bandit_state` 即可继续学习。正式离线评估还应记录实际展示价格、policy/version、context、accepted 与库存状态，否则选择性曝光会造成偏差。

预算采购会为每个选中单位计算 numeric critical cost，并同时输出单位临界支付、supplier 合计、剩余预算、IR 与 budget-feasible 检查。它延续 Singer (2010) 的 proportional-share budget-feasible 机制族；组合拍卖对应 Day–Raghavan / Day–Cramton 的 core-selecting 研究线；动态定价采用 Li et al. (2010) LinUCB 基础并改写为 posted-price revenue objective。它们是带边界检查的研究参考实现，不代表生产规模求解器，也不应脱离假设宣称一般真实性或最优性。

可运行配置：

```bash
dvmk price --config configs/pricing/core_selecting_auction.yaml \
  --values outputs/demo/valuation/value_results.json --output outputs/pricing/core
dvmk price --config configs/pricing/contextual_bandit_posted_price.yaml \
  --values outputs/demo/valuation/value_results.json --output outputs/pricing/bandit
dvmk price --config configs/pricing/proportional_share_procurement.yaml \
  --values outputs/demo/valuation/value_results.json --output outputs/pricing/procurement
```

更完整的输入 schema、公式、研究来源、机制选择表和 benchmark 指标见 [定价层详细说明](src/dvmk/pricing/README.md)。

## 8. 市场机制 Benchmark 与长序列实验

新增 `dvmk benchmark`，直接读取既有 Valuation 产物并复用 Pricing registry，不改变
四层接口：

```bash
dvmk benchmark \
  --config configs/benchmark/phase_three_market_benchmark.yaml \
  --output outputs/demo/market_benchmark
```

配置可以构造 `机制 × 报价策略 × 有序时间轮次 × 重复实验` 的受控矩阵。每轮可以调整
全局、买方或产品价值倍率，以及 supply、demand 和 market context；有状态机制可以把
指定 diagnostics（如 `bandit_state`）显式传给下一轮。产物同时包含逐轮指标、序列累计/
折现指标、实验维度、运行元数据、记录数和 SHA-256。

Runner 分开计算真实价值 welfare、reported-bid welfare 和机制自身报告的 welfare，并检查
容量、需求、支付非负、可识别时的买方 IR 与弱预算平衡。接口不能识别的性质明确标为
`not_applicable`，不会据此声称 DSIC、BIC、core 或均衡性质。完整说明见
[第三阶段设计](docs/research_benchmark_phase3_CN.md)和
[Benchmark 包文档](src/dvmk/benchmark/README.md)。

## 9. 策略仿真、统计分析与实验 Lineage

第四阶段增加轻量重复市场仿真。参与者只表达 buyer ID、已有 valuation products、报价
strategy 和显式 JSON state，不封装业务账户或角色。内置 truthful、fixed/adaptive
shading、epsilon-greedy shading 和 budget pacing：

```bash
dvmk simulate \
  --config configs/simulation/phase_four_strategy_simulation.yaml \
  --output outputs/demo/market_simulation
```

第五阶段在校验 Benchmark artifact 路径、SHA-256 和记录数后，生成带性质约束的排行榜、
paired bootstrap 比较、失败 witness 和贯穿 distribution/valuation/benchmark/analysis 的
lineage：

```bash
dvmk analyze \
  --config configs/analysis/phase_five_market_analysis.yaml \
  --benchmark outputs/demo/market_benchmark/market_benchmark.json \
  --output outputs/demo/market_analysis
```

策略仿真不被描述为均衡或 no-regret 证明，bootstrap 区间也不能修复有偏或不独立的实验
设计。完整说明见 [第四、第五阶段设计](docs/research_phases4_5_CN.md)、
[Simulation 文档](src/dvmk/simulation/README.md)和
[Analysis 文档](src/dvmk/analysis/README.md)。

## 10. 本地 Plugin

`--plugin-file` 可重复指定，并适用于 `distribute`、`evaluate`、`value`、`price`、`benchmark`、`simulate`、`run`。

数据分布 plugin：

```bash
dvmk distribute \
  --plugin-file plugins/distribution/example.py \
  --config configs/distribution/plugin_random.yaml \
  --output outputs/demo/plugin_distribution
```

评估 plugin：

```bash
dvmk evaluate \
  --plugin-file plugins/evaluation/custom_text_metric.py \
  --config configs/evaluation/plugin_text_count.yaml \
  --output outputs/demo/plugin_evaluation
```

估值 plugin（先执行第 2 节的评估命令）：

```bash
dvmk value \
  --plugin-file plugins/valuation/task_fit_bonus.py \
  --config configs/valuation/plugin_task_fit_bonus.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/demo/plugin_valuation
```

定价 plugin（先执行第 2 节的估值命令）：

```bash
dvmk price \
  --plugin-file plugins/pricing/simple_posted_price.py \
  --config configs/pricing/plugin_simple_posted_price.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/plugin_pricing
```

更多说明见 [plugins/README.md](plugins/README.md)。

## 11. 扩展内置组件

- Distribution：继承 `BaseDistribution`，返回 `DistributionBatch`，用 `register_distribution` 注册。
- Evaluation：继承 `BaseMetric`，返回 `MetricResult`，用 `register_metric` 注册。
- Valuation：继承 `BaseValuator`，返回 `ValueResult`，用 `register_valuator` 注册。
- Pricing：继承 `BaseMarketMechanism`，返回 `PricingResult`，用 `register_mechanism` 注册。

成熟的内置组件还需在对应 registry 的 `import_builtin_*` 中导入，并补 YAML、测试和文档。

## 12. 测试与代码检查

```bash
python -m pip install -e ".[dev]"
pytest -q
ruff check src tests plugins
```

测试覆盖：旧三层 pipeline、新四层 pipeline、确定性参数构造、manifest 完整性、真实 JSONL 物化、group/time split、合成偏移以及 plugin 加载。

## 13. 数据治理

`distribution_manifest.json` 提供可复现 provenance，但不等于法律授权。在下载、变换、评估、估值或定价前，必须确认：

- 数据许可证、访问条款与再分发/销售权限；
- 个人信息、同意基础、脱敏与安全要求；
- 数据保留、删除、跨境和行业合规要求；
- 上游数据集及模型生成数据的限制。

## 14. License

MIT License，见 [LICENSE](LICENSE)。
