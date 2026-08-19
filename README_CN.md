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

## 6. 本地 Plugin

`--plugin-file` 可重复指定，并适用于 `distribute`、`evaluate`、`value`、`price`、`run`。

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

## 7. 扩展内置组件

- Distribution：继承 `BaseDistribution`，返回 `DistributionBatch`，用 `register_distribution` 注册。
- Evaluation：继承 `BaseMetric`，返回 `MetricResult`，用 `register_metric` 注册。
- Valuation：继承 `BaseValuator`，返回 `ValueResult`，用 `register_valuator` 注册。
- Pricing：继承 `BaseMarketMechanism`，返回 `PricingResult`，用 `register_mechanism` 注册。

成熟的内置组件还需在对应 registry 的 `import_builtin_*` 中导入，并补 YAML、测试和文档。

## 8. 测试与代码检查

```bash
python -m pip install -e ".[dev]"
pytest -q
ruff check src tests plugins
```

测试覆盖：旧三层 pipeline、新四层 pipeline、确定性参数构造、manifest 完整性、真实 JSONL 物化、group/time split、合成偏移以及 plugin 加载。

## 9. 数据治理

`distribution_manifest.json` 提供可复现 provenance，但不等于法律授权。在下载、变换、评估、估值或定价前，必须确认：

- 数据许可证、访问条款与再分发/销售权限；
- 个人信息、同意基础、脱敏与安全要求；
- 数据保留、删除、跨境和行业合规要求；
- 上游数据集及模型生成数据的限制。

## 10. License

MIT License，见 [LICENSE](LICENSE)。
