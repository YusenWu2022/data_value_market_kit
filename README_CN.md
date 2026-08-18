<p align="center">
  <img src="logo.PNG" alt="Data Value Market Kit" width="720"/>
</p>

# Data Value Market Kit (DVMK)

**Data Value Market Kit** 是一个面向数据交易研究与原型验证的可扩展开源框架，把一条数据产品进入市场后的核心过程拆成三个彼此独立、可以单独替换的环节：

```text
Data Product
   │
   ▼
Evaluation  ──► reusable evaluation vector
   │
   ▼
Valuation   ──► buyer/task-specific value
   │
   ▼
Pricing     ──► allocation + payment + welfare diagnostics
```

仓库的目标不是提供一个固定的数据定价公式，而是提供一个**可复现、可比较、可扩展的实验骨架**：读者可以直接运行已有 evaluation / valuation / mechanism；研究者可以替换其中一个环节而保持其他环节不变；contributor 可以通过 registry 或本地 plugin 添加新的 metric、估值函数和市场机制。

> 当前仓库是一个 **minimal but working reference implementation**。README 中标为“当前已实现”的命令均对应现有代码路径；“研究扩展蓝图”中的模块是未来扩展接口设计，不会被描述成已经实现。

---

<a id="navigation"></a>
## 0. 按身份和任务快速跳转

第一次进入仓库不需要从头读完 README。先找到你当前要做的事情，点击对应 case：

### A. 我是框架使用者 / 实验复现者

| Case | 你想完成的事情 | 直接跳转 |
|---|---|---|
| U0 | 安装环境并确认 CLI 可用 | [U0：安装与环境检查](#case-u0) |
| U1 | 先跑通一个完整的 Evaluation → Valuation → Pricing demo | [U1：5 分钟跑完整 pipeline](#case-u1) |
| U2 | 只对现有样例数据做质量评估 | [U2：只运行 Evaluation](#case-u2) |
| U3 | 把自己的 JSONL 数据接入现有 metric | [U3：评估自己的数据](#case-u3) |
| U4 | 已经有 evaluation vector，只想做 buyer/task-specific valuation | [U4：只运行 Valuation](#case-u4) |
| U5 | 不写 Python，只通过 YAML 修改 buyer、task、rights 和 cost | [U5：配置一个新的估值场景](#case-u5) |
| U6 | 已经有 value results，只想运行一个市场机制 | [U6：只运行 Pricing](#case-u6) |
| U7 | 用同一组 values 横向比较多种 pricing mechanisms | [U7：比较多种市场机制](#case-u7) |
| U8 | 使用 Cleanlab 做标签质量评估 | [U8：Cleanlab label quality](#case-u8) |
| U9 | 用 preview/reference embedding 的 MMD 做分布匹配评估 | [U9：MMD distribution fit](#case-u9) |
| U10 | 用 LiteLLM 接入 LLM-as-a-judge 语义评估 | [U10：LLM judge](#case-u10) |

### B. 我是 contributor / 合作者

| Case | 你想贡献的代码 | 直接跳转 |
|---|---|---|
| C1 | 新增一个 evaluation metric | [C1：新增 Metric](#case-c1) |
| C2 | 新增一个 valuation function | [C2：新增 Valuator](#case-c2) |
| C3 | 新增一个 pricing / mechanism | [C3：新增 Mechanism](#case-c3) |
| C4 | 先用 plugin 快速试验，不改 core package | [C4：本地 Plugin 扩展](#case-c4) |
| C5 | 新增一种数据模态、数据字段或数据产品 manifest | [C5：扩展数据产品输入](#case-c5) |
| C6 | 新增一组可复现实验配置和测试 | [C6：新增 Experiment / Benchmark Case](#case-c6) |
| C7 | 准备正式 PR：测试、文档、注册、配置应该补什么 | [C7：Contributor 提交流程](#case-c7) |

### C. 我是研究者，想把 DVMK 扩展成数据市场 benchmark / simulator

| Research track | 推荐从哪里开始 | 直接跳转 |
|---|---|---|
| R1 | 数据在市场层面的 benchmark | [R1：Data-in-Market Benchmark](#case-r1) |
| R2 | 数据交易中的机制设计 benchmark | [R2：Mechanism Design Benchmark](#case-r2) |
| R3 | 用 LLM evolution 迭代估值函数 | [R3：LLM-evolved Valuation](#case-r3) |
| R4 | 多卖家、多买家、重复交易的数据市场模拟 | [R4：Data Market Simulation](#case-r4) |
| R5 | 长序 / 动态 / 时序数据交易 | [R5：Long-horizon Data Trading](#case-r5) |

---

<a id="case-u0"></a>
## U0. 安装与环境检查

### 目标

把仓库安装成 editable Python package，确认 `dvmk` CLI、测试和最小依赖都可用。

### Step 1：clone 并进入仓库

```bash
git clone https://github.com/YusenWu2022/data_value_market_kit.git
cd data_value_market_kit
```

如果你拿到的是 zip：

```bash
unzip data_value_market_kit.zip
cd data_value_market_kit
```

### Step 2：创建虚拟环境

Python 需要 **3.10+**。

Linux/macOS：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows PowerShell：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

检查版本：

```bash
python --version
```

### Step 3：安装最小版本

```bash
python -m pip install --upgrade pip
python -m pip install -e .
```

安装 contributor 开发依赖：

```bash
python -m pip install -e ".[dev]"
```

可选能力按需安装：

```bash
# OpenCV / video metrics
python -m pip install -e ".[video]"

# Cleanlab / MMD / data-centric operations
python -m pip install -e ".[dataops]"

# LiteLLM judge
python -m pip install -e ".[llm]"

# 全部可选依赖
python -m pip install -e ".[all]"
```

### Step 4：检查 CLI

```bash
dvmk --help
```

应该看到四个主命令：

```text
evaluate
value
price
run
```

继续检查一个子命令：

```bash
dvmk evaluate --help
```

### Step 5：运行测试

```bash
pytest -q
```

当前最小测试至少覆盖：

- end-to-end Evaluation → Valuation → Pricing；
- local plugin metric 的加载和执行。

### Step 6：如果不想安装 editable package

调试源码时也可以直接：

```bash
PYTHONPATH=src python -m dvmk.cli --help
```

后面的 README 默认使用已经安装好的 `dvmk` 命令。

[↑ 回到任务索引](#navigation)

---

<a id="case-u1"></a>
## U1. 5 分钟跑完整 Evaluation → Valuation → Pricing Pipeline

### 适合谁

第一次接触 DVMK，想先理解“一个数据产品如何从质量指标变成 buyer value，再进入市场机制”。

### 这个例子会使用哪些文件

```text
configs/pipeline/minimal_end_to_end.yaml
├── configs/evaluation/multimodal_minimal.yaml
├── configs/valuation/minimal_user_task_value.yaml
└── configs/pricing/second_price_market.yaml

examples/data/
├── text.jsonl
├── image.jsonl
├── audio.jsonl
├── video.jsonl
└── multimodal.jsonl
```

### Step 1：先看 pipeline 配置

```bash
cat configs/pipeline/minimal_end_to_end.yaml
```

核心只有四个字段：

```yaml
pipeline:
  name: minimal_end_to_end
  output_dir: outputs/demo
  evaluation_config: configs/evaluation/multimodal_minimal.yaml
  valuation_config: configs/valuation/minimal_user_task_value.yaml
  pricing_config: configs/pricing/second_price_market.yaml
```

### Step 2：执行

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

或者：

```bash
make demo
```

### Step 3：查看生成文件

```bash
find outputs/demo -maxdepth 3 -type f | sort
```

关键产物：

```text
outputs/demo/
├── evaluation/
│   ├── evaluation_vector.json
│   └── metric_results.json
├── valuation/
│   └── value_results.json
├── pricing/
│   └── payments.json
└── reports/
    └── report.md
```

### Step 4：理解 Evaluation 输出

```bash
cat outputs/demo/evaluation/evaluation_vector.json
```

其中 `metrics` 是下游 valuation 真正读取的可复用 evaluation vector。默认 demo 会得到类似：

```json
{
  "text_diversity": 0.8865,
  "image_format_quality": 0.7778,
  "audio_format_quality": 0.8333,
  "video_motion_quality": 0.586,
  "multimodal_integrity": 0.725
}
```

同一个 metric 同时保留 registry name 和 YAML 中配置的 alias，因此估值配置通常使用更短、更稳定的 alias。

### Step 5：理解 Valuation 输出

```bash
cat outputs/demo/valuation/value_results.json
```

默认配置有两个 buyer：

- `buyer_text_video_lab`
- `buyer_general_ai_team`

它们看到同一个 evaluation vector，但因为 `value_multiplier` 不同，会得到不同 value。

在当前样例数据上，值大约为：

```text
buyer_text_video_lab   -> 8727.167568 USD
buyer_general_ai_team  -> 6507.875676 USD
```

### Step 6：理解 Pricing 输出

```bash
cat outputs/demo/pricing/payments.json
```

默认使用 `pricing.second_price_market`。当前样例中高价值 buyer 获得数据，支付第二高 bid：

```text
winner  = buyer_text_video_lab
payment = 6507.875676
```

### Step 7：看可读报告

```bash
cat outputs/demo/reports/report.md
```

这个 case 跑通后，再选择下面一个更具体的 case；不需要一开始就修改源码。

[↑ 回到任务索引](#navigation)

---

<a id="case-u2"></a>
## U2. 只运行 Evaluation

### 目标

你只关心数据质量 / 数据特性评估，不需要估值和市场机制。

### Step 1：看已有 evaluation 配置

```bash
ls configs/evaluation
```

当前包含：

```text
multimodal_minimal.yaml
plugin_text_count.yaml
preview_mmd_quality.yaml
text_cleanlab_quality.yaml
video_cv_quality.yaml
video_litellm_caption_fit.yaml
```

### Step 2：运行默认多模态 metadata 示例

```bash
dvmk evaluate \
  --config configs/evaluation/multimodal_minimal.yaml \
  --output outputs/tutorial/evaluation_only
```

### Step 3：查看结果

```bash
cat outputs/tutorial/evaluation_only/evaluation_vector.json
cat outputs/tutorial/evaluation_only/metric_results.json
```

区别：

- `evaluation_vector.json`：面向下游 valuation，包含聚合后的 metric scalar；
- `metric_results.json`：面向审计和 debugging，保留每个 metric 的 `dimension/details/artifacts`。

### Step 4：只保留一个 metric

复制配置：

```bash
cp configs/evaluation/multimodal_minimal.yaml \
   configs/evaluation/tutorial_text_only.yaml
```

把内容改成：

```yaml
evaluation:
  name: tutorial_text_only
  product_id: my_text_pack
  output_dir: outputs/tutorial/text_only

  data_sources:
    text: examples/data/text.jsonl

  metrics:
    - name: text.lexical_diversity
      source: text
      alias: text_diversity
      params:
        text_field: text
        min_tokens: 2
```

执行：

```bash
dvmk evaluate \
  --config configs/evaluation/tutorial_text_only.yaml \
  --output outputs/tutorial/text_only
```

### Step 5：确认你真正改变的是哪一层

这个 case 只改 Evaluation；`src/dvmk/valuation` 和 `src/dvmk/pricing` 完全不需要动。这正是 DVMK 分层的基本原则。

[↑ 回到任务索引](#navigation)

---

<a id="case-u3"></a>
## U3. 用现有 Metric 评估你自己的数据

### 目标

不写新的 metric，只把自己的数据 product manifest 接进来。

当前 Evaluation runner 的输入约定很简单：`data_sources` 的每个 source 指向一个 **JSONL** 文件，每行是一个 JSON object。

### 示例：评估你自己的文本数据集

假设你有：

```text
data/my_text_product.jsonl
```

每行：

```json
{"id":"doc-001","text":"A robot picks a metal component."}
{"id":"doc-002","text":"Inspection camera detects a surface defect."}
{"id":"doc-003","text":"The component is transferred to the next station."}
```

### Step 1：创建目录

```bash
mkdir -p data
```

### Step 2：准备 JSONL

```bash
cat > data/my_text_product.jsonl <<'JSONL'
{"id":"doc-001","text":"A robot picks a metal component."}
{"id":"doc-002","text":"Inspection camera detects a surface defect."}
{"id":"doc-003","text":"The component is transferred to the next station."}
JSONL
```

### Step 3：创建 evaluation config

```bash
cp configs/evaluation/multimodal_minimal.yaml \
   configs/evaluation/my_text_product.yaml
```

把文件改成：

```yaml
evaluation:
  name: my_text_product_eval
  product_id: my_text_product_v1
  output_dir: outputs/my_text_product/evaluation

  data_sources:
    text: data/my_text_product.jsonl

  metrics:
    - name: text.lexical_diversity
      source: text
      alias: lexical_diversity
      params:
        text_field: text
        min_tokens: 2
```

### Step 4：执行

```bash
dvmk evaluate \
  --config configs/evaluation/my_text_product.yaml \
  --output outputs/my_text_product/evaluation
```

### Step 5：检查是否读取到了正确的数据

```bash
cat outputs/my_text_product/evaluation/metric_results.json
```

重点检查：

1. `name` 是否是你想用的 metric；
2. `value` 是否在预期范围；
3. `details` 中的样本数等信息是否正确；
4. `evaluation_vector.json` 中是否出现 YAML 配置的 alias。

### Step 6：如果你的字段不叫 `text`

例如：

```json
{"id":"doc-001","content":"A robot picks a metal component."}
```

不用改代码，只改 metric 参数：

```yaml
params:
  text_field: content
```

### Step 7：如果现有 metric 根本不支持你的字段或模态

跳到 [C1：新增 Metric](#case-c1) 或 [C5：扩展数据产品输入](#case-c5)。

[↑ 回到任务索引](#navigation)

---

<a id="case-u4"></a>
## U4. 已有 Evaluation Vector，只运行 Valuation

### 目标

你可能已经有一个外部质量评估系统，不想用 DVMK Evaluation；只想把已有指标变成 buyer/task-specific value。

### Step 1：准备 evaluation vector

DVMK valuation 需要一个 JSON：

```json
{
  "product_id": "supplier_A_dataset_v3",
  "metrics": {
    "accuracy": 0.91,
    "diversity": 0.73,
    "freshness": 0.88,
    "task_fit": 0.82
  }
}
```

创建：

```bash
mkdir -p data/external
cat > data/external/evaluation_vector.json <<'JSON'
{
  "product_id": "supplier_A_dataset_v3",
  "metrics": {
    "accuracy": 0.91,
    "diversity": 0.73,
    "freshness": 0.88,
    "task_fit": 0.82
  }
}
JSON
```

### Step 2：创建 valuation config

```bash
cat > configs/valuation/my_external_value.yaml <<'YAML'
valuation:
  name: my_external_value
  output_dir: outputs/external_value

  rights_bundle:
    license_type: non_exclusive
    duration_months: 12
    multiplier: 1.0

  cost_context:
    adoption_cost: 500.0

  value_function:
    name: valuation.weighted_user_task
    params:
      base_price: 20000.0
      currency: USD

  users:
    - user_id: buyer_A
      value_multiplier: 1.15
    - user_id: buyer_B
      value_multiplier: 0.80

  tasks:
    - task_id: model_finetuning
      metric_weights:
        accuracy: 0.35
        diversity: 0.15
        freshness: 0.20
        task_fit: 0.30
YAML
```

### Step 3：运行

```bash
dvmk value \
  --config configs/valuation/my_external_value.yaml \
  --eval-vector data/external/evaluation_vector.json \
  --output outputs/external_value
```

### Step 4：查看每个 buyer 的 value 分解

```bash
cat outputs/external_value/value_results.json
```

每个 result 会包含：

```text
product_id
user_id
task_id
value
currency
components
explanation
```

### Step 5：验证权重是否真的生效

修改一个 metric，例如把 `freshness` 从 `0.88` 改成 `0.40`，重新运行到另一个目录：

```bash
dvmk value \
  --config configs/valuation/my_external_value.yaml \
  --eval-vector data/external/evaluation_vector.json \
  --output outputs/external_value_check
```

比较：

```bash
diff \
  outputs/external_value/value_results.json \
  outputs/external_value_check/value_results.json
```

这样可以快速确认 valuation 对某个维度的敏感性。

[↑ 回到任务索引](#navigation)

---

<a id="case-u5"></a>
## U5. 不写 Python，只配置一个新的 Buyer / Task / Rights / Cost 估值场景

### 目标

使用内置 `valuation.weighted_user_task`，只通过 YAML 构造新的市场语境。

### 例子：同一数据产品对两个不同任务的价值不同

### Step 1：复制配置

```bash
cp configs/valuation/minimal_user_task_value.yaml \
   configs/valuation/two_task_example.yaml
```

### Step 2：定义 buyer

```yaml
users:
  - user_id: autonomous_driving_team
    value_multiplier: 1.3
  - user_id: generic_vision_team
    value_multiplier: 0.85
```

### Step 3：定义两个 task

```yaml
tasks:
  - task_id: motion_understanding
    metric_weights:
      video_motion_quality: 0.50
      image_format_quality: 0.10
      multimodal_integrity: 0.40

  - task_id: static_recognition
    metric_weights:
      video_motion_quality: 0.10
      image_format_quality: 0.55
      multimodal_integrity: 0.35
```

runner 会对 `users × tasks` 做笛卡尔积，因此这里会得到 `2 × 2 = 4` 个 value results。

### Step 4：定义 rights

```yaml
rights_bundle:
  license_type: commercial_non_exclusive
  duration_months: 24
  multiplier: 1.15
```

`multiplier` 是当前 built-in valuator 直接读取的数值；其他字段先作为结构化 context 保留，未来 valuator 可以显式解释它们。

### Step 5：定义 adoption cost

```yaml
cost_context:
  adoption_cost: 1200.0
```

### Step 6：运行

```bash
dvmk value \
  --config configs/valuation/two_task_example.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/tutorial/two_task_value
```

### Step 7：检查 4 个结果

```bash
python - <<'PY'
import json
p = json.load(open('outputs/tutorial/two_task_value/value_results.json'))
for row in p['values']:
    print(row['user_id'], row['task_id'], row['value'])
PY
```

### Step 8：什么时候应该写新的 Valuator

如果你的价值逻辑不能表示为“加权质量 × multiplier − cost”，例如：

- 边际增益依赖已有训练集；
- value 是非线性/阈值式；
- 需要 distribution distance；
- 需要 Shapley / influence / retraining signal；
- 需要动态历史状态；
- 需要 LLM evolution 自动生成或修订 value function；

请跳到 [C2：新增 Valuator](#case-c2)。

[↑ 回到任务索引](#navigation)

---

<a id="case-u6"></a>
## U6. 已有 Values，只运行 Pricing / Market Mechanism

### 目标

把 DVMK 当作独立机制实验层使用。

### Step 1：准备 values

可以直接使用 U1 生成的：

```text
outputs/demo/valuation/value_results.json
```

或者自己构造：

```json
{
  "product_id": "demo_multimodal_pack",
  "values": [
    {
      "product_id": "demo_multimodal_pack",
      "user_id": "buyer_A",
      "task_id": "task_1",
      "value": 9000,
      "currency": "USD",
      "components": {},
      "explanation": {}
    },
    {
      "product_id": "demo_multimodal_pack",
      "user_id": "buyer_B",
      "task_id": "task_1",
      "value": 6500,
      "currency": "USD",
      "components": {},
      "explanation": {}
    }
  ]
}
```

### Step 2：选择机制配置

例如 second-price：

```bash
cat configs/pricing/second_price_market.yaml
```

关键配置：

```yaml
mechanism:
  name: pricing.second_price_market
  params:
    reserve_price: 1000.0

bids:
  mode: truthful

supply:
  demo_multimodal_pack: 1

demand:
  buyer_text_video_lab: 1
  buyer_general_ai_team: 1
```

### Step 3：运行

```bash
dvmk price \
  --config configs/pricing/second_price_market.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/tutorial/second_price
```

### Step 4：查看机制输出

```bash
cat outputs/tutorial/second_price/payments.json
```

统一输出 contract：

```text
mechanism
allocation
payments
seller_revenue
welfare
diagnostics
bids
```

### Step 5：从 truthful bid 改成 shaded bid

把：

```yaml
bids:
  mode: truthful
```

改成：

```yaml
bids:
  mode: shaded
  shading: 0.85
```

重新运行并比较 payments / welfare / winner。

### Step 6：直接指定 bids

当你研究 strategic behavior 时，可以绕开 `value -> bid` 默认转换：

```yaml
bids:
  entries:
    - buyer_id: buyer_A
      product_id: demo_multimodal_pack
      bid_value: 7000
      quantity: 1
    - buyer_id: buyer_B
      product_id: demo_multimodal_pack
      bid_value: 6200
      quantity: 1
```

这允许 valuation 和 strategic bidding 分开研究。

[↑ 回到任务索引](#navigation)

---

<a id="case-u7"></a>
## U7. 用同一组 Values 比较多种市场机制

### 目标

固定 valuation，不改变 buyer values，只替换 mechanism。这是做机制 benchmark 时最基本的 controlled comparison。

### 当前可直接运行的配置

```text
configs/pricing/posted_price.yaml
configs/pricing/first_price_auction.yaml
configs/pricing/second_price_market.yaml
configs/pricing/vcg_market.yaml
configs/pricing/mcafee_double_auction.yaml
configs/pricing/menu_pricing.yaml
```

此外源码已经包含更多 research-oriented mechanism prototypes，见：

```text
src/dvmk/pricing/mechanisms/
```

### Step 1：先生成固定 values

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

后面所有机制都读取：

```text
outputs/demo/valuation/value_results.json
```

### Step 2：依次运行六个机制

```bash
mkdir -p outputs/mechanism_compare

for cfg in \
  configs/pricing/posted_price.yaml \
  configs/pricing/first_price_auction.yaml \
  configs/pricing/second_price_market.yaml \
  configs/pricing/vcg_market.yaml \
  configs/pricing/mcafee_double_auction.yaml \
  configs/pricing/menu_pricing.yaml
do
  name=$(basename "$cfg" .yaml)
  dvmk price \
    --config "$cfg" \
    --values outputs/demo/valuation/value_results.json \
    --output "outputs/mechanism_compare/$name"
done
```

### Step 3：汇总 payment / welfare

```bash
python - <<'PY'
import json
from pathlib import Path

root = Path('outputs/mechanism_compare')
for p in sorted(root.glob('*/payments.json')):
    x = json.load(open(p))
    print(
        p.parent.name,
        'mechanism=', x['mechanism'],
        'payments=', x['payments'],
        'welfare=', x['welfare'],
    )
PY
```

在仓库当前 minimal values 上，六个示例配置都可运行。由于这些配置的经济环境并不完全相同，**不能只根据这一组数字宣称某个机制“更好”**；正式 benchmark 应统一 supply、demand、seller costs、bid behavior 和约束。R2 给出了更完整的扩展结构。

### Step 4：做公平比较时固定四类变量

建议至少固定：

```text
1. buyer values / types
2. seller supply / asks / costs
3. bid generation / strategic policy
4. random seed / market instance
```

然后只替换：

```yaml
mechanism:
  name: pricing.xxx
```

### Step 5：要做批量 benchmark

跳到 [R2：Mechanism Design Benchmark](#case-r2)。

[↑ 回到任务索引](#navigation)

---

<a id="case-u8"></a>
## U8. Cleanlab Label Quality：评估标签可信度

### 适合谁

你的数据 manifest 同时有：

- ground-truth / observed `label`；
- 预测概率 `pred_probs`；

希望利用 Cleanlab 找潜在 label issues，并把平均 label quality 作为 evaluation vector 的一维。

### Step 1：安装依赖

```bash
python -m pip install -e ".[dataops]"
```

### Step 2：看随仓库提供的示例

```bash
cat examples/data/text_labeled.jsonl
```

格式：

```json
{"id":"t1","text":"Good training example.","label":1,"pred_probs":[0.05,0.95]}
```

`pred_probs` 的长度要和类别数一致。

### Step 3：看配置

```bash
cat configs/evaluation/text_cleanlab_quality.yaml
```

核心：

```yaml
metrics:
  - name: common.cleanlab_label_quality
    source: text
    alias: label_quality_cleanlab
    params:
      label_field: label
      pred_probs_field: pred_probs
```

### Step 4：运行

```bash
dvmk evaluate \
  --config configs/evaluation/text_cleanlab_quality.yaml \
  --output outputs/tutorial/cleanlab
```

### Step 5：看 diagnostics

```bash
cat outputs/tutorial/cleanlab/metric_results.json
```

关注：

```text
value                  # 平均 label quality，越高越好
label_issue_rate
num_label_issues
worst_issue_indices_preview
label_mapping
```

### Step 6：换成自己的字段名

如果你的 manifest 是：

```json
{"target":2,"class_probs":[0.05,0.10,0.85]}
```

改 YAML：

```yaml
params:
  label_field: target
  pred_probs_field: class_probs
```

不需要修改 Python metric。

[↑ 回到任务索引](#navigation)

---

<a id="case-u9"></a>
## U9. MMD Distribution Fit：用 Preview Sample 评估供应商分布

### 适合谁

数据交易时买方不能先看到全部数据，只能观察 supplier preview；你希望比较 preview embedding distribution 与 buyer reference / target distribution 的接近程度。

### Step 1：安装依赖

```bash
python -m pip install -e ".[dataops]"
```

### Step 2：看 preview 和 reference 示例

```bash
cat examples/data/supplier_preview_embeddings.jsonl
cat examples/data/reference_embeddings.jsonl
```

每行：

```json
{"id":"p1","embedding":[0.10,0.20,0.70]}
```

preview 和 reference embedding 维度必须一致。

### Step 3：运行 MMD evaluation

```bash
dvmk evaluate \
  --config configs/evaluation/preview_mmd_quality.yaml \
  --output outputs/tutorial/mmd_eval
```

### Step 4：查看 MMD 和标准化 score

```bash
cat outputs/tutorial/mmd_eval/metric_results.json
```

该 metric 把 `MMD^2` 映射成：

```text
score = exp(-score_gamma * MMD^2)
```

因此：

```text
score 越接近 1 -> preview 越接近 reference distribution
score 越低     -> distribution mismatch 越强
```

### Step 5：把 distribution fit 转成 buyer value

```bash
dvmk value \
  --config configs/valuation/distribution_preview_value.yaml \
  --eval-vector outputs/tutorial/mmd_eval/evaluation_vector.json \
  --output outputs/tutorial/mmd_value
```

### Step 6：查看结果

```bash
cat outputs/tutorial/mmd_value/value_results.json
```

这个 case 展示了一个很重要的扩展方向：**market value 可以依赖“供应商分布与买方目标分布的匹配”，而不是只依赖一个静态 dataset quality score。**

[↑ 回到任务索引](#navigation)

---

<a id="case-u10"></a>
## U10. LiteLLM：接入 LLM-as-a-Judge 语义评估

### 适合谁

传统规则难以评价：

- caption 与视频/文本描述是否匹配；
- 数据说明是否完整；
- task suitability；
- 语义安全/合规描述；
- 复杂 annotation consistency。

### Step 1：安装 LiteLLM

```bash
python -m pip install -e ".[llm]"
```

### Step 2：准备模型 provider 的 credential

以 OpenAI-compatible provider 为例，按你实际 provider 设置环境变量；不要把 key 写进 YAML 或 commit 到 Git。

示例 shell 形式：

```bash
export OPENAI_API_KEY="..."
```

### Step 3：确认数据字段能满足 prompt template

配置：

```bash
cat configs/evaluation/video_litellm_caption_fit.yaml
```

其中 prompt 引用了：

```text
{id}
{duration_sec}
{fps}
{width}
{height}
{caption}
```

因此被采样的每行数据必须包含这些字段。你可以根据自己的 manifest 修改 prompt，不需要固定使用这一套字段。

### Step 4：先把 `max_items` 设小

首次测试建议：

```yaml
params:
  model: openai/gpt-4o-mini
  max_items: 2
  temperature: 0.0
```

先验证 prompt、provider 和 JSON parsing，再扩大抽样量。

### Step 5：运行

```bash
dvmk evaluate \
  --config configs/evaluation/video_litellm_caption_fit.yaml \
  --output outputs/tutorial/llm_judge
```

### Step 6：检查模型原始返回

```bash
cat outputs/tutorial/llm_judge/metric_results.json
```

`details.judged_preview` 会保留前几个样本的：

```text
id
score
raw_response
```

### Step 7：正式实验建议固定

至少记录：

```text
model/provider
prompt version
temperature
max_items / sampling rule
input snapshot
run date
```

因为 LLM judge 是外部模型依赖，复现实验时不能只记录一个最终 scalar。

[↑ 回到任务索引](#navigation)

---

<a id="case-c1"></a>
## C1. Contributor：新增一个 Evaluation Metric

这里给出两条路径：

- **Path A：local plugin**，适合快速试验和协作；
- **Path B：built-in core metric**，适合稳定功能和正式 PR。

下面用“平均文本长度”作为完整例子。

### Path A：先做 local plugin

#### Step A1：新建文件

```bash
mkdir -p plugins/evaluation
cat > plugins/evaluation/avg_text_length.py <<'PY'
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("plugin.text.avg_length")
class AverageTextLength(BaseMetric):
    name = "plugin.text.avg_length"
    modality = "text"
    dimension = "length"

    def __init__(self, text_field="text", normalize_by=100.0):
        self.text_field = text_field
        self.normalize_by = float(normalize_by)

    def compute(self, data, metadata=None, context=None):
        lengths = [
            len(str(row.get(self.text_field, "")).split())
            for row in data
            if row.get(self.text_field)
        ]
        avg = sum(lengths) / len(lengths) if lengths else 0.0
        score = min(1.0, avg / self.normalize_by)

        return MetricResult(
            name=self.name,
            value=round(score, 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "num_rows": len(data),
                "num_usable_rows": len(lengths),
                "average_tokens": round(avg, 3),
                "normalize_by": self.normalize_by,
            },
            artifacts={},
        )
PY
```

#### Step A2：写 YAML

```bash
cat > configs/evaluation/plugin_avg_text_length.yaml <<'YAML'
evaluation:
  name: plugin_avg_text_length
  product_id: demo_text_pack
  output_dir: outputs/tutorial/plugin_avg_length

  data_sources:
    text: examples/data/text.jsonl

  metrics:
    - name: plugin.text.avg_length
      source: text
      alias: avg_text_length_score
      params:
        text_field: text
        normalize_by: 20.0
YAML
```

#### Step A3：通过 `--plugin-file` 加载

```bash
dvmk evaluate \
  --plugin-file plugins/evaluation/avg_text_length.py \
  --config configs/evaluation/plugin_avg_text_length.yaml \
  --output outputs/tutorial/plugin_avg_length
```

#### Step A4：验证输出

```bash
cat outputs/tutorial/plugin_avg_length/metric_results.json
```

重点确认：

```text
name == plugin.text.avg_length
alias == avg_text_length_score 出现在 evaluation_vector.json
num_usable_rows 与输入一致
value 在你定义的范围内
```

### Path B：把成熟 metric 合入 core

#### Step B1：移动文件

```bash
cp plugins/evaluation/avg_text_length.py \
   src/dvmk/evaluation/text/avg_text_length.py
```

把 registry 名称从：

```python
@register_metric("plugin.text.avg_length")
```

改成：

```python
@register_metric("text.avg_length")
```

#### Step B2：让 built-in registry 自动 import

编辑：

```text
src/dvmk/evaluation/registry.py
```

在 `import_builtin_metrics()` 中加入：

```python
from dvmk.evaluation.text import avg_text_length  # noqa: F401
```

#### Step B3：更新 YAML

```yaml
- name: text.avg_length
  source: text
  alias: avg_text_length_score
```

此时不再需要 `--plugin-file`：

```bash
dvmk evaluate \
  --config configs/evaluation/plugin_avg_text_length.yaml \
  --output outputs/tutorial/core_avg_length
```

#### Step B4：新增最小测试

```bash
cat > tests/test_avg_text_length.py <<'PY'
from dvmk.evaluation.registry import import_builtin_metrics, get_metric


def test_avg_text_length_registered():
    import_builtin_metrics()
    cls = get_metric("text.avg_length")
    metric = cls(text_field="text", normalize_by=10)
    result = metric.compute([
        {"text": "one two three"},
        {"text": "one two"},
    ])
    assert 0.0 <= result.value <= 1.0
    assert result.details["num_usable_rows"] == 2
PY
```

执行：

```bash
pytest -q tests/test_avg_text_length.py
```

#### Step B5：完成 contributor 文档

至少写清楚：

```text
metric name
modality
dimension
expected input fields
score direction: higher-is-better or lower-is-better
normalization
optional dependencies
failure / skipped behavior
```

[↑ 回到任务索引](#navigation)

---

<a id="case-c2"></a>
## C2. Contributor：新增一个 Valuation Function

### 目标

写一个 `BaseValuator` 子类，把 evaluation vector + buyer/task context 转成 value scalar。

例子：如果 `task_fit` 高于阈值，给一个额外 premium。

### Step 1：先用 plugin 方式创建

```bash
mkdir -p plugins/valuation
cat > plugins/valuation/task_fit_bonus.py <<'PY'
from dvmk.valuation.base import BaseValuator, ValueResult
from dvmk.valuation.registry import register_valuator


@register_valuator("plugin.valuation.task_fit_bonus")
class TaskFitBonusValuator(BaseValuator):
    name = "plugin.valuation.task_fit_bonus"

    def __init__(
        self,
        base_price=10000.0,
        fit_metric="task_fit",
        threshold=0.8,
        bonus=2000.0,
        currency="USD",
    ):
        self.base_price = float(base_price)
        self.fit_metric = fit_metric
        self.threshold = float(threshold)
        self.bonus = float(bonus)
        self.currency = currency

    def value(
        self,
        evaluation_vector,
        user_context,
        task_context,
        rights_bundle,
        cost_context,
    ):
        fit = float(evaluation_vector.get(self.fit_metric, 0.0))
        user_multiplier = float(user_context.get("value_multiplier", 1.0))
        rights_multiplier = float(rights_bundle.get("multiplier", 1.0))
        adoption_cost = float(cost_context.get("adoption_cost", 0.0))
        fit_bonus = self.bonus if fit >= self.threshold else 0.0

        raw = self.base_price * fit * user_multiplier * rights_multiplier + fit_bonus
        final = max(0.0, raw - adoption_cost)

        return ValueResult(
            product_id=task_context.get("product_id", "product"),
            user_id=user_context.get("user_id", "buyer"),
            task_id=task_context.get("task_id", "task"),
            value=round(final, 6),
            currency=self.currency,
            components={
                "task_fit": fit,
                "base_price": self.base_price,
                "fit_bonus": fit_bonus,
                "adoption_cost": adoption_cost,
            },
            explanation={
                "fit_metric": self.fit_metric,
                "threshold": self.threshold,
            },
        )
PY
```

### Step 2：准备一个 evaluation vector

```bash
mkdir -p data/plugin
cat > examples/data/plugin_value_input.json <<'JSON'
{
  "product_id": "dataset_A",
  "metrics": {
    "task_fit": 0.86,
    "quality": 0.75
  }
}
JSON
```

### Step 3：写 valuation YAML

```bash
cat > configs/valuation/plugin_task_fit_bonus.yaml <<'YAML'
valuation:
  name: plugin_task_fit_bonus

  value_function:
    name: plugin.valuation.task_fit_bonus
    params:
      base_price: 10000
      fit_metric: task_fit
      threshold: 0.8
      bonus: 2000
      currency: USD

  rights_bundle:
    multiplier: 1.0

  cost_context:
    adoption_cost: 300

  users:
    - user_id: buyer_A
      value_multiplier: 1.2

  tasks:
    - task_id: finetuning
YAML
```

### Step 4：执行

```bash
dvmk value \
  --plugin-file plugins/valuation/task_fit_bonus.py \
  --config configs/valuation/plugin_task_fit_bonus.yaml \
  --eval-vector examples/data/plugin_value_input.json \
  --output outputs/tutorial/plugin_valuator
```

### Step 5：验证 decomposition

```bash
cat outputs/tutorial/plugin_valuator/value_results.json
```

一个可维护 valuator 不应只返回最终 `value`，还应尽量把关键中间量放进 `components`，方便解释、benchmark 和后续 mechanism 分析。

### Step 6：成熟后合入 core

移动到：

```text
src/dvmk/valuation/value_functions/task_fit_bonus.py
```

在：

```text
src/dvmk/valuation/registry.py
```

的 `import_builtin_valuators()` 中加入对应 import，并把 registry name 改成稳定 namespace，例如：

```python
@register_valuator("valuation.task_fit_bonus")
```

### Step 7：至少测试三类边界

```text
1. fit < threshold
2. fit == threshold
3. adoption_cost > raw value -> final value 应截断为 0
```

[↑ 回到任务索引](#navigation)

---

<a id="case-c3"></a>
## C3. Contributor：新增一个 Pricing / Market Mechanism

### 目标

实现一个 `BaseMarketMechanism`，输入统一的：

```text
values
bids
supply
demand
market_context
```

输出统一的 `PricingResult`。

这里用“reserve-aware posted price”作为最小例子。

### Step 1：建立 plugin 文件

```bash
mkdir -p plugins/pricing
cat > plugins/pricing/simple_posted_price.py <<'PY'
from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism


@register_mechanism("plugin.pricing.simple_posted_price")
class SimplePostedPrice(BaseMarketMechanism):
    name = "plugin.pricing.simple_posted_price"

    def __init__(self, price=5000.0):
        self.price = float(price)

    def run(self, values, bids, supply, demand, market_context):
        remaining = {k: int(v) for k, v in supply.items()}
        buyer_used = defaultdict(int)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        welfare = 0.0

        for bid in sorted(bids, key=lambda b: -float(b.bid_value)):
            product = bid.product_id
            buyer_limit = int(demand.get(bid.buyer_id, 10**9))
            if float(bid.bid_value) < self.price:
                continue
            if remaining.get(product, 1) <= 0:
                continue
            if buyer_used[bid.buyer_id] >= buyer_limit:
                continue

            allocation[bid.buyer_id].append(product)
            payments[bid.buyer_id] += self.price
            seller_revenue[product] += self.price
            remaining[product] = remaining.get(product, 1) - 1
            buyer_used[bid.buyer_id] += 1
            welfare += float(values.get(bid.buyer_id, {}).get(product, bid.bid_value))

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: round(v, 6) for k, v in payments.items()},
            seller_revenue={k: round(v, 6) for k, v in seller_revenue.items()},
            welfare=round(welfare, 6),
            diagnostics={
                "posted_price": self.price,
                "remaining_supply": remaining,
            },
        )
PY
```

### Step 2：写 mechanism config

```bash
cat > configs/pricing/plugin_simple_posted.yaml <<'YAML'
pricing:
  name: plugin_simple_posted

  mechanism:
    name: plugin.pricing.simple_posted_price
    params:
      price: 7000

  bids:
    mode: truthful

  supply:
    demo_multimodal_pack: 1

  demand:
    buyer_text_video_lab: 1
    buyer_general_ai_team: 1
YAML
```

### Step 3：先生成 values

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

### Step 4：加载 plugin 并运行

```bash
dvmk price \
  --plugin-file plugins/pricing/simple_posted_price.py \
  --config configs/pricing/plugin_simple_posted.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/tutorial/plugin_mechanism
```

### Step 5：检查输出 contract

```bash
cat outputs/tutorial/plugin_mechanism/payments.json
```

所有 mechanism 都应该返回：

```text
allocation: buyer -> [product]
payments: buyer -> amount
seller_revenue: product/seller -> amount
welfare: scalar
diagnostics: mechanism-specific fields
```

### Step 6：正式机制贡献必须说明假设

README / docstring 至少写清楚：

```text
market type: one-sided / two-sided
single-unit or multi-unit
replicable data or rival capacity
buyer demand constraint
seller supply / ask model
truthfulness assumptions
IR / budget balance / efficiency properties
solver type and complexity
```

不要只提交“能跑”的 payment code，而不说明它对应什么经济环境。

### Step 7：成熟后进入 core

文件放到：

```text
src/dvmk/pricing/mechanisms/
```

并在：

```text
src/dvmk/pricing/registry.py
```

的 `import_builtin_mechanisms()` 中 import。

[↑ 回到任务索引](#navigation)

---

<a id="case-c4"></a>
## C4. Contributor：本地 Plugin 扩展，不改 Core

### 为什么有这个路径

早期 research idea 经常还不稳定。如果每试一个 metric 都先改 registry、打包和 core tests，协作成本很高。

DVMK CLI 现在支持重复使用：

```text
--plugin-file path/to/plugin.py
```

插件在 runner 执行前被 import，decorator 会把类注册到对应 registry。

### 仓库自带的可执行 plugin example

```text
plugins/evaluation/custom_text_metric.py
configs/evaluation/plugin_text_count.yaml
```

### Step 1：查看 plugin

```bash
cat plugins/evaluation/custom_text_metric.py
```

它注册：

```text
plugin.text.record_count
```

### Step 2：直接运行

```bash
dvmk evaluate \
  --plugin-file plugins/evaluation/custom_text_metric.py \
  --config configs/evaluation/plugin_text_count.yaml \
  --output outputs/tutorial/plugin_text_count
```

或者：

```bash
make plugin-demo
```

### Step 3：确认没有修改 core registry

```bash
git diff src/dvmk/evaluation/registry.py
```

如果你只是新增 plugin 文件和 config，这里应该没有为了“注册试验代码”产生额外改动。

### Step 4：一次加载多个 plugin

```bash
dvmk evaluate \
  --plugin-file plugins/evaluation/custom_text_metric.py \
  --plugin-file plugins/evaluation/avg_text_length.py \
  --config configs/evaluation/my_multi_plugin_eval.yaml \
  --output outputs/tutorial/multi_plugin
```

### Step 5：什么情况下从 plugin 升级为 built-in

满足下面任意几项时建议迁移：

```text
被多个实验重复使用
API 已稳定
有明确输入 contract
有单元测试
有稳定 optional dependency
需要出现在默认 example / benchmark 中
```

迁移步骤就是 C1/C2/C3 中的“合入 core”部分。

[↑ 回到任务索引](#navigation)

---

<a id="case-c5"></a>
## C5. Contributor：扩展数据模态、字段或 Data Product Manifest

### 当前输入模型

Evaluation runner 当前没有强制复杂 schema；它读取：

```yaml
data_sources:
  source_name: path/to/file.jsonl
```

并把 JSONL 行列表传给 metric。

这意味着扩展新模态通常不需要先写一个全新的 loader。

### 例子：加入 point-cloud metadata

假设：

```json
{"id":"pc1","num_points":120000,"has_rgb":true,"coordinate_frame":"vehicle"}
```

### Step 1：新增数据

```bash
mkdir -p examples/data
cat > examples/data/pointcloud.jsonl <<'JSONL'
{"id":"pc1","num_points":120000,"has_rgb":true,"coordinate_frame":"vehicle"}
{"id":"pc2","num_points":80000,"has_rgb":false,"coordinate_frame":"vehicle"}
JSONL
```

### Step 2：先用 plugin metric 建立输入 contract

```text
plugins/evaluation/pointcloud_metadata_quality.py
```

你的 metric class 可以声明：

```python
modality = "pointcloud"
dimension = "metadata_quality"
```

### Step 3：YAML 增加 source

```yaml
data_sources:
  pointcloud: examples/data/pointcloud.jsonl

metrics:
  - name: plugin.pointcloud.metadata_quality
    source: pointcloud
    alias: pointcloud_quality
```

### Step 4：先验证 source routing

runner 的 routing 规则是：

```text
item.source -> data_sources[source]
```

如果 YAML 没写 `source`，才会退回：

```text
metric.modality
```

所以新增模态时建议显式写 `source`。

### Step 5：什么时候需要真正扩展 loader

如果数据不能表示成轻量 JSONL manifest，例如：

- Parquet / Arrow 大规模数据；
- remote object storage；
- streaming source；
- SQL query / data API；
- graph / time-series store；

建议未来新增：

```text
src/dvmk/data/
├── base.py
├── jsonl.py
├── parquet.py
├── object_store.py
└── streaming.py
```

并保持 metric 接收到的对象 contract 稳定，而不是让每个 metric 自己处理网络和存储。

这个目录目前属于扩展蓝图，不应当在论文或主页上宣称已实现。

[↑ 回到任务索引](#navigation)

---

<a id="case-c6"></a>
## C6. Contributor：新增一组 Experiment / Benchmark Case

### 目标

不是新增算法，而是增加一个“别人 clone 后可以完全复现”的实验场景。

### 一个完整 experiment 至少包含

```text
1. input/example data or data preparation instructions
2. evaluation config
3. valuation config
4. pricing config
5. pipeline config（如果三阶段联动）
6. expected output assertions / tests
7. README 中一条可执行命令
```

### 例子：新增 `robot_video_market` case

### Step 1：建立配置

```text
configs/evaluation/robot_video.yaml
configs/valuation/robot_video_value.yaml
configs/pricing/robot_video_vcg.yaml
configs/pipeline/robot_video_market.yaml
```

### Step 2：pipeline 只负责组合路径

```yaml
pipeline:
  name: robot_video_market
  output_dir: outputs/robot_video_market
  evaluation_config: configs/evaluation/robot_video.yaml
  valuation_config: configs/valuation/robot_video_value.yaml
  pricing_config: configs/pricing/robot_video_vcg.yaml
```

### Step 3：运行一次，确认产物

```bash
dvmk run --config configs/pipeline/robot_video_market.yaml
```

### Step 4：新增 integration test

测试不要死锁到所有浮点数的最后一位，优先测试 contract 和关键性质：

```python
assert "video_motion_quality" in eval_payload["metrics"]
assert len(value_payload["values"]) > 0
assert pricing_payload["mechanism"] == "pricing.vcg"
assert "allocation" in pricing_payload
assert "payments" in pricing_payload
```

### Step 5：给 experiment 写“变量控制说明”

如果用于 benchmark，要明确：

```text
哪些量固定
哪些量扫描
哪些 mechanism/valuator 被比较
随机种子
评价指标
运行成本
```

这比只提交一堆 YAML 更重要。

[↑ 回到任务索引](#navigation)

---

<a id="case-c7"></a>
## C7. Contributor：正式 PR 提交流程

### Step 1：建立分支

```bash
git checkout -b feature/<short-name>
```

例如：

```bash
git checkout -b feature/temporal-data-valuator
```

### Step 2：实现最小改动

优先保持层次边界：

```text
metric change      -> evaluation
value function     -> valuation
market rule        -> pricing
shared IO/config   -> core
```

不要为了一个新 metric 同时改 auction 逻辑，除非接口本身确实需要变化。

### Step 3：注册 built-in component

根据类型改一个 registry：

```text
src/dvmk/evaluation/registry.py
src/dvmk/valuation/registry.py
src/dvmk/pricing/registry.py
```

local plugin 不需要这一步。

### Step 4：补配置 example

放到对应目录：

```text
configs/evaluation/
configs/valuation/
configs/pricing/
configs/pipeline/
```

### Step 5：补测试

```bash
pytest -q
```

### Step 6：跑 lint

```bash
ruff check src tests plugins
```

或：

```bash
make check
```

### Step 7：在 PR 描述中回答五个问题

```text
1. 解决什么 research / engineering case？
2. 改了哪一层，为什么接口放在这里？
3. 输入和输出 contract 是什么？
4. 有哪些 assumptions / limitations？
5. 用哪条命令可以最小复现？
```

### Step 8：如果贡献的是机制或估值理论实现

额外给出：

```text
formal definition / objective
assumptions
expected properties
time complexity / solver
reference / derivation location
```

这样后续合作者才能区分“代码 bug”与“理论设定不同”。

[↑ 回到任务索引](#navigation)

---

<a id="case-r1"></a>
## R1. 研究扩展蓝图：Data-in-Market Benchmark

### 研究目标

把“数据好不好”进一步升级为“数据进入一个具体市场之后表现如何”。同一数据产品可以在不同 buyer population、task mix、rights、budget、competition 下产生不同 market outcome。

### 建议新增目录

```text
src/dvmk/benchmarks/data_market/
├── instance.py          # 一个完整 market instance
├── buyer_profiles.py    # buyer/task/value context generators
├── seller_profiles.py   # supply/cost/rights generators
├── metrics.py           # market-level benchmark metrics
└── runner.py

configs/benchmarks/data_market/
```

### 一个 benchmark instance 建议至少包含

```text
data_product / product family
evaluation vector or source data
buyer types and task distribution
seller cost / supply
license / rights constraints
budget distribution
market mechanism
random seed
```

### 输出不只看 price

建议统一产生：

```text
social welfare
seller revenue
buyer utility
allocation efficiency
market coverage
price dispersion
fairness / concentration
budget feasibility
IR violations
runtime / solver gap
```

### 与现有代码如何连接

最小实现不要重写三层 runner，而是让 benchmark runner 反复调用：

```text
run_evaluation()
run_valuation()
run_pricing()
```

这样 benchmark 是“上层 orchestration”，不是第四套重复实现。

[↑ 回到任务索引](#navigation)

---

<a id="case-r2"></a>
## R2. 研究扩展蓝图：Mechanism Design Benchmark for Data Trading

### 核心问题

建立统一的数据交易市场 instance，然后比较：

```text
posted price
first price
second price
VCG
McAfee double auction
menu pricing
budget-feasible procurement
fair-share mechanisms
no-arbitrage pricing
repeated/dynamic mechanisms
```

### 推荐新增目录

```text
src/dvmk/benchmarks/mechanisms/
├── suite.py
├── instance_generators.py
├── strategic_bidders.py
├── properties.py
└── report.py
```

### Step 1：先固定 market instance schema

例如：

```yaml
buyers:
  - buyer_id: b1
    budget: 10000
    demand: 1
sellers:
  - seller_id: s1
    product_id: p1
    cost: 3000
    supply: 1
product:
  replicable: false
```

### Step 2：把 bid behavior 单独模块化

建议未来增加：

```text
truthful
fixed shading
best response
learning bidder
LLM agent bidder
```

不要把 strategic behavior 写死在 mechanism class 里。

### Step 3：统一 property checks

比如：

```text
IR
budget balance
allocative efficiency
truthfulness regret
revenue
welfare
```

### Step 4：统一 sweep

```text
number of buyers
number of sellers
competition intensity
supply replicability
budget tightness
value distribution
information availability
```

这样才能形成真正可比较的数据机制 benchmark，而不是多个互不兼容的 demo。

[↑ 回到任务索引](#navigation)

---

<a id="case-r3"></a>
## R3. 研究扩展蓝图：LLM Evolution of Valuation Functions

### 研究目标

让 LLM 不只是做一次 judge，而是在实验反馈中提出、修订和筛选 valuation function。

推荐把“代码生成”和“候选估值函数执行”隔离。

### 推荐新增结构

```text
src/dvmk/evolution/
├── proposer.py          # LLM 产生候选规则/公式/程序
├── validator.py         # schema + static checks + sandbox tests
├── evaluator.py         # 在 benchmark tasks 上评分
├── selector.py          # 保留/淘汰/组合候选
├── memory.py            # 历史版本、失败原因、feedback
└── loop.py              # evolution loop

artifacts/evolution/
└── run_xxx/
    ├── generation_000/
    ├── generation_001/
    └── lineage.json
```

### 一轮 evolution 推荐流程

```text
1. 输入当前 value function + benchmark failures
2. LLM 提出候选修改
3. schema / syntax / safety validation
4. 在固定 evaluation vectors 上运行
5. 在固定 market benchmark 上运行
6. 计算 prediction / welfare / stability / complexity score
7. selector 保留候选
8. 将失败信息反馈给下一轮
```

### 为什么需要同时看 valuation 和 market outcome

如果 evolution 只优化拟合某个历史 price，可能学到市场机制本身的偏差；更稳妥的 benchmark 应同时记录：

```text
valuation prediction quality
ranking consistency
calibration
market welfare
revenue / utility side effects
robustness under distribution shift
function complexity / interpretability
```

### 与 DVMK 当前接口的连接点

候选最终仍应该满足：

```python
BaseValuator.value(...)
```

因此 evolution layer 是“生成和筛选 valuator 的上层系统”，不会破坏 Pricing runner。

[↑ 回到任务索引](#navigation)

---

<a id="case-r4"></a>
## R4. 研究扩展蓝图：Data Market Simulation

### 研究目标

从单次静态拍卖扩展到一个可以产生 market trajectory 的 simulator。

### 推荐核心对象

```text
MarketState
BuyerAgent
SellerAgent
DataProduct
Mechanism
Observation
Action
Transition
MarketEvent
```

### 推荐一轮 simulation tick

```text
state_t
  -> sellers release/update products
  -> buyers observe previews/signals
  -> valuation update
  -> bid/offer actions
  -> mechanism clearing
  -> allocation/payment
  -> buyer model/task outcome update
  -> seller inventory/reputation update
  -> state_{t+1}
```

### 推荐目录

```text
src/dvmk/simulation/
├── state.py
├── agents/
├── policies/
├── events.py
├── environment.py
└── recorder.py
```

### 最重要的设计原则

Simulation 不应把现有 `pricing.mechanisms` 重写一遍；每个 tick 应复用现有 mechanism API。这样静态机制测试和动态模拟可以共享实现。

[↑ 回到任务索引](#navigation)

---

<a id="case-r5"></a>
## R5. 研究扩展蓝图：Long-horizon / Temporal Data Trading

### 研究动机

现实中的数据产品经常不是一次性交付：

```text
sensor stream
logs
financial/time-series feed
user behavior stream
industrial inspection stream
continually refreshed dataset
```

其价值依赖 freshness、历史 coverage、未来 update、subscription rights 和 buyer 已经购买过的序列。

### 推荐新增状态

```text
DataProductVersion
arrival_time
valid_time
freshness_decay
coverage_interval
update_frequency
subscription_rights
buyer_purchase_history
```

### 推荐 valuation 扩展

从：

```text
V(data, buyer, task)
```

扩展为：

```text
V(data_t, history, buyer_state_t, task_t, horizon)
```

### 推荐 mechanism 扩展

```text
subscription pricing
rolling auction
dynamic posted price
contract/menu over update frequency
renewal mechanism
option contract for future data
repeated procurement
```

### benchmark 应额外看

```text
long-run welfare
seller revenue stability
buyer cumulative utility
churn / renewal
freshness delivered
coverage redundancy
inter-temporal incentive compatibility
```

这个方向和 R4 simulator 是天然衔接的：R4 提供时间推进和 agent state，R5 定义长序数据产品与动态机制。

[↑ 回到任务索引](#navigation)

---

<a id="architecture"></a>
## 1. 当前系统架构与扩展边界

完整矢量图见：

- [`docs/assets/dvmk_architecture.svg`](docs/assets/dvmk_architecture.svg)
- [`docs/dvmk_architecture.mmd`](docs/dvmk_architecture.mmd)

架构图强调“层次、组件和扩展点”，不重复本 README 的操作步骤。

核心分层：

```text
Interfaces & Reproducibility
        │
Data Products & Manifests
        │
Evaluation Layer
        │
Valuation Layer
        │
Market / Mechanism Layer
        │
Artifacts & Reports
```

围绕这条主链路有两个横向接口：

```text
Registry / Plugin API
Benchmark / Simulation layer (roadmap)
```

---

<a id="repo-layout"></a>
## 2. Repository Layout

```text
data_value_market_kit/
├── src/dvmk/
│   ├── cli.py
│   ├── core/
│   │   ├── config.py
│   │   ├── io.py
│   │   ├── deps.py
│   │   ├── artifacts.py
│   │   └── plugins.py
│   ├── evaluation/
│   │   ├── base.py
│   │   ├── registry.py
│   │   ├── runner.py
│   │   ├── text/
│   │   ├── image/
│   │   ├── audio/
│   │   ├── video/
│   │   ├── multimodal/
│   │   └── common/
│   ├── valuation/
│   │   ├── base.py
│   │   ├── registry.py
│   │   ├── runner.py
│   │   └── value_functions/
│   └── pricing/
│       ├── base.py
│       ├── registry.py
│       ├── runner.py
│       └── mechanisms/
├── configs/
│   ├── evaluation/
│   ├── valuation/
│   ├── pricing/
│   └── pipeline/
├── examples/data/
├── plugins/
├── tests/
├── docs/
│   ├── index.html
│   ├── assets/
│   └── dvmk_architecture.mmd
├── Makefile
└── pyproject.toml
```

---

## 3. 三个核心 Interface Contract

### Metric

```python
class BaseMetric:
    def compute(self, data, metadata=None, context=None) -> MetricResult:
        ...
```

输出：

```text
name
value
level
modality
dimension
details
artifacts
```

### Valuator

```python
class BaseValuator:
    def value(
        self,
        evaluation_vector,
        user_context,
        task_context,
        rights_bundle,
        cost_context,
    ) -> ValueResult:
        ...
```

### Market Mechanism

```python
class BaseMarketMechanism:
    def run(self, values, bids, supply, demand, market_context) -> PricingResult:
        ...
```

只要新的方法遵守对应 contract，就可以被现有 runner 组合。

---

## 4. 当前 Built-in Components

### Evaluation

轻量基础：

```text
text.lexical_diversity
image.metadata_quality
audio.metadata_quality
video.motion_metadata
multimodal.package_integrity
```

扩展评估：

```text
video.format_probe
video.segmentation.pyscenedetect
video.motion.optical_flow
video.temporal.ssim_consistency
video.cleanliness.basic_cv
video.safety.privacy_cv
common.cleanlab_label_quality
common.embedding_mmd_preview
common.litellm_semantic_judge
```

### Valuation

```text
valuation.weighted_user_task
valuation.distribution_preview_value
```

### Pricing / Mechanism

默认配置已覆盖：

```text
pricing.posted_price
pricing.first_price_auction
pricing.second_price_market
pricing.vcg
pricing.mcafee_double_auction
pricing.menu_pricing
```

源码中还包含：

```text
pricing.externality_vcg
pricing.budget_procurement
pricing.contribution_fairshare
pricing.no_arbitrage_projection
pricing.freshness_posted_price
```

这些 research-oriented mechanism 应在正式使用前结合各自假设、输入 contract 和测试进一步验证。

---

## 5. GitHub Pages Homepage

仓库已经提供一个纯静态主页：

```text
docs/index.html
docs/assets/site.css
docs/assets/dvmk_architecture.svg
docs/.nojekyll
```

### 本地预览

在 repo 根目录：

```bash
python -m http.server 8000 -d docs
```

浏览器打开：

```text
http://localhost:8000
```

### GitHub Pages 部署

GitHub repo 中进入：

```text
Settings
→ Pages
→ Build and deployment
→ Deploy from a branch
→ Branch: main
→ Folder: /docs
→ Save
```

启用后，默认 Pages 地址通常为 `https://yusenwu2022.github.io/data_value_market_kit/`。主页没有依赖后端服务或构建框架，直接托管 `docs/` 即可。

---

## 6. 开发命令速查

```bash
# 最小安装
make install

# 开发安装
make install-dev

# 完整 demo
make demo

# local plugin demo
make plugin-demo

# tests
make test

# lint
make lint

# test + lint
make check
```

---

## 7. Roadmap：从 Toolkit 到 Data Market Research Ecosystem

当前 repo 已经打通 Evaluation → Valuation → Pricing 的核心 contract。下一阶段最有价值的扩展不是继续堆零散 metric，而是围绕统一接口形成更完整的研究生态：

1. **Data-in-Market Benchmark**：数据产品在不同 buyer/seller population 和 rights/budget 条件下的市场表现 benchmark。
2. **Mechanism Design Benchmark**：在统一 market instance 上比较 auction、procurement、menu、fairness、no-arbitrage 和 dynamic mechanisms。
3. **LLM-evolved Valuation**：LLM 根据 benchmark feedback 自动提出、验证、筛选和演化新的 valuation function。
4. **Data Market Simulator**：多 buyer、多 seller、agent behavior、repeated clearing 和 feedback 的动态环境。
5. **Long-horizon Data Trading**：freshness、streaming、subscription、renewal、rolling auction 和长期激励。
6. **Reproducible Research Artifacts**：market instances、seeds、property checks、leaderboards、lineage 和 experiment reports。

这些方向在 [`docs/assets/dvmk_architecture.svg`](docs/assets/dvmk_architecture.svg) 中以 roadmap 层明确标注，与当前已实现组件分开显示。

---

## 8. License

MIT License. See [`LICENSE`](LICENSE).
