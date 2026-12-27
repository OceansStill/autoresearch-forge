# AutoResearch Forge

**v3.0.0 · 按研究问题挑选技能，把不同插件的技能组合在同一步。**

[English](README.md) · [科研工作流](#科研工作流) · [构建和安装](#构建和安装) · [试用项目](#试用一个研究项目) · [更新记录](CHANGELOG.md) · [引用 Forge](CITATION.cff) · [BibTeX](references.bib) · [作者与改动声明](NOTICE.md) · [许可说明](LICENSE.md)

假设一个新优化器在训练初期领先，随后却落后了。是更新规则本身有优势，还是学习率恰好适合最初几步？可以让 Codex 提出竞争解释，查找最接近的论文，设计能区分两种解释的实验，并把证据保留给下次研究。

## 技能来源

| 插件 | Codex 技能数 | 适合的工作 |
| --- | ---: | --- |
| [Orchestra AI Research](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 98 | 重新定义问题、借鉴跨领域机制、准备训练与评测 |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 1 | 对照过去的证据提出竞争解释，连接原生程序、WebUI 和 16 个 [EvoSkills](https://github.com/EvoScientist/EvoSkills) |
| [ResearchStudio Idea](https://github.com/microsoft/ResearchStudio/tree/063f10088af49909e1a4a7ea8d29efe19633f34e/ResearchStudio-Idea) | 4 | 用 Idea Spark 深入发展一个方案，检索论文、核对重合度，按需评价方案 |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 3 | 准备实验任务、预览、执行已授权的实验、查看结果 |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 88 | 查新、审计实验、核对结论、维护 Research Wiki |

[技能目录](catalog/skills.tsv)按 10 类能力标注了 **223 个上游技能**。其中 192 个可以直接在 Codex 中使用，另有 31 个在原生程序内使用，包括 EvoScientist 内置的 2 个、16 个 EvoSkills 和 Agentic Scientist v3 内部的 13 个。加上 Forge 提供的两个应用启动入口，目录共 **225 项**，其中 **194 个 Codex 入口**。构建会生成 `build/marketplace/registry.json`，保留每项的来源、路径、能力和调用入口。

## 科研工作流

以优化器为例，可以用 `aris:formula-derivation` 推导更新规则，再把 `orchestra-ai-research:ml-training-recipes` 与 `aris:experiment-plan` 放在同一个设计步骤。若要判断某个状态变量的贡献，只需为这一步追加 `aris:ablation-planner`。

```mermaid
flowchart TD
    Q["研究问题"] --> P["按问题推荐组合<br/>可调整技能和顺序"]
    K["技能目录<br/>按能力、来源筛选"] --> P
    P --> F["forge-plan.json<br/>技能与交接文件"]
    F --> A["架构与优化器<br/>推导机制与训练对照"]
    F --> B["理论研究<br/>推导、证明与复核"]
    F --> C["实验搜索<br/>任务、预算与评测"]
    A --> D["交付设计"]
    C --> D
    D -->|已授权执行| E["实验记录与证据审查"]
    E --> W["Research Wiki<br/>更新下一轮预测"]
    B --> W
    W -.-> P
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:14px,ry:14px,font-size:13px
```

图中展示了三种组合。每个项目只采用选中的步骤。`forge.py plan` 根据中英文关键词推荐一个[内置模板](forge_recipes.py)，显示匹配词。遇到多重意图，可用 `--workflow` 指定。**只要求设计时，交付方案后就停止。** 计划中的步骤不构成实验授权。

| 模板 | 研究任务和组合示例 |
| --- | --- |
| `architecture` | 架构创新。结合 Idea Spark 与公式推导，设计从初始化开始的配平训练和消融。 |
| `optimizer` | 优化器。推导更新规则，对照更新幅度、调参预算和不同训练时长。 |
| `mechanism` | 机制分析。把现象分析、配对干预和信号恢复实验放在一起。 |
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

### 用一个问题串起多次会话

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

## 构建和安装

使用 Linux、Git、Python 3.9 或更新版本，以及支持 `codex plugin` 的 Codex CLI。构建器只使用 Python 标准库，按[固定版本](sources.lock.json)读取上游源文件。构建和注册不会调用模型或启动实验。

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git autoresearch-forge-v3
cd autoresearch-forge-v3
python3 build.py
python3 -m unittest discover -s tests -v
```

**从 v1 或 v2 升级**时请保留旧版目录和研究项目。若此前注册过同名本地市场，在新版本构建和测试通过后执行一次 `codex plugin marketplace remove autoresearch-forge`，解除与旧路径的绑定。首次安装跳过这一步。

在新版仓库根目录执行以下命令。可省略不需要的插件，避免从多个市场重复启用同名插件。保留生成的市场目录，注册后新开 Codex 会话。

```bash
codex plugin marketplace add "$PWD/build/marketplace"
codex plugin add orchestra-ai-research@autoresearch-forge
codex plugin add evoscientist@autoresearch-forge
codex plugin add researchstudio-idea@autoresearch-forge
codex plugin add agentic-scientist-v3@autoresearch-forge
codex plugin add aris@autoresearch-forge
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

**创建并调整项目**。`init` 在全新目录保存 `question.md`、[项目指引](WORKFLOW.md) `AGENTS.md`、`forge-plan.json`、`handoffs/` 和空白 `research-wiki/`。以下示例先生成架构研究计划，再替换构思技能并增加消融设计。可用 `--skip novelty` 跳过查新，适合只想先推演机制的场合。

```bash
python3 forge.py init ../architecture-study --question "新的循环架构需要学习哪些状态？" --through design
python3 forge.py replan ../architecture-study --use proposal=aris:formula-derivation \
  --add design=aris:ablation-planner
python3 forge.py step ../architecture-study design
python3 forge.py status ../architecture-study
python3 forge.py doctor ../architecture-study
```

- `--use` 替换该步的技能或加入新步骤，`--add` 追加技能。多个技能用逗号分隔，多个步骤分别传参。`--through` 包含指定的最后一步。使用 `replan --through results` 可从设计延长到结果，保留当前选项并补回后续模板默认值。指定 `--workflow` 会从所选模板重新开始。重新规划不会清理旧笔记，复用前需检查是否仍适用。
- `step` 输出供 Codex 使用的单步任务说明。`status` 只显示技能、文件是否存在和知识卡片数量。`doctor` 检查计划需要的本地文件、原生程序和源码版本，缺失或不匹配时返回非零。它不验证 Codex 启用状态、账号、模型服务或 GPU。`skills`、`plan`、`step` 和 `doctor` 支持 `--json`。
- 原生技能须在相应应用的授权会话或实验阶段使用。目录中的宿主入口仅标明访问方式。Forge 不会为某个内部技能启动整个实验，也不会自动同步私人历史。若缺少可选运行环境，可按下方说明安装，或用 `--use evidence=aris:research-lit` 调整此例。
- 在 `../architecture-study` 启动 `codex` 后，可以请它“按照 forge-plan.json，只做 design，给出配平训练预算和区分机制的消融，不启动训练”。项目默认通过 `.gitignore` 忽略全部内容，分享前请检查实际文件。

**旧项目迁移**。`status` 可直接查看 v2 项目。显式执行 `python3 forge.py replan 旧项目路径 --workflow auto` 时，原版项目指引会备份为 `AGENTS.v2.md`，再写入新版指引和计划。已有自定义指引会保留并停止迁移，可新建项目后按需合并。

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

[OceansStill](https://github.com/OceansStill) 维护独立的插件适配、构建和协作工具。引用 [Forge](CITATION.cff) 时，请同时引用实际使用的研究和软件。[BibTeX](references.bib) 包含集成项目、四篇论文和六项上游软件。再分发前请查看[改动声明](NOTICE.md)与[各组件许可](LICENSE.md)。

- [ARIS](https://arxiv.org/abs/2605.03042) · Yang, Li & Li
- [EvoScientist / EvoSkills](https://arxiv.org/abs/2603.08127v2) · Lyu et al.
- [The Agentic Scientist](https://arxiv.org/abs/2610.18933) · Lange et al.
- [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) · Orchestra Research
- [ResearchStudio-Idea](https://arxiv.org/abs/2607.04439) · Zhao et al.
