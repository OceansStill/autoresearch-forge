# AutoResearch Forge

**在 Codex 中构思研究问题、准备实验、复核证据。**

[English](README.md) · [集成项目引用](CITATION.cff) · [BibTeX](references.bib) · [作者与改动声明](NOTICE.md) · [许可说明](LICENSE.md)

AutoResearch Forge 将三个独立科研框架整理为一个可在本机构建的 Codex 插件市场。每个插件都能单独使用。你来决定什么时候从猜想进入实验、何时请另一个框架复核。

| 插件 | 适合交给它的工作 | 安装内容 |
| --- | --- | --- |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 找出竞争解释，追踪过去的研究经验 | 一个 Codex 入口，连接完整运行程序、WebUI 和 16 个原生 [EvoSkills](https://github.com/EvoScientist/EvoSkills) |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 构建任务、准备对照、预览实验和查看结果 | 三个 Codex 入口，连接 Sakana AI 的 `agsci` |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 文献核对、设计实验、审查证据和论文写作 | 88 个 Codex 技能，含模板、参考资料和辅助脚本 |

假设一个新优化器在训练初期领先，随后却落后了。可以请 EvoScientist 提出对后续曲线有不同预测的解释，用 v3 准备相同初始权重和训练数据的实验，加入只减小学习率的简单对照。最后请 ARIS 判断结果能支持哪些结论，哪些长期收益仍然未知。

以上分工由使用者安排。安装不会自动运行科研任务，也不会调用模型。

## 构建和注册

使用 Linux、Git、Python 3.9 或更新版本，以及支持 `codex plugin` 的 Codex CLI。在终端中运行以下命令，可按需省略某个插件的安装行。

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git
cd autoresearch-forge
python3 build.py
codex plugin marketplace add "$PWD/build/marketplace"
codex plugin add evoscientist@autoresearch-forge
codex plugin add agentic-scientist-v3@autoresearch-forge
codex plugin add aris@autoresearch-forge
codex plugin list --marketplace autoresearch-forge --json
python3 -m unittest discover -s tests -v
```

保留生成的 `build/marketplace` 目录。若其他插件市场已启用同名插件，避免重复启用。注册后打开新的 Codex 对话。构建器只读取[固定来源](sources.lock.json)的指定版本，不读取个人插件缓存、科研资料或对话历史。

## 安装运行环境

第一次使用实际程序时，还需要 [uv](https://docs.astral.sh/uv/)、Node.js 22、npm 和网络连接。两个 Python 3.12 运行环境分别安装。从仓库根目录执行以下命令。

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

- [EvoScientist 安装说明](adapters/evoscientist/INSTALL.md)介绍原生技能、WebUI 和模型登录。安装时会把缺少的技能添加到用户技能目录，并跳过常驻服务的启动。
- [v3 安装说明](adapters/agentic-scientist-v3/INSTALL.md)包含 Docker 镜像构建命令。`preview` 只预览配置。完整流程需要 Docker、镜像和模型后端。`native-check` 只检查研究、消融和事后分析三个阶段。
- [ARIS 辅助环境](adapters/aris/INSTALL.md)单独配置。外部评审、付费检索和算力服务需要相应权限。

默认安装根目录为 `~/.local/share/research-plugins`。需要隔离安装时，在安装和启动 Codex 前设置 `RESEARCH_PLUGIN_HOME`。真实运行前核对模型、数据范围、算力预算和生成的命令。请把密钥留在仓库外。

## 引用与贡献边界

[OceansStill](https://github.com/OceansStill) 维护插件适配、版本固定、构建与验证。三个科研框架的学术贡献属于原作者。引用集成项目时请同时引用实际使用的论文及软件，条目见 [references.bib](references.bib)。

- [ARIS，Yang、Li 和 Li](https://arxiv.org/abs/2605.03042)
- [EvoScientist 与 EvoSkills，Lyu 等](https://arxiv.org/abs/2603.08127v2)
- [The Agentic Scientist，Lange 等](https://arxiv.org/abs/2610.18933)

[改动声明](NOTICE.md)列出了来源版本、适配范围与第三方署名。各组件沿用相应的[许可条款](LICENSE.md)。
