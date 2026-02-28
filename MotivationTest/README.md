## MotivationTest: Online Write Gating Motivation Experiments

### 目录结构

- `requirements.txt`：实验所需依赖。
- `src/`：
  - `config.py`：全局配置与默认参数。
  - `llm.py`：可插拔 LLM 后端（HF / mock）与 token 统计。
  - `memory_store.py`：长时记忆存储、检索、TTL 与冲突检测。
  - `agent.py`：多轮 QA agent，带 PLAN/STEP/VERIFY/FINAL phase 与写入策略。
  - `datasets.py`：HotpotQA / FEVER / toy 数据加载与 fallback。
  - `metrics.py`：EM/F1、FEVER 准确率、token 与记忆统计。
  - `runtests.py`：实现 MotTest-1/2/3 的主入口。
  - `plots.py`：使用 matplotlib 画动机实验图。
- `outputs/`：
  - `logs/`：每次运行的 JSONL 日志与表格。
  - `figures/`：每次运行的 PNG 图像。

### 环境与依赖

在项目根目录下，使用你提供的虚拟环境（或任意 Python 3.10+ 环境）：

```bash
source /home/kec23008/auto-paper-reading/venv/bin/activate
cd /home/kec23008/GatedRAG/MotivationTest
pip install -r requirements.txt
```

- **LLM 后端与优先级**（`backend=auto` 时）：
  1. **本地 8000 端口**：若 `config.yaml` 中配置了 `llm.local_base_url`（如 `http://localhost:8000/v1`）且服务可用，优先使用本地 Qwen-4B 等（OpenAI 兼容 API）。
  2. **在线 GPT API**：若配置了 `llm.openai_api_key` 或环境变量 `OPENAI_API_KEY`，则使用在线 API。
  3. **Mock**：仅当上述均不可用时使用，用于快速跑通 pipeline。
- 固定后端：`--backend local`（仅本地）、`--backend openai`（仅在线）、`--backend hf`（本地 HF 模型）、`--backend mock`；或设置环境变量 `LLM_BACKEND`。
- **配置文件**：在项目根目录下新建或编辑 `config.yaml`，填写 `llm` 段（见下方「config.yaml 示例」）；未配置项可使用默认值或环境变量。

### config.yaml 示例

在 `MotivationTest/config.yaml` 中配置 LLM（可只填需要替换的项，其余有默认值）：

```yaml
llm:
  local_base_url: "http://localhost:8000/v1"
  local_model: "Qwen4-4B"
  openai_api_key: ""                 # 或设环境变量 OPENAI_API_KEY
  openai_base_url: null
  openai_model: "gpt-4o-mini"
```

替换为你自己的 API Key、本地模型名或代理地址即可。

### 数据集下载与缓存位置

- 使用 HuggingFace `datasets` 时，数据会下载到 **默认缓存目录**：
  - Linux/macOS：`~/.cache/huggingface/datasets`
  - 可通过环境变量覆盖：`export HF_DATASETS_CACHE=/path/to/cache` 或 `export HF_HOME=/path/to/cache_root`（datasets 会在其下使用 `datasets` 子目录）
- 本仓库代码未指定 `cache_dir`，因此使用上述默认位置；首次运行 `hotpotqa` 或 `fever` 时会自动下载，之后复用缓存。
- 若下载失败（无网络或权限），会自动退回到内置 toy 数据集（约 3 条示例循环），保证流程可跑通。
- **快速跑通（避免 GPU OOM / 加速）**：设置 `MEMORY_USE_TFIDF=1` 可强制记忆检索使用 TF-IDF 而非 sentence-transformers，无需 GPU、速度更快，例如：`MEMORY_USE_TFIDF=1 python -m src.runtests --test mot1 --dataset hotpotqa --n 50 --backend mock`

### 关于“真实”测试结果与 mock 后端

- **Token / 记忆曲线**：在 **mock** 后端下，prompt 构造与写入策略逻辑是真实的，因此 **prompt token 随 turn 增长、记忆条数/字符数、bad hit / stale / conflict 等曲线和表格在结构上是正确的**，可用于检查实验 pipeline 和画图逻辑。
- **成功率（EM/F1）**：mock 后端返回的是模板化文本，**不是真实答案**，因此 `avg_em` / `avg_f1` 在 mock 下**没有参考价值**；要得到有意义的准确率，需使用真实 LLM（`--backend hf` 或接入 API）。

### 快速运行（Quick mode, n=50）

在只想看趋势、不追求高精度时，可以用较小的样本数 `n=50`：

```bash
cd /home/kec23008/GatedRAG/MotivationTest
python -m src.runtests --test mot1 --dataset hotpotqa --n 50 --backend local
python -m src.runtests --test mot2 --dataset hotpotqa --n 50 --backend local
python -m src.runtests --test mot3 --dataset hotpotqa --n 50 --backend local
```

- 所有输出会写到 `outputs/logs/`（JSONL 日志 + CSV 总结表）和 `outputs/figures/`（PNG）。
- 若 HuggingFace 数据集下载失败，会自动退化到内置 toy 数据集，仍可完整跑通流程。

### Motivation Test #1：Prompt Token Growth（MotTest-1）

- **目标**：比较三种写入策略下的 prompt token 增长：
  - `WRITE_NOTHING` (`write_nothing`)：不写入长期记忆。
  - `ALWAYS_WRITE` (`always_write`)：所有候选记忆都写入。
  - `LITEGATE` (`litegate`)：仅在 `VERIFY/FINAL` phase 写入，带简单冲突检测和 TTL。
- 运行命令：

```bash
python -m src.runtests --test mot1 --dataset hotpotqa --n 200 --backend auto
```

- 产物：
  - 图像：`outputs/figures/mot1_tokens_vs_turn_*.png`
    - 横轴：turn（PLAN/STEP/VERIFY/FINAL）
    - 纵轴：平均累计 prompt tokens（三条曲线对应三种策略）
  - 表格：`outputs/logs/mot1_*/mot1_summary.csv`
    - 每种策略的成功率（EM/F1）、平均累计 tokens、最终记忆大小等。

**预期趋势**：
- `ALWAYS_WRITE` 的 token 曲线随 turn 近似线性抬升，长期记忆规模最大。
- `WRITE_NOTHING` token 成本最低，但成功率较差。
- `LITEGATE` 在 token 成本上明显低于 `ALWAYS_WRITE`，而成功率接近或略优于 `WRITE_NOTHING`，作为在线写入控制的动机示例。

### Motivation Test #2：Error Amplification（MotTest-2）

- **目标**：研究在固定 turn 注入一条“看似合理但错误”的记忆后，错误会如何在多轮推理中被检索/重写放大。
- 设计：
  - 在 turn `t_inject = 3` 向记忆中注入一条 `BAD_FACT`，形如：
    - `BAD_FACT: For question 'Q', the answer is definitely WRONG_<gold_answer>.`
  - 比较：
    - `ALWAYS_WRITE`：所有候选记忆照写。
    - `LITEGATE`：带 phase gating + 简单冲突 gating。
- 运行命令：

```bash
python -m src.runtests --test mot2 --dataset hotpotqa --n 200 --backend auto
```

- 产物：
  - 图像：`outputs/figures/mot2_bad_hit_vs_turn_*.png`
    - 横轴：turn
    - 纵轴：bad_memory_hit_rate（在该 turn 检索到 is_bad 记忆的概率）
  - 表格：`outputs/logs/mot2_*/mot2_summary.csv`
    - 每种策略的 `bad_hit_rate`、成功率下降情况等。

**预期趋势**：
- 在 `ALWAYS_WRITE` 下，bad 记忆会被多次检索并写回，`bad_hit_rate` 在后期 turn 明显偏高。
- `LITEGATE` 在冲突检测 + phase gating 下，可显著降低 bad 记忆被检索和重写的频率，从而减轻错误滚雪球效应。

### Motivation Test #3：Staleness / Conflict Stability（MotTest-3）

- **目标**：模拟事实更新事件，观察带/不带 TTL、versioning 的系统在面对“旧事实 + 新事实”时的稳定性。
- 设计：
  - 在较早的 turn `t_inject = 2` 写入一条 `FACT_OLD`。
  - 在后续 turn `t_update = 4` 写入一条 `FACT_NEW`，与旧事实冲突。
  - 策略对比：
    - `ALWAYS_WRITE`：简单追加，既有旧事实又有新事实，无 TTL。
    - `LITEGATE + TTL`：旧事实在 update 之后被赋予较短 TTL，过期后不再参与检索。
    - `LITEGATE + conflict(versioning)`：旧/新事实打上相同 `version_group`，冲突检测时更倾向于写入/使用新版本。
- 运行命令：

```bash
python -m src.runtests --test mot3 --dataset hotpotqa --n 200 --backend auto
```

- 产物：
  - 图像：`outputs/figures/mot3_stale_conflict_*.png`
    - 横轴：turn
    - 纵轴：stale_hit_rate 或 conflict_rate（取决于日志中是否存在对应事件）。
  - 表格：`outputs/logs/mot3_*/mot3_summary.csv`
    - 每种策略的 `stale_hit_rate` / `conflict_rate`、最终成功率与稳定性指标等。

**预期趋势**：
- `ALWAYS_WRITE` 在 update 之后仍会频繁检索到 `FACT_OLD`，`stale_hit_rate` 较高，导致答案在不同 episode/turn 之间波动。
- 带 TTL 的 `LITEGATE` 会在一定时间后自动“遗忘”旧事实，使 stale hit 显著下降。
- 带 conflict versioning 的 `LITEGATE` 即使保留旧事实，也会更一致地偏向新版本，从而在相似 token 成本下获得更稳定的表现。

