# AutoResearch Forge

**v2.0.0 · 五个 Codex 科研插件，一个可选的本地研究知识库。**

[English](README.md) · [项目工作流](WORKFLOW.md) · [更新记录](CHANGELOG.md) · [引用 Forge](CITATION.cff) · [BibTeX](references.bib) · [作者与改动声明](NOTICE.md) · [许可说明](LICENSE.md)

假设一个新优化器在训练初期领先，随后却落后了。是更新规则本身有优势，还是学习率恰好适合最初几步？可以让 Codex 提出竞争解释，查找最接近的论文，设计能区分两种解释的实验，并把证据保留给下次研究。

## 按任务选择插件

| 插件 | Codex 技能数 | 适合的工作 |
| --- | ---: | --- |
| [Orchestra AI Research](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 98 | 重新定义问题、借鉴跨领域机制、准备训练与评测 |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 1 | 对照过去的证据提出竞争解释，连接原生程序、WebUI 和 16 个 [EvoSkills](https://github.com/EvoScientist/EvoSkills) |
| [ResearchStudio Idea](https://github.com/microsoft/ResearchStudio/tree/063f10088af49909e1a4a7ea8d29efe19633f34e/ResearchStudio-Idea) | 4 | 用 Idea Spark 深入发展一个方案，检索论文、核对重合度，按需评价方案 |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 3 | 准备实验任务、预览、执行已授权的实验、查看结果 |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 88 | 查新、审计实验、核对结论、维护 Research Wiki |

合计 **194 个 Codex 技能**。16 个原生 EvoSkills 在 EvoScientist 内使用，另行统计。每个插件都可以单独使用，也可以在新研究目录启用下面的协作流程。

## 构建和安装

使用 Linux、Git、Python 3.9 或更新版本，以及支持 `codex plugin` 的 Codex CLI。构建器只使用 Python 标准库，按[固定版本](sources.lock.json)读取上游源文件。构建和注册不会调用模型或启动实验。

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git autoresearch-forge-v2
cd autoresearch-forge-v2
python3 build.py
python3 -m unittest discover -s tests -v
```

**从 v1 升级**时请保留旧版目录和研究项目。若此前注册过同名本地市场，在新版本构建和测试通过后执行一次 `codex plugin marketplace remove autoresearch-forge`，解除与旧路径的绑定。首次安装跳过这一步。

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

以下可选命令会在新目录中创建问题文件 `question.md`、项目指引 `AGENTS.md`、交接目录 `handoffs/` 和空白 ARIS 知识库 `research-wiki/`。若问题涉及私人材料，可省略 `--question`，按提示输入，避免写入终端命令历史。

```bash
python3 forge.py init ../optimizer-study --question "为什么一个优化器在训练初期领先，随后却落后？"
python3 forge.py status ../optimizer-study
cd ../optimizer-study
codex
```

在 Codex 中可以这样说。

> 请用 Forge 从两个角度重新定义问题，深入发展一个机制，设计能把它和学习率效应区分开的实验。到实验设计为止，标明哪些内容还没有验证。

Codex 根据[项目指引](WORKFLOW.md)在 `handoffs/` 保存本次任务需要的记录。新项目在查新时会让 ARIS 按可用情况调用 ResearchStudio 的 Scoop Check 和 Paper Search。Idea Quality 只在需要时使用。文献重合分数或实验预览都不能证明方法有效。

五个插件通过本地文件交接。`forge.py` 负责初始化和查看记录，不会自行调用模型或同步私人会话。`status` 只报告文件是否存在和知识卡片数量。新项目的 Git 忽略规则默认覆盖目录中全部文件，分享前请检查实际内容。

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

执行 `python3 build.py --sources DIR`，目录内放置名为 `aris`、`agsci`、`orchestra` 和 `researchstudio` 的 Git 仓库。各仓库需包含指定提交。构建只读取提交中的文件，应用安装仍需要单独下载依赖。构建器会保留已有目录。另建一份可用 `--output PATH`，测试时设置 `FORGE_MARKETPLACE=PATH`，初始化时为 `forge.py init` 添加 `--marketplace PATH`。

## 引用和署名

[OceansStill](https://github.com/OceansStill) 维护独立的插件适配、构建和协作工具。引用 [Forge](CITATION.cff) 时，请同时引用实际使用的研究和软件。[BibTeX](references.bib) 包含集成项目、四篇论文和六项上游软件。再分发前请查看[改动声明](NOTICE.md)与[各组件许可](LICENSE.md)。

- [ARIS](https://arxiv.org/abs/2605.03042) · Yang, Li & Li
- [EvoScientist / EvoSkills](https://arxiv.org/abs/2603.08127v2) · Lyu et al.
- [The Agentic Scientist](https://arxiv.org/abs/2610.18933) · Lange et al.
- [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) · Orchestra Research
- [ResearchStudio-Idea](https://arxiv.org/abs/2607.04439) · Zhao et al.
