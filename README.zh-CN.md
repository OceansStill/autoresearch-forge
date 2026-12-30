# ![AutoResearch Forge](docs/assets/forge-banner.webp)

**v3.16.0 · 按研究问题挑选技能，把不同插件的技能组合在同一步。**

[English](README.md) · [递归自进化](#递归自进化) · [Idea Spark](#idea-spark) · [Forge Atlas](#forge-atlas) · [工作流设计来源](#工作流设计来源) · [科研工作流](#科研工作流) · [构建和安装](#构建和安装) · [试用项目](#试用一个研究项目) · [更新记录](CHANGELOG.md) · [引用 Forge](CITATION.cff) · [BibTeX](references.bib) · [作者与改动声明](NOTICE.md) · [许可说明](LICENSE.md)

假设一个新优化器在训练初期领先，随后却落后了。是更新规则本身有优势，还是学习率恰好适合最初几步？可以让 Codex 提出竞争解释，查找最接近的论文，设计能区分两种解释的实验，并把证据保留给下次研究。

**v3.16 更新**　[追踪记忆如何影响科研决策](docs/usage.md)。检索前记下原方案，采纳时引用改动原文，实验后核对同类问题是否复发。`usage report` 分开展示决策记录、跨会话回执和策略验证进度。普通查询保持只读。

**v3.15 更新**　[统一查询研究记忆](docs/memory.md)。用 `memory search` 找到文献或想法，用 `memory trace` 追踪实验、决定、稿件主张和策略候选。审计结果、主张支持度和是否继续分别显示，样本重叠和撤回会提示复核。

**v3.14 更新**　[从已审计的实验中改进研究策略](docs/field-learning.md)。例如，发现多个筛选条件同时满足时样本不足，可以提议提前估计有效样本数和不确定区间。历史回放只做诊断。独立留出和新项目影子评测都必须减少漏报且不增加误报，项目负责人才能保留这条建议。

**v3.13 更新**　[追踪每条主张并综合多个研究分支](docs/claims.md)，把实验完成、审计结果与具体科学结论分开。可[构造反例和筛选判别对照](docs/rivals.md)，[检查正控、配对和有效样本覆盖](docs/feasibility.md)，提交前[复核实验版本与样本](docs/team-runs.md)。

**v3.12 更新**　[多会话科研协作](docs/team.md)支持各对话独立做实验和改稿。可在提交前[核对实验与样本重叠](docs/team-runs.md)，对照[多个论文版本与评审意见](docs/manuscripts.md)，追踪上游证据撤回后需要复核的稿件。

**v3.11 更新**　[本地文献检索](docs/papers.md)支持关键词与多语种向量联合排序，可定位公式、对照、实验和局限。跨项目检索已选的文献卡和实验记录，核对结果相反时的两组条件，用独立标注页复测检索质量。

## 技能来源

| 插件 | Codex 技能数 | 适合的工作 |
| --- | ---: | --- |
| [Orchestra AI Research](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 98 | 重新定义问题、借鉴跨领域机制、准备训练与评测 |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 1 | 对照过去的证据提出竞争解释，连接原生程序、WebUI 和 16 个 [EvoSkills](https://github.com/EvoScientist/EvoSkills) |
| [ResearchStudio Idea](https://github.com/microsoft/ResearchStudio/tree/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea) | 4 | 用 Idea Spark 深入发展一个方案，检索论文、核对重合度，按需评价方案 |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 3 | 准备实验任务、预览、执行已授权的实验、查看结果 |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 88 | 查新、审计实验、核对结论、维护 Research Wiki |
| [Forge Atlas](docs/atlas.md) | 3 | 检索大模型现象、联系不同观测、推导能被检验的机制 |

[技能目录](catalog/skills.tsv)涵盖 **五个科研框架和一个 Forge 自研连接器**。223 个上游技能中，192 个可以直接用于 Codex，31 个在原生程序内使用。加上两个应用启动入口和三个 Atlas 技能，目录共 **228 项**，其中 **197 个 Codex 入口**。构建生成的 `build/marketplace/registry.json` 记录了每项的来源、路径和能力。

## 工作流设计来源

Forge 还从以下三个来源借鉴适合科研的做法，写成内置提示词和本地命令。它们无需额外安装，也不重复计入技能目录。

| 来源 | 借鉴的能力 | 在 Forge 中的实现 |
| --- | --- | --- |
| Wishful Research | 许愿式科研，先明确想突破的目标，再选择方法 | [`wish` 提示词](docs/discovery.md#compose-one-step)帮助定义目标、早期进展信号和不能牺牲的指标。 |
| [pstack](https://github.com/cursor/plugins/tree/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack)（Lauren Tan，poteto，土豆姐） | Reframe、Sharpen、Attack the Premise、No Prose、Arena | `reframe` 和 `sharpen` 澄清问题。`attack-premise` 提醒研究者复查[反复失败的共同前提](docs/discovery.md#repeated-failures)。[`audit-prompts`](docs/discovery.md#prompt-audit-and-ablation) 定位重复提示词。[`arena`](docs/discovery.md#independent-drafts) 支持独立构思与匿名盲评。 |
| [Ponytail](https://github.com/DietrichGebert/ponytail/tree/v5.3.3)（DietrichGebert） | 减少过度工程和针对假想问题的防御性代码 | `ponytail` 在实现阶段引导研究者只改动检验机制所需的代码，保留实验对照、回归检查和数据保护。 |

详见[设计来源与署名](NOTICE.md#workflow-design-credits)和 [Forge 提示词定义](forge_prompts.py)。

## 科研工作流

[本地全文检索](docs/papers.md)支持从页级索引定位公式、实验、附录和局限。配置论文库后，`step` 可在 `directions` 和 `evidence` 给出原文页码、摘录与同篇补读建议。使用 `--no-papers` 可跳过本地检索。

以优化器为例，可以用 `aris:formula-derivation` 推导更新规则，再把 `orchestra-ai-research:ml-training-recipes` 与 `aris:experiment-plan` 放在同一个设计步骤。若要判断某个状态变量的贡献，只需为这一步追加 `aris:ablation-planner`。

```mermaid
flowchart TD
    Q["科学目标与研究范围<br/>按步骤选择技能"] --> D["提出有价值的新问题<br/>Orchestra 与 EvoSkills"]
    P["Atlas 观测与原始文献"] --> D
    D --> H["区分竞争解释<br/>固定问题和判别性观测"]
    H --> M["独立构思与数学推导<br/>Idea Spark 与 ARIS"]
    M -.-> B["可选 Arena 盲评<br/>新操作、预测与对照"]
    B -.-> N
    M --> N["查新与候选实验设计"]
    N -->|授权后| T["检验候选操作，配平训练<br/>跟踪预期学习窗口"]
    N -->|授权后| C["Scientist v3 原生搜索<br/>冻结方案与隔离终评"]
    T --> R["ARIS 审查与跨实验比较<br/>分开判断完整性、验收和主张"]
    C --> R
    R --> W["Research Wiki<br/>记录证据范围与预测修订"]
    W -.->|训练不足，重看窗口| N
    W -.->|相同条件下反复落空，重审前提| D
    W -.->|新证据区分了旧解释| H
    W -.->|证据冲突，核对来源| R
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:14px,ry:14px,font-size:13px
```

例如，“机制分析已完成。请设计一个新架构。”进入架构研究，“只推导新优化器，不做超参搜索”只保留推导。`forge.py plan` 使用中英文规则区分研究对象、背景工具和否定表达，显示匹配词、备选模板及推断出的终点。遇到歧义可用 `--workflow` 指定[模板](forge_recipes.py)，用 `--through` 选择截止步骤。**计划不会自动启动模型、训练或评审。**

运行 `python3 forge.py step PROJECT decision --json` 查看 `next_questions` 中的建议，以及每条建议依据的候选、条件和记录。采纳与否由研究者决定。

| 模板 | 研究任务和组合示例 |
| --- | --- |
| `architecture` | 架构创新。结合 Idea Spark 与公式推导，设计从初始化开始的配平训练和消融。 |
| `optimizer` | 优化器。推导更新规则，对照更新幅度、调参预算和不同训练时长。 |
| `mechanism` | 从观测到的现象出发，核对原始证据的适用范围，用配对干预区分竞争解释。 |
| `theory` | 理论研究。推导、写证明和独立检查，省去实验设计与运行。 |
| `improvement` | 改进现有方法。从已有失败样例出发，比较简单修正和回归风险。 |
| `campaign` | 实验搜索。从任务设计开始，区分搜索分数与隔离终评。 |
| `general` | 通用研究。未匹配具体任务时，从竞争解释开始，按需要推进。 |
| `custom` | 自定义。按 `--use` 的顺序组合步骤，最少可只选一个技能。 |

<details>
<summary>查看 v2 的五插件协作图，了解旧项目的分工</summary>

```mermaid
flowchart TD
    A["科学研究目标"]
    subgraph Sources[" "]
        B["Orchestra<br/>创造性思维"]
        C["EvoScientist<br/>历史经验与竞争解释"]
    end
    A --> B
    A --> C
    B --> D["ResearchStudio Idea<br/>深入构思原创机制"]
    C --> D
    D --> E["ARIS + ResearchStudio<br/>创新性核查"]
    E --> F["Agentic Scientist v3<br/>实验设计与训练"]
    F --> G["ARIS<br/>实验审计与科学裁决"]
    G --> H["Research Wiki<br/>共享科研知识库"]
    H --> B
    H --> C
    style Sources fill:none,stroke:none
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:14px,ry:14px,font-size:13px
```

</details>

### 递归自进化

例如，多次构思都把旧方法换了个写法。Forge 可以让作者把旧方法拆开，替换一个关键依赖。如果这种修改仍然落败，下一轮会尝试反向推导，先证明新旧写法等价，再设计一个让等价关系失效的操作。

```mermaid
flowchart TD
    L["Wiki 证据与历史评审"] --> R["当前研究版本"]
    R --> Q{"本轮改进什么？"}
    Q -->|构思技能| A["用新题盲评候选技能与当前技能"]
    Q -->|选择策略| B["从本地或其他项目提出新策略"]
    B --> C["新旧策略各自改写两个起点<br/>每个起点用一组不同的保留题"]
    C -->|两组均胜出| G["只保留选择策略"]
    G --> A
    C -->|未同时胜出| K["保留原版本并记录结果"]
    A -->|胜出| W["在启用实测的项目中应用本地技能"]
    A -->|未胜出| K
    K --> Q
    W --> F["复核后续结果与来源项目的裁决"]
    F -->|出现退步| U["回滚受影响的版本"]
    U --> R
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:12px,ry:12px,font-size:13px
```

- `evolve propose --auto` 从核验过的评审中找到失分项，针对原创性、预测、问题重要性或可行性修改构思步骤。也可以[试用审过的 EvoScientist AutoSkills 草案](docs/autoskills.md)。
- `evolve propose --from-project` 可借用另一个项目针对同类问题保留的策略。两种策略各从两个起点生成构思技能，每组作者在独立上下文中回答相同题目。两组盲评都通过后，新策略生成的研究版本还要另用一批新题与当前版本比较。
- 默认只演练。只有在 `evolve init` 时显式加 `--prospective` 才会影响该项目的 `step proposal` 和之后新建的非历史 Idea Spark 作者材料。模型作答和评审由宿主组织，既有插件和评分规则保持不变。
- 用 [团队经验](docs/lesson-bridge.md) 生成仅限原项目的构思策略候选。要用于实际构思，还需明确保留设计建议并另行通过构思盲评。

**验证结果**　`python3 -m evals.evolution` 用 18 道预设题演练六轮选择和三次回滚。另一次[公开 AutoML 成绩回放](docs/replay.md)覆盖 104 个任务，两次修改均未通过。最后 19 个保留任务族中，系统和固定基线选择了同一种方法。科研创造力能否提高仍需独立检验。

详见[分步操作、选择规则和回滚](docs/evolution.md)。

### Idea Spark

![机器人铁匠在同一张蓝图上比较三种烧红的锻件，分别是弹簧、回环和分支。](docs/assets/idea-spark.webp)

循环加深后，平均准确率持平可能掩盖了两组变化，有些错误得到纠正，有些正确答案被改错。先逐题核对两种变化。如果目标是构造新方法，再问共享更新怎样才能修正错误并保留正确解。让不同视角面对同一个问题，分别从不同前提出发。

```mermaid
flowchart TD
    G["长期科学研究目标"] --> A["LLM Phenomena Atlas<br/>现象与未解矛盾"]
    G --> O["Orchestra<br/>跨领域理论与假设挑战"]
    G --> E["EvoSkills<br/>研究机会与竞争解释"]
    G --> W["Research Wiki<br/>历史实验与失败经验"]
    A --> P["固定科学问题与区分性观察"]
    O --> P
    E --> P
    W --> P
    P --> T["Idea Spark<br/>理论驱动"]
    P --> S["Idea Spark<br/>架构驱动"]
    P --> L["Idea Spark<br/>学习与优化驱动"]
    T --> V["按分支精炼<br/>保留上一轮预测"]
    S --> V
    L --> V
    V --> D["数学推导与机制比较"]
    D -.->|检验联合预测| J["分别移除两种操作<br/>对比单独使用和共同使用"]
    J --> R
    D --> R["ARIS 查新与独立评审"]
    R --> F["获授权后训练与验证<br/>检查是否覆盖预期生效区间"]
    F -.-> W
    style P fill:#fff0ce,stroke:#d69e2e,color:#422006
    classDef spark fill:#dbeafe,stroke:#2563eb,color:#172554
    class T,S,L spark
```

图中的三个视角可替换。先用 `spark draft` 保存尚未验证的操作、对照和预测。用 `spark refine` 独立修改各分支。只有能提出共同作用下的新预测时，才用 `spark combine` 准备联合方案。选定分支后可用 `--depth experiment` 请求原生实现核查。

`spark prepare` 生成各自的本地题面，`spark start` 初始化一个原生运行目录，`spark next` 返回宿主当前应执行的指令。`spark status` 区分准备、已生成、校验失败和可供推导的提案。`spark synthesize` 列出各路原始依据，供研究者比较预测。实际构思仍需宿主模型执行原生步骤。只要求诊断时，保留解释和区分性实验即可。

[运行示例与历史同题对照](docs/spark.md) · [微软上游机制构造规则](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/SKILL.md#L58-L80) · [充分训练与验证条件](docs/training.md)

### Forge Atlas

增加循环次数后准确率持平，答对的还是同一批题吗？先逐题统计改对和改错的数量。即使每题的答案都没变，隐状态是否收敛、后续计算是否仍有作用，也需要单独检验。还可以对照[答案保持的鉴别方法](https://github.com/OceansStill/llm-phenomena-atlas/blob/082dfd947e4a6d970684adcde3083bd5eb058208/differential-diagnosis.md#loop)和[隐状态轨迹是否具有计算功能](https://github.com/OceansStill/llm-phenomena-atlas/blob/082dfd947e4a6d970684adcde3083bd5eb058208/open-questions.md#trajectory)，寻找能区分两种解释的证据。

[LLM Phenomena Atlas](https://github.com/OceansStill/llm-phenomena-atlas/tree/082dfd947e4a6d970684adcde3083bd5eb058208) 独立维护。默认版本包含 66 项现象、16 种诊断、79 篇论文及技术报告、98 条有向引用、82 条诊断引用和 6 个开放问题。项目自己的假说、实验和裁决留在本地 Research Wiki。

| 新建 `mechanism` 项目的步骤 | Forge Atlas 技能 | 在这一步做什么 |
| --- | --- | --- |
| `directions` | `phenomena-search` | 检索相近现象，找出模型、任务或测量口径的关键差异。 |
| `evidence` | `phenomena-connect` | 对照论文和诊断方法，寻找现象间的联系、表面矛盾和能导出不同预测的解释。 |
| `proposal` | `phenomena-to-mechanism` | 推导机制，设计判别实验，说明在什么条件下值得研究新架构或优化器。 |

```mermaid
flowchart TD
    O["科学问题或异常观测"] --> A["只读 Atlas 快照"]
    A --> S["检索相关现象，核对原始论文与证据范围"]
    S --> C["比较关联和矛盾，提出竞争解释"]
    C --> M["推导数学机制与不同预测"]
    M --> T["设计能区分解释的实验"]
    T -->|获授权后验证| D{"证据支持什么？"}
    D --> E["解释已有现象或记录新观测"]
    D --> P["候选架构或优化器"]
    P --> V["获授权后进行配平训练与验证"]
    V --> W["本地 Research Wiki"]
    E --> W
    W -.->|经核实后另行提议更新| A
```

```bash
python3 forge.py atlas fetch
python3 forge.py atlas search "循环次数增加后准确率没有提高"
python3 forge.py atlas connect latent-overthinking latent-orbits cyclic-fixed-points
python3 forge.py atlas browse atlas.html
```

只有 `atlas fetch` 下载公开数据。搜索和导出都在本地完成，无需向量数据库。新建的架构、优化器和通用项目在识别到语言模型问题后，也会选用现象检索与关联分析。详见[固定数据版本、保存参考笔记与转入方法研究](docs/atlas.md)。Forge 不会自动向公共图谱写入内容。

### 从观测回到设计

例如，隐状态重新接近早先的位置时，模型是否更容易改错原本正确的答案？先把这两个现象放在同一批样本上，检查原论文的测量位置，再考虑二者能否独立变化。在完成构建和 `atlas fetch` 后运行下面的例子。

```bash
p=../trajectory-study
python3 forge.py init "$p" --question "为循环语言模型设计新架构" --through design
python3 forge.py step "$p" directions --atlas latent-orbits latent-overthinking
python3 forge.py spark prepare "$p" first --atlas latent-orbits latent-overthinking \
  --problem "在修正错误的能力不下降时，怎样减少后续计算对正确答案的破坏？"
```

这会为不同作者准备独立任务，图谱信息仅供阅读。已有实验时，`step` 会结合经验提示下一步。训练不足时先找出错过的观测窗口。相同条件下多次未兑现预测时，检查去掉共同假设后还有什么值得研究。需要考察修订后的预测时，可在新的 `spark prepare` 命令中用 `--lesson ID` 指定经验。

### 从科研目标出发

假设两次优化器改动都只在训练早期领先。先明确希望哪项收益持续到什么时候，以及哪些精度或成本不能牺牲。再问，如果把每步更新幅度配平，优势还会持续吗？这样就能区分更新方向带来的收益和步长暂时合适这两种解释。

如果两种不同改动在相同条件下都未能兑现同一预测，`forge.py step` 会提示复查[共同前提](docs/discovery.md#repeated-failures)，并关联两份记录。在这个例子中，尝试第三种改动前，先检查早期领先能否预测长期收益。

```bash
python3 forge.py plan --question "只重构研究问题，为什么优化器的优势随训练消失？"
python3 forge.py plan --question "用 AdamW 训练新架构" --prompt directions=wish,sharpen
python3 forge.py prompts
python3 forge.py audit-prompts
```

用 `--prompt directions=none` 可以清空该步的提示列表。需要独立构思时，可以用 [Arena 分发独立任务书并盲评](docs/discovery.md#independent-drafts)，也可以对同一问题比较三种提示。[离线消融](evals/offline.json)只衡量任务范围识别和重复失败提醒，科研原创性仍需用实际方案检验。

### 并排研究多个机制

假设循环模型学会了在部分样本上保留旧状态。一个简单的竞争解释是所有样本的更新幅度都变小了。把这两种解释保留下来，比较它们在更新幅度配平后各自预测什么。用[候选记录](docs/evidence.md#keep-competing-mechanisms-in-view)关联每条路线的原始草案、Idea Spark 卡片、实验结果和审查。

```bash
python3 forge.py init ../state-study --question "基于机制分析，设计循环模型的新架构，只做实验设计"
python3 forge.py evidence candidate ../state-study retain \
  --operation "根据旧状态调节新信息的写入量" --assumption "有用的旧信息可以被识别" \
  --prediction "配平更新幅度后仍有选择性收益" --horizon "比较第 500 和 1000 步"
python3 forge.py evidence candidate ../state-study scale \
  --operation "使用固定的残差系数" --assumption "收益完全来自缩小步长" \
  --prediction "配平更新幅度后差距消失" --horizon "比较同样两个时间点"
python3 forge.py step ../state-study proposal
python3 forge.py step ../state-study design --candidate retain
python3 forge.py train init ../state-study --candidate retain --learning-window 500 1000
```

- 同一个问题可以保留多个候选。指定 `--candidate` 后，从提案到裁决的记录分开存放。先找出各个候选会给出不同预测的条件，观察到新证据后再比较。
- [Arena](docs/discovery.md#compare-existing-outputs) 可以匿名比较三个工作流的已有输出。评审可将等价机制分组，未判定的机制数保持未知。
- 在 [训练计划](docs/training.md) 中设置 `"learning_window": [500, 1000]`，并把两端加入 `horizons`。报告分开显示计划完成情况、预测窗口覆盖情况和各随机种子的配对差值。覆盖窗口本身不能证明收益。
- “先不要查新”省略独立查新步骤，Idea Spark 仍可能内部检索。只想使用已有材料时，明确写“不要联网或检索”。请核对手动指定的技能是否符合要求。

### 在一个或多个会话中推进同一问题

一个对话就能开展研究，也能维护多个项目。需要[跨对话协作](docs/team.md)时，两个、三个或更多对话可以接续同一问题、分工合作，或并行探索不同假说。

以上面的优化器为例，关键问题是让基线每一步的参数更新幅度与新方法相当后，新方法是否仍能在训练初期领先。Codex 按任务需要写下交接记录，下一次会话可以沿着同一个问题继续。

| `handoffs/` 下的文件 | 在这个例子中记录什么 |
| --- | --- |
| `directions.md` | 重新定义问题。早期优势来自更新方向，还是仅仅来自更新幅度？ |
| `evidence.md` | 核对旧实验是否记录了参数更新量的范数和验证曲线，标出缺失的测量。 |
| `proposal.md` | 写出预测。如果优势来自方向，配平更新幅度后，新方法在训练初期仍应领先。 |
| `novelty.md` | 哪些论文已检验过这条预测？对照有何不同？检索还遗漏了哪些范围？ |
| `design.md` | 固定初始权重、数据顺序和训练词元预算，加入更新幅度匹配的基线，提前选定评测时间点。 |
| `results.md` | 对已授权执行的实验，记录命令、运行目录、实测更新幅度、曲线和失败尝试。 |
| `decision.md` | 判断证据更支持哪种解释，列出未解问题。如果只做了短训，长期表现仍然未知。 |

归档时，ARIS 会在 `research-wiki/` 中关联方案、论文和实验记录。下一轮先读相关卡片，再写明哪些预测或对照因此改变。例如，如果配平更新幅度后早期优势消失，下一次比较优化器时就保留这个对照。EvoScientist 的会话记忆单独保存，需要显式转交才能共享。

### 从候选机制到下一轮预测

| 要解决的问题 | Forge 的处理方式 |
| --- | --- |
| 怎样避免过早集中在同一种局部修改？ | 通用、架构和优化器模板结合 Orchestra 的跨领域思考与 EvoSkills 的 `research-ideation`，先比较能导出不同预测的解释。原生技能需要已有的 EvoScientist 会话。 |
| 推导的对象和查新的对象是否一致？ | `evidence spark` 核验候选版本和原生回执。推导与查新沿用同一条机制记录，保留校验失败和未覆盖的文献。 |
| 短训落后能否说明方法无效？ | [训练平台](docs/training.md)在相同种子、样本顺序、调参机会与计算预算下比较基线、简单对照和候选，按预定训练长度出具曲线。开发集结果和原生隔离终评分开记录。 |
| 失败如何影响下一轮？ | `evidence review` 关联原始主张和审计。Orchestra 跨实验比较后，用 `evidence learn` 写明预测或对照改了什么。`step` 引用适用记录。可以[按条导出](docs/evidence.md)到本地 EvoSkills 记忆。 |

`train init PROJECT --demo` 准备合成数据示例，`train plan PROJECT` 显示试验矩阵。只有显式调用 `train run PROJECT` 才执行本地训练。另有[可选 PyTorch 语言模型](training/causal_lm.py)和自定义训练器接口。`train slurm` 只生成数组脚本。

## 构建和安装

使用 Linux、Git、Python 3.9 或更新版本，以及支持 `codex plugin` 的 Codex CLI。构建器只使用 Python 标准库，按[固定版本](sources.lock.json)读取上游源文件。构建和注册不会调用模型或启动实验。

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git autoresearch-forge-v3
cd autoresearch-forge-v3
python3 build.py
python3 -m unittest discover -s tests -v
```

**从更早版本升级**时请保留旧版目录和研究项目。若此前注册过同名本地市场，在新版本构建和测试通过后执行一次 `codex plugin marketplace remove autoresearch-forge`，解除与旧路径的绑定。首次安装跳过这一步。

在新版仓库根目录执行以下命令。可省略不需要的插件，避免从多个市场重复启用同名插件。保留生成的市场目录，注册后新开 Codex 会话。

```bash
codex plugin marketplace add "$PWD/build/marketplace"
codex plugin add orchestra-ai-research@autoresearch-forge
codex plugin add evoscientist@autoresearch-forge
codex plugin add researchstudio-idea@autoresearch-forge
codex plugin add agentic-scientist-v3@autoresearch-forge
codex plugin add aris@autoresearch-forge
codex plugin add forge-atlas@autoresearch-forge
codex plugin list --marketplace autoresearch-forge --json
```

## 试用一个研究项目

构建完成后，在 Forge 仓库根目录运行。以下命令只检索和预览。问题含有私密信息时，可省略 `--question`，按提示输入，避免进入终端历史。

```bash
python3 forge.py workflows
python3 forge.py skills --capability design
python3 forge.py skills --provider evoscientist --kind evo-native
python3 forge.py plan --question "为什么一个优化器在训练初期领先，随后却落后？" --through design
```

**从零组合**。下面的计划只推导机制和设计消融。两个步骤都允许跨插件选技能，交接时只读问题、相关 Wiki 卡片和计划内已有的笔记。

```bash
python3 forge.py plan --workflow custom --question "新模块的收益来自哪些可学习参数？" \
  --use proposal=researchstudio-idea:idea-spark,aris:formula-derivation \
  --use design=orchestra-ai-research:ml-training-recipes,aris:ablation-planner
```

**创建并调整项目**。`init` 在全新目录保存 `question.md`、[项目指引](WORKFLOW.md) `AGENTS.md`、`forge-plan.json`、`handoffs/` 和空白 `research-wiki/`。以下示例先生成架构研究计划，再替换构思技能并增加消融设计。`--skip novelty` 只移除外层查新步骤，Idea Spark 仍有内部检索。仅需推导时可单选 `aris:formula-derivation`。

```bash
python3 forge.py init ../architecture-study --question "新的循环架构需要学习哪些状态？" --through design
python3 forge.py replan ../architecture-study --use proposal=aris:formula-derivation \
  --add design=aris:ablation-planner
python3 forge.py step ../architecture-study design
python3 forge.py status ../architecture-study
python3 forge.py doctor ../architecture-study --stage design
```

- `--use` 替换该步的技能或加入新步骤，`--add` 追加技能。多个技能用逗号分隔，多个步骤分别传参。`--through` 包含指定的最后一步。使用 `replan --through results` 可从设计延长到结果，保留当前选项并补回后续模板默认值。指定 `--workflow` 会从所选模板重新开始。重新规划不会清理旧笔记，复用前需检查是否仍适用。
- `step` 提示单步任务和相关证据。`status` 在研究问题或前置步骤变化后将受影响的旧笔记标为 `stale`。先核对原始范围，再修订交接记录。
- `doctor` 默认检查所选技能、版本、Python 依赖、阶段适用范围和已知原生输入，存在缺口时返回非零。`--files-only` 只检查安装文件和版本。`--stage` 只检查当前步骤。`--context` 指向已有 v3 任务或阶段目录，`--evo-workspace` 指向已有 EvoScientist 工作区。目录存在无法证明原生会话、服务账号或 GPU 可用。`skills`、`plan`、`step` 和 `doctor` 支持 `--json`。
- 原生技能须在相应应用的授权会话或实验阶段使用。目录中的宿主入口仅标明访问方式。Forge 不会为某个内部技能启动整个实验，也不会自动同步私人历史。若缺少可选运行环境，可按下方说明安装，或用 `--use evidence=aris:research-lit` 调整此例。
- 在 `../architecture-study` 启动 `codex` 后，可以请它“按照 forge-plan.json，只做 design，给出配平训练预算和区分机制的消融，不启动训练”。项目默认通过 `.gitignore` 忽略全部内容，分享前请检查实际文件。

**旧项目迁移**。`status` 支持 v2、v3.0、v3.1、v3.2、v3.3、v3.4、v3.5、v3.6、v3.7、v3.8、v3.9、v3.10、v3.11、v3.12、v3.13、v3.14 和 v3.15。已有自进化评测请在原版本上继续。核对自选技能后，用 `replan PROJECT --workflow auto` 采用新版默认组合并备份未修改的旧版指引。v3 的自定义指引保留原样。无计划且有自定义指引的旧项目需手动合并。新项目会写入 ARIS 只读角色文件。

## 额外运行环境

- [Orchestra](adapters/orchestra-ai-research/INSTALL.md) 的构思技能可直接使用。训练、评测需要相应软件与硬件。自动迭代和会话记录均按需启动。
- [ResearchStudio Idea](adapters/researchstudio-idea/INSTALL.md) 提供检索工具、Idea Spark 和 PDF 提取的环境说明。未公开的构思留在本地，对外检索只使用公开主题词。
- [ARIS](adapters/aris/INSTALL.md) 提供辅助脚本与环境说明。外部评审、付费检索和算力服务需要相应权限。
- [EvoScientist](adapters/evoscientist/INSTALL.md) 安装缺少的原生技能和 WebUI，跳过常驻服务的启动。
- [Agentic Scientist v3](adapters/agentic-scientist-v3/INSTALL.md) 构建实验管理界面。`preview` 只预览示例配置。`doctor` 可检查尚未满足的条件。隔离终评和论文阶段需要 Docker。

如需安装后两个应用，先准备 [uv](https://docs.astral.sh/uv/)、Git、Node.js 22、npm 和网络连接，在 Forge 仓库根目录执行以下命令。两个应用分别安装到独立的 Python 3.12 环境。

```bash
plugins="$PWD/build/marketplace/plugins"
evo="$plugins/evoscientist/scripts/runtime.py"
v3="$plugins/agentic-scientist-v3/scripts/runtime.py"

python3 "$evo" install
python3 "$evo" skills
python3 "$evo" webui-check

python3 "$v3" install
python3 "$v3" preview
python3 "$v3" doctor
```

默认运行目录为 `~/.local/share/research-plugins`。需要隔离时，在安装和启动 Codex 前设置 `RESEARCH_PLUGIN_HOME`。请把密钥留在仓库外。正式运行前核对模型权限、数据范围、算力预算和实际命令。

## 离线构建

执行 `python3 build.py --sources DIR`，目录内放置名为 `aris`、`agsci`、`orchestra` 和 `researchstudio` 的 Git 仓库。各仓库需包含指定提交。构建只读取提交中的文件，应用安装仍需要单独下载依赖。构建器会保留已有目录。另建一份可用 `--output PATH`，为测试和 `forge.py` 设置 `FORGE_MARKETPLACE=PATH`，或为单次命令指定 `--marketplace PATH`。

## 引用和署名

> Yijia Li (CUHK-SZ). *AutoResearch Forge*, version 3.16.0, 2026. [GitHub](https://github.com/OceansStill/autoresearch-forge)

引用 Forge 时，请使用 [references.bib](references.bib) 中的 `autoresearchforge` 条目或 [CITATION.cff](CITATION.cff)，并同时引用实际使用的上游论文和软件。再分发前请查看[改动声明](NOTICE.md)与[各组件许可](LICENSE.md)。

- [ARIS](https://arxiv.org/abs/2605.03042) · Yang, Li & Li
- [EvoScientist / EvoSkills](https://arxiv.org/abs/2603.08127v2) · Lyu et al.
- [The Agentic Scientist](https://arxiv.org/abs/2610.18933) · Lange et al.
- [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) · Orchestra Research
- [ResearchStudio-Idea](https://arxiv.org/abs/2607.04439) · Zhao et al.
