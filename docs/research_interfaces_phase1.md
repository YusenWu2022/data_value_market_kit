# 第一阶段研究接口

本阶段保持 DVMK 的核心语义不变：Evaluation 产生指标，Valuation 用显式指标函数产生用户/任务相关价值，Pricing 根据价值、报价和市场机制产生配置与支付。新增设施用于承载细粒度贡献指标、重复任务效用计算、可复现实验以及多任务定价输入，不引入新的顶层业务层。

## 1. 主产物版本与运行元数据

三个主产物分别使用：

```text
dvmk.evaluation/v2
dvmk.valuation/v2
dvmk.pricing/v2
```

每个主产物都保留原有字段，并增加 `schema_version` 和 `run_metadata`。后者记录：

- stage、run ID 和 DVMK 版本；
- seed；
- 配置路径及 SHA-256；
- 输入 artifact 的路径、SHA-256 和大小；
- UTC 开始/结束时间及运行秒数；
- 去重后的 warnings。

Valuation 和 Pricing 仍接受没有 `schema_version` 的旧产物，但会在 `run_metadata.warnings` 中记录 legacy 输入。未知 schema 会被拒绝，避免静默误读。

所有 JSON、JSONL 和文本产物先写入同目录临时文件，再用原子替换发布，减少中断运行产生半截产物的风险。

## 2. Evaluation 细粒度指标

`MetricResult` 原有构造方式保持兼容，并增加两个可选字段：

```python
MetricResult(
    name="contribution.group_loo",
    value=0.81,
    level="group",
    modality="tabular",
    dimension="task_contribution",
    details={"num_groups": 8},
    artifacts={"group_scores": "artifacts/contribution.group_loo.group_scores.jsonl"},
    statistics={"std": 0.07, "num_observations": 8},
    granularity_key="supplier_id",
)
```

标准 level 为：

| Level | 含义 | 标准 ID | 标准 artifact key |
|---|---|---|---|
| `dataset` | 整个数据集 | — | — |
| `product` | 整个数据产品 | — | — |
| `sample` | 记录/样本 | `sample_id` | `sample_scores` |
| `group` | 数据组或来源分组 | `group_id` | `group_scores` |
| `source` | 命名数据源 | `source_id` | `source_scores` |
| `window` | 时间窗口 | `window_id` | `window_scores` |

主 evaluation vector 仍然只保存可复用汇总值。较大的记录级、组级或窗口级分数写入 JSONL artifact。每行至少包含标准 ID 和有限数值 `score`。

Metric 通过 runner 注入的 writer 安全写入：

```python
def compute(self, data, metadata=None, context=None):
    rows = [
        {"group_id": "supplier_a", "score": 0.73},
        {"group_id": "supplier_b", "score": 0.89},
    ]
    path = context["artifact_writer"].write_scores(rows, level="group")
    return MetricResult(
        name=self.name,
        value=0.81,
        level="group",
        modality=self.modality,
        dimension=self.dimension,
        details={"num_groups": len(rows)},
        artifacts={"group_scores": path},
        granularity_key="supplier_id",
    )
```

Writer 会检查 level、ID、重复 ID、数值类型、有限性和安全文件名。Runner 会检查声明的细粒度 artifact 是否存在、是否位于本次 Evaluation 输出目录中，并将相对路径写入产物，使整个目录可移动。

## 3. Contribution metric 的 task utility

LOO、Shapley、Banzhaf 等 Evaluation 指标需要反复计算一个数据子集的下游任务效用。该能力是 Evaluation 内部公共工具，不是新的 pipeline 层。

Metric 配置可以声明：

```yaml
evaluation:
  seed: 42
  task_utility_cache:
    enabled: true
    path: outputs/shared_cache/task_utility
  metrics:
    - name: contribution.example
      source: train
      task_utility:
        name: task.sklearn_classification
        evaluation_source: validation
        cache: true
        params:
          target_field: label
          feature_fields: [x1, x2, region]
          metric: accuracy
          seed: 42
```

Metric 中使用：

```python
utility = context["task_utility"]
validation = context.get("task_utility_evaluation_data")
result = utility.evaluate(
    coalition_rows,
    evaluation_data=validation,
    context={"fold": "official_validation"},
)
```

当前提供两个可选 sklearn backend：

- `task.sklearn_classification`：accuracy、balanced accuracy、macro F1；
- `task.sklearn_regression`：R²、negative MSE。

需要安装 `.[dataops]`。第三方 task utility 可通过 `register_task_utility` 注册，不改变 Metric 接口。

缓存采用 JSON 内容寻址，key 同时包含：

- cache schema；
- task utility 名称和参数；
- 有顺序的训练子集；
- 固定评估集；
- metric 提供的 JSON context。

缓存条目会校验 schema 和 key，并采用原子写入。Evaluation 主产物中的 `task_utility_cache` 记录 hit/miss，便于检查 coalition cache 是否实际生效。context 应只包含稳定、可 JSON 序列化的实验条件，不能传入临时对象或进程相关状态。

## 4. Valuation 保持指标函数形式

Valuation 的调用协议没有改变：

```python
valuator.value(
    evaluation_vector,
    user_context,
    task_context,
    rights_bundle,
    cost_context,
)
```

贡献算法产生的记录级或组级结果仍属于 Evaluation 指标；Valuation 负责用显式函数将质量、分布适配、贡献、风险等指标转换为用户/任务相关 value。第一阶段不引入新的 Utility 顶层层次，也不要求已有 valuator 修改。

## 5. Pricing 的多任务价值

旧 Pricing 机制继续接收：

```text
values[buyer_id][product_id]
```

但 runner 不再通过后写入行静默覆盖同一买家、同一产品的其他 task。完整输入同时通过以下方式保留：

```text
market_context.value_records
market_context.task_values[buyer_id][task_id][product_id]
```

它们也写入 `payments.json`，生成的 Bid 会保留 `task_id` 和聚合元数据。

当一个 `(buyer_id, product_id)` 有多个 task value 时，默认 `task_aggregation: error`。使用旧的二维 value 机制时必须明确选择：

```yaml
pricing:
  task_aggregation: max  # max | sum | mean | first | last
```

- `max`、`first`、`last` 会在生成的 Bid 中记录实际选中的 `task_id`；
- `sum`、`mean` 没有单个选中 task，但 Bid metadata 保存全部 `task_ids`；
- 相同 buyer/task/product 的重复估值、非有限 value 和待聚合的不同 currency 都会被拒绝。

新机制可以直接消费 `market_context.task_values`；旧机制无需修改。这样既保留现有机制库，又不会丢失研究实验的 task 维度。

## 6. 开发与验证约束

新增细粒度 Metric 或 task utility 时至少测试：

1. 同 seed 和同输入输出一致；
2. score 和 utility 不产生 NaN/Infinity；
3. score ID 唯一；
4. artifact 路径是相对于 Evaluation 输出目录的安全路径；
5. cache 首次 miss、再次 hit，并且参数或数据变化后 miss；
6. 缺失输入、空 coalition、单类别训练集有明确结果或 warning；
7. 多任务 value 不会被静默覆盖。

仓库第一阶段回归测试位于 `tests/test_phase_one_research_infrastructure.py`。
