"""Composable research plans. Selecting a plan never executes a skill."""

import re
import unicodedata
from typing import NamedTuple, Optional


def step(goal, *skills):
    return {"skills": list(skills), "goal": goal}


def discovery(goal, technique="creative-thinking-for-research"):
    return step(
        goal
        + " Compare a cross-field explanation with a rival. Check the project Wiki and, for LLMs, Atlas leads. "
        "Name the result that neither account explains. Fix a consequential question and a distinguishing observation before proposing solutions. "
        "For ideation alone stop at unverified leads.",
        f"orchestra-ai-research:{technique}",
        "evoskills:research-ideation",
    )


def mechanism_proposal(goal):
    return step(
        goal
        + " For original methods use spark prepare with the fixed scientific problem. "
        "Run Idea Spark independently per premise, then derive where predictions differ. "
        "Trace each new object, producer, consumer, removal and simplest rival. "
        "Give an input or regime where their operations differ, even if neither improves a metric yet. "
        "Link native evidence and search gaps. Preserve FAILED VALIDATION or do_not_generate outcomes.",
        "researchstudio-idea:idea-spark",
        "aris:formula-derivation",
    )


def novelty(goal):
    # One comparison with shared sources. ARIS owns the final assessment.
    return step(
        goal
        + " Reuse searches for the same mechanism version and focus on remaining gaps.",
        "aris:novelty-check",
        "researchstudio-idea:scoop-check",
        "researchstudio-idea:paper-search",
    )


def training(goal):
    return step(
        goal
        + " Link the training study and run report or the imported v3 task snapshot "
        "and receipts. Check actual exposure, compute and tuning against the design. "
        "Leave longer training unresolved when the predicted divergence was out of reach.",
        "aris:run-experiment",
    )


def assessment(goal):
    return step(
        goal
        + " Link the original claim, run IDs and EXPERIMENT_AUDIT.json where available. "
        "Flag missing or mismatched evidence. For multiple trials, use only the "
        "Orchestra outer loop to explain patterns and conflicts and revise the next "
        "prediction. Return the assessment without launching follow-ups or archiving.",
        "aris:experiment-audit",
        "aris:result-to-claim",
        "orchestra-ai-research:autoresearch",
    )


def archive(goal):
    return step(
        goal + " Record the evidence, its scope and how it changes the next prediction "
        "or comparison. Keep native memory exports explicit.",
        "aris:research-wiki",
    )


RECIPES = {
    "general": {
        "directions": discovery(
            "Challenge a hidden assumption behind an important unresolved question."
        ),
        "evidence": step(
            "Check relevant project memory against the original evidence. Say which prediction changed.",
            "evoskills:evo-memory",
        ),
        "proposal": mechanism_proposal(
            "Develop a concrete mechanism and describe an observation that would count against it."
        ),
        "novelty": novelty(
            "Compare the proposed contribution with the closest published methods. Report search gaps."
        ),
        "design": step(
            "Specify a matched baseline, held-out metric, budget and discriminating comparison. Stop before evaluation unless authorized.",
            "agentic-scientist-v3:setup-task",
        ),
        "results": step(
            "Verify task validation and authorization before launch. Record the actual task, outputs, failures and costs.",
            "agentic-scientist-v3:run-campaign",
        ),
        "decision": assessment(
            "Compare the outcome with the original prediction. Identify what the evidence leaves open."
        ),
        "memory": archive(
            "Link the question, proposal and evidence to the next decision."
        ),
    },
    "architecture": {
        "directions": discovery(
            "Identify what information the model must learn, retain or transform."
        ),
        "evidence": step(
            "Compare published architectures with project observations. Separate effects of training from fixed-model probes.",
            "aris:research-lit",
            "evoskills:evo-memory",
        ),
        "proposal": mechanism_proposal(
            "Derive the proposed computation and specify its trainable parameters. Predict when it should outperform a simpler block."
        ),
        "novelty": novelty(
            "Check whether existing blocks implement an equivalent operation under a different parameterization."
        ),
        "design": step(
            "Plan matched training runs from initialization, with comparable data and compute. Specify the ablation and where learning curves should diverge.",
            "aris:experiment-plan",
            "orchestra-ai-research:ml-training-recipes",
        ),
        "results": training(
            "For authorized training, record seeds, checkpoints, learning curves and validation metrics for each variant."
        ),
        "decision": assessment(
            "Test whether the architecture explains the gain after accounting for capacity and compute. Limit conclusions to the training horizon observed."
        ),
        "memory": archive(
            "Connect each architectural choice to the comparison that tested it."
        ),
    },
    "optimizer": {
        "directions": discovery(
            "Separate update direction, step size and optimizer state as competing explanations for the learning curve.",
            "brainstorming-research-ideas",
        ),
        "evidence": step(
            "Find evidence about schedules, warmup and state initialization. Flag which quantities prior trials actually measured.",
            "evoskills:paper-navigator",
            "evoskills:evo-memory",
        ),
        "proposal": mechanism_proposal(
            "Derive the update rule and its limiting cases. Identify a trajectory that a rescaled baseline cannot reproduce."
        ),
        "novelty": novelty(
            "Compare the update equations and state variables with prior optimizers, including algebraically equivalent rules."
        ),
        "design": step(
            "Match initialization, batches and tuning budgets. Include a tuned baseline, an update-norm control and multiple training horizons.",
            "orchestra-ai-research:ml-training-recipes",
            "aris:experiment-plan",
        ),
        "results": training(
            "For authorized runs, track step norms, validation curves, stability, state memory and time per step."
        ),
        "decision": assessment(
            "Determine whether the advantage survives matching the effective step size. Report sensitivity to schedules and run length."
        ),
        "memory": archive(
            "Save the schedule, training regime and controls that altered the comparison."
        ),
    },
    "mechanism": {
        "directions": step(
            "Compare observations with local Wiki and Atlas sources. Find a mismatch in scope and a competing explanation from another field. Fix a discriminating question before any solution.",
            "forge-atlas:phenomena-search",
            "orchestra-ai-research:creative-thinking-for-research",
        ),
        "evidence": step(
            "Compare competing explanations with original papers, measurement sites and individual examples. Check scoring or selection effects before fixing the problem.",
            "forge-atlas:phenomena-connect",
            "evoskills:research-ideation",
            "aris:analyze-results",
        ),
        "proposal": step(
            "Derive opposing predictions for a matched intervention. For diagnosis alone skip Idea Spark. Only for an original method, use spark prepare to explore distinct premises independently before synthesis and ARIS novelty review.",
            "forge-atlas:phenomena-to-mechanism",
            "researchstudio-idea:idea-spark",
            "aris:formula-derivation",
        ),
        "novelty": novelty(
            "Identify prior experiments on the same causal path and compare intervention sites and controls."
        ),
        "design": step(
            "Plan a paired intervention with a matched perturbation, a positive control and a restoration test.",
            "aris:experiment-plan",
            "orchestra-ai-research:pyvene-interventions",
        ),
        "results": step(
            "For authorized probes, record per-example changes for intervention, control and restoration.",
            "aris:run-experiment",
        ),
        "decision": assessment(
            "Distinguish evidence for a causal contribution from generic sensitivity to perturbation. State the scope of the probe."
        ),
        "memory": archive(
            "Record the surviving explanations, any new observations and a test that separates them. Keep possible method transfers local and leave the Atlas unchanged."
        ),
    },
    "theory": {
        "directions": step(
            "Specify the conjecture, quantifiers, limiting cases and a candidate counterexample.",
            "orchestra-ai-research:creative-thinking-for-research",
        ),
        "evidence": step(
            "Find the closest theorems and record the assumptions each proof requires.",
            "evoskills:paper-navigator",
        ),
        "proposal": step(
            "Derive the key lemma and write the argument in LaTeX. Mark every unproved step or give a counterexample.",
            "aris:formula-derivation",
            "aris:proof-writer",
        ),
        "novelty": novelty(
            "Check whether an existing theorem implies the claim after translating notation and assumptions."
        ),
        "decision": step(
            "Independently check the argument and boundary cases. Distinguish proved, refuted and unresolved statements.",
            "aris:proof-checker",
        ),
        "memory": archive(
            "Link the precise statement and assumptions to the proof, gap or counterexample."
        ),
    },
    "improvement": {
        "evidence": step(
            "Compare failing and successful cases against the last working baseline. Identify a reproducible bottleneck.",
            "evoskills:experiment-craft",
        ),
        "proposal": step(
            "Address the cause of the bottleneck and predict an unaffected case. Reconsider assumptions shared by failed fixes.",
            "aris:research-refine",
        ),
        "novelty": novelty(
            "Check what prior fixes already address and identify the remaining difference."
        ),
        "design": step(
            "Compare the original, the proposed change and a simpler fix on the same data. Include a regression check.",
            "aris:experiment-plan",
        ),
        "results": step(
            "For authorized comparisons, preserve the baseline and record the patch, original metric, regressions and added cost.",
            "aris:run-experiment",
        ),
        "decision": assessment(
            "Check whether the change corrects the targeted failure without unacceptable regressions on other cases."
        ),
        "memory": archive(
            "Link the failure, patch and regression evidence for future debugging."
        ),
    },
    "campaign": {
        "design": step(
            "Define the benchmark, search space, budget, stopping conditions and isolated final evaluation. Defer validation until authorized.",
            "agentic-scientist-v3:setup-task",
        ),
        "results": step(
            "Verify task validation and authorization before launch. Track candidate provenance, failures, resource use and the selected configuration.",
            "agentic-scientist-v3:run-campaign",
        ),
        "decision": assessment(
            "Separate search scores from the independent final comparison. Flag any reuse of held-out data."
        ),
        "memory": archive(
            "Preserve the search history, failed branches and selection rule alongside the final result."
        ),
    },
}


# Treat the requested operation, the object to be invented and incidental tools
# separately. An optimizer used to train a new architecture is often background.
_CUES = (
    ("theory", "证明|定理|引理|猜想|prove|disprove|proof|theorem|lemma|conjecture"),
    (
        "campaign",
        "自动实验|批量实验|并行实验|实验搜索|超参搜索|超参数搜索|参数扫描|"
        "campaign|sweep|hyperparameter search|parallel experiments|automated experiments",
    ),
    (
        "mechanism",
        "因果分析|因果干预|因果机制|因果追踪|机制分析|诊断|现象解释|激活干预|"
        "diagnose|causal tracing|causal effect|causal mechanism|mechanistic|activation patching|"
        "causal analysis|causal diagnosis|causal intervention|causal interventions|mechanism analysis",
    ),
    (
        "improvement",
        "修复|调试|改进现有|优化现有|fix|debug|improve existing|improve the existing",
    ),
    (
        "optimizer",
        "新优化器|新的优化器|新优化算法|new optimizer|novel optimizer|new optimiser",
    ),
    # An update can be a forward operation. Treat a bare update rule as an
    # optimizer cue only after checking what the rule actually updates.
    (
        "optimizer",
        re.compile(
            r"(?:优化器|adamw|sgd|muon)\s*的?\s*状态|(?:动量|一阶矩|二阶矩)状态的?更新|"
            r"\b(?:momentum|first moment|second moment) state updates?\b|(?:参数|权重|梯度)的?更新|更新(?:模型的?)?(?:参数|权重)|"
            r"\b(?:(?:optimi[sz]er|adamw|sgd|muon)(?:['’]s)? state|(?:parameter|weight|gradient) updates?|"
            r"updat(?:e|es|ing) (?:the |its )?(?:model )?(?:parameters|weights))\b"
        ),
    ),
    (
        "architecture",
        re.compile(
            r"前向计算(?:单元|模块|层|块)|\bforward (?:computation|pass) (?:of|in|for) (?:the |a )?(?:recurrent )?(?:block|unit|cell)\b|"
            r"状态的?更新|更新(?:隐|隐藏|前向|内部)?状态|状态转移规则|"
            r"(?:隐|隐藏|前向|内部)状态(?:转移|(?=[^.;!?。]*更新规则))|"
            r"\b(?:state updates?|hidden state transitions?|"
            r"(?:hidden|latent|recurrent) states?(?=[^.;!?]*\bupdate rules?\b)|"
            r"updat(?:e|es|ing) (?:rules? for )?(?:the |its )?(?:hidden|latent|recurrent) states?)\b"
        ),
    ),
    ("optimizer", "更新规则|update rule|update rules"),
    (
        "architecture",
        "新架构|新的架构|架构创新|新模型|新模块|新学习机制|新的学习机制|"
        "可训练机制|可训练的机制|新训练机制|新的训练机制|循环单元|循环计算单元|"
        "new architecture|novel architecture|recurrent cell|recurrent unit|recurrent computation unit|"
        "new block|trainable mechanism|new learning mechanism|new training mechanism",
    ),
    ("theory", "反例|counterexample"),
    ("optimizer", "优化器|优化算法|optimizer|optimizers|optimiser|optimisers"),
    ("architecture", "架构|模型结构|网络结构|architecture|architectures|model design"),
    ("optimizer", "学习率|learning rate|adamw|muon|sgd"),
    ("theory", "理论|数学推导|theory|theoretical"),
    (
        "mechanism",
        "为什么|为何|解释|诊断|机制|机理|现象|因果|why|explain|mechanism|phenomenon|phenomena|causal|"
        "循环次数增加|增加循环次数|多跑几轮|latent orbits|latent overthinking|cyclic fixed points",
    ),
    ("improvement", "改进|提升|调优|improve|improvement|optimize|optimise|regression"),
)

# Mask excluded work within a clause. Keep the positive request after a pivot.
_NEGATION = re.compile(
    r"(?:不是|而非|不要|无需|不必|不用|避免|不想|别做|禁止|跳过|省略|不(?:设计|构造|提出|做|进行|需要|运行|启动|改变|调整|训练)|"
    r"(?<![a-z0-9])(?:not(?! only)|no|without|avoid|skip|omit|don't|don’t|instead of)(?![a-z0-9]))"
    r".*?(?=[,.;:!?、。；]|而是|但|只|仅|的情况下|\b(?:but|instead|just|only)\b|$)"
)
# Remove only the background phrase when deciding between competing targets.
# A separate request for an intervention should still count as a diagnosis.
_BACKGROUND = {
    "optimizer": re.compile(
        r"(?:采用|使用|沿用|固定|基于|用)(?:现有的?|已有的?|新的?|固定的?)?"
        r"\s*(?:adamw|sgd|muon|优化器|学习率)|"
        r"\b(?:with|using|under|given) (?:(?:a|an|the|new|fixed|existing) )*"
        r"(?:adamw|sgd|muon|optimi[sz]ers?|learning rate)\b"
    ),
    "architecture": re.compile(
        r"(?:保持|沿用|基于|针对|为|在)(?:已有的?|现有的?|新的?|固定的?)?(?:架构|模型结构)|"
        r"\b(?:for|on|given) (?:(?:a|an|the|new|fixed|existing) )*architecture\b"
    ),
    "mechanism": re.compile(
        r"(?:基于|根据|依据|结合|借鉴|从|利用)(?:已有的?|现有的?|上述|先前的?)?"
        r"(?:模型的?)?(?:机制分析|机制诊断|因果分析|因果机制|因果干预的?(?:结果|证据|结论|发现))|"
        r"(?:机制分析|因果分析)(?:作为|为)(?:背景|依据|基础|起点)|"
        r"\b(?:based on|drawing on|informed by|using|from) "
        r"(?:(?:a|an|the|prior|previous|existing|our) )*"
        r"(?:(?:findings|results|evidence) (?:from|of) (?:the )?)?"
        r"(?:(?:mechanistic|mechanism|causal) (?:analysis|insights?|evidence|study|findings|interventions?)|causal tracing)\b"
    ),
}
_DIRECTIONS_ONLY = re.compile(
    r"(?:到|至)(?:选题|研究方向|提出问题)为止|方向(?:即可|就好|就行)|"
    r"\bstop (?:after|at) (?:the )?(?:research questions|brainstorming|ideation)\b|"
    r"(?:只|仅)(?:要|需|做|给我|给出|给|找|提出|探索)?"
    r"\s*(?:几个|一些|若干|[一二两三四五六七八九十\d]+\s*[个条项种])?\s*(?:全?新的?)?"
    r"(?:灵感|选题|开放探索|方向|找问题|探索方向|提出问题|研究方向|研究问题|构思方向|科学问题)|"
    r"\b(?:(?:just|only) (?:(?:give|suggest|propose|provide)(?: me)? )?"
    r"(?:(?:a few|one|two|three|four|five|some|\d+) )?(?:(?:new|fresh|novel) )?"
    r"(?:brainstorm|ideas|(?:research )?directions|research questions|open exploration)|"
    r"(?:brainstorming|ideas|ideation|discovery|research questions|directions) only)\b"
)
_FRAMING = (
    (
        "wish",
        re.compile(
            r"(?:只|仅)(?:做|要|需|帮我|给我)?(?:许愿|(?:明确|构造|设定|构建|定义|澄清)(?:一下)?(?:科研|研究)?目标)|"
            r"\b(?:(?:just|only) (?:wish|(?:define|clarify|set) (?:the |a |an )?(?:research )?(?:goal|objective)s?)|"
            r"(?:wish|goal setting) only)\b"
        ),
    ),
    (
        "reframe",
        re.compile(
            r"(?:只|仅)(?:做|要|需|帮我)?(?:重述|重构|重新表述|澄清|细化|明确|聚焦|提炼)(?:一下)?(?:研究|科学)?问题|"
            r"\b(?:(?:just|only) (?:reframe|sharpen|clarify the question)|(?:reframe|reframing|sharpen) only)\b"
        ),
    ),
)


def framing_request(question):
    active = _active_text(question)[1]
    return next((key for key, pattern in _FRAMING if pattern.search(active)), None)


_DERIVE_ONLY = re.compile(
    r"(?:停在|止于)(?:公式|数学)?推导|推导为止|\bstop (?:after|at) (?:the )?derivation\b|"
    r"(?:只|仅)(?:要|需|做)?(?:数学|公式)?推导|"
    r"\b(?:(?:just|only) derive|(?:formula|derivation) only)\b"
)
_PROPOSAL_ONLY = re.compile(
    r"(?:只|仅)(?:提出|(?:写|要|需|做|给出|起草)?(?:一份)?(?:研究)?提案)|"
    r"(?:写|给出|起草)(?:一份)?(?:研究)?提案(?:即可|就好|就行)|提案为止|"
    r"\b(?:(?:just|only) (?:propose|(?:write |draft )?(?:a |the )?(?:research )?proposal)|"
    r"proposal only|stop at (?:the )?proposal)\b"
)
_EXCLUDE_ZH = (
    r"(?:不(?:要|用|必|需要)?|别|无需|避免|禁止|跳过|省略|免去)(?:做|进行|执行|安排)?"
)
_EXCLUDE_EN = (
    r"\b(?:no|not|without|don't|don’t|skip|avoid|omit) "
    r"(?:(?:do|doing|run|running|use|using) )?(?:any |a )?"
)
_DESIGN_ONLY = re.compile(
    r"(?:先)?(?:停在|止于)(?:实验|训练)?设计|(?:只|仅)(?:写|给出|需要|做|要)[^,.;!?。；]{1,32}的(?:实验|训练)(?:设计|方案)|"
    r"\bstop (?:after|at) (?:the )?(?:experiment(?:al)? )?(?:design|plan|planning)\b|"
    r"(?:只|仅)(?:要|需|做|写|给出)?(?:实验|训练|架构)?(?:设计|方案)|(?:设计|方案)为止|"
    rf"{_EXCLUDE_ZH}(?:实际|启动|运行|跑)?(?:运行|训练|实验|开跑)|"
    r"\b(?:(?:just|only) (?:write |draft )?(?:a |the )?(?:experiment )?(?:design|plan)|"
    r"(?:design|plan|planning) only)\b|"
    rf"{_EXCLUDE_EN}(?:run|running|train|training|execution|experiments?)\b"
)
_NO_NOVELTY = re.compile(
    rf"{_EXCLUDE_ZH}(?:论文|文献)?查新|"
    rf"{_EXCLUDE_EN}(?:check(?:ing)? (?:for )?novelty|novelty(?: checks?)?)\b"
)
_NO_RETRIEVAL = re.compile(
    rf"{_EXCLUDE_ZH}(?:任何)?(?:外部|在线|文献|论文)?(?:检索|搜索|联网|查论文|查文献)|"
    rf"{_EXCLUDE_EN}(?:(?:external|online|literature|web|paper) )?"
    r"(?:retrieval|search(?:es|ing)?|brows(?:e|ing)|internet access)\b"
)


def focused_request(question):
    """Keep explicit single-task requests out of the original-method workflow."""
    _, text = _active_text(question)
    if re.search(
        r"(?:只|仅)(?:做|需|要|进行|帮我)?(?:创新性核查|查新|查重)|"
        r"\b(?:(?:only|just) (?:check (?:for )?novelty|(?:a )?novelty check)|novelty check only)\b",
        text,
    ):
        return "novelty"
    if re.search(
        r"(?:只|仅)(?:需|要|帮我)?(?:筛选?|排序|比较)(?:已有|现有)|"
        r"\b(?:only|just) (?:screen|rank|compare) (?:the )?(?:existing|supplied) (?:ideas|proposals)\b",
        text,
    ):
        return "decision"
    if re.search(
        r"(?:只|仅)(?:需|要|做)?(?:解释|诊断|机制分析)|\b(?:only explain|only diagnose|diagnosis only)\b",
        text,
    ):
        return "proposal"
    return None


_METHOD = re.compile(
    r"原创|(?:设计|构造|推导|提出|构思|开发|发明).{0,20}(?:方法|架构|单元|机制|优化器|规则|状态更新)|"
    r"\b(?:invent|propose|develop|(?:re)?design|derive|construct)\b.{0,48}\b(?:method|architecture|optimi[sz]er|mechanism|rule|block|cell|state update|forward computation)\b"
)


def scope_discovery(recipe, question, workflow):
    """Use the Atlas for LLM problems. A diagnostic request can end with an explanation."""
    _, text = _active_text(question)
    directions = recipe.get("directions", {}).get("skills", [])
    if (
        workflow in {"general", "architecture", "optimizer"}
        and "evoskills:research-ideation" in directions
        and re.search(
            r"语言模型|大模型|循环模型|循环变压器|(?<![a-z])(?:llms?|language models?|looped transformers?|latent overthinking|latent orbits)(?![a-z])",
            text,
        )
    ):
        directions.append("forge-atlas:phenomena-search")
        recipe["evidence"]["skills"].append("forge-atlas:phenomena-connect")
    proposal = recipe.get("proposal", {})
    if (
        workflow in {"general", "mechanism", "architecture", "optimizer"}
        and "researchstudio-idea:idea-spark" in proposal.get("skills", [])
        and re.search(
            r"诊断|解释|为什么|为何|机理分析|机制分析|因果分析|\b(?:why|explain|diagnos\w*|mechanism analysis|causal analysis)\b",
            text,
        )
        and not _METHOD.search(text)
    ):
        proposal["skills"].remove("researchstudio-idea:idea-spark")
        proposal["goal"] = (
            "Derive competing explanations and a matched intervention. Preserve open questions without proposing a new method."
        )


# A completed activity supplies context. Only drop a whole past-tense clause
# from routing, so "design an intervention to test a new block" stays active.
_FINISHED = re.compile(
    r"已经?(?:完成|做完|做过|跑完|结束)|(?:完成|做完|跑完|结束)了|"
    r"\b(?:we|i|our team) (?:have |had )?(?:already )?(?:finished|completed|ran)\b|"
    r"\b(?:is|was|are|were|has been|have been) (?:already )?(?:complete|completed|done|finished)\b"
)
_REQUEST = re.compile(
    r"请|现在|下一步|还没|尚未|是否|了吗|之后再|后再|希望|接着|需要|解释|为什么|为何|"
    r"\b(?:please|now|next|then|after|once|if|whether|not|when|would|can|why|how|explain|diagnose)\b"
)
_HISTORY = re.compile(
    r"^\s*\(?\s*(?:(?:我们)?(?:之前|此前|前期|先前|以往|上轮|过去|早期|上次|之前的研究)"
    r"[^,。;!?]{0,55}?(?:发现|显示|提示|表明|观察到|工作是|结果是|采用了|做了|验证了)|"
    r"(?:(?:our|the) )?(?:previous|prior|earlier|past|last|preliminary)\b"
    r".{0,95}?\b(?:was|were|found|showed|revealed|observed|indicated|suggested|used)\b)"
)


def _current_task(text):
    clauses = re.split(r"([,.;:!?。；])", text)
    for i in range(0, len(clauses), 2):
        part = clauses[i]
        if (_FINISHED.search(part) or _HISTORY.search(part)) and not (
            _REQUEST.search(part)
            or _NEGATION.search(part)
            or (_HISTORY.search(part) and _METHOD.search(part))
        ):
            clauses[i] = " "
    rest = "".join(clauses)
    # Preserve single-statement prompts and the original question on disk.
    return rest if re.search(r"\w", rest) else text


def _normalized(question):
    return re.sub(r"[\s_-]+", " ", unicodedata.normalize("NFKC", question).casefold())


def _active_text(question):
    text = _current_task(_normalized(question))
    text = re.sub(r"(?:不仅|不只|不光|不单)是?|\bnot only\b", " ", text)
    text = re.sub(r"(?:只|仅)(?:想要?|需要|希望|打算)", "仅", text)
    text = re.sub(r"\b(only|just) (?:need|want)(?: to)? ", r"\1 ", text)
    return text, _NEGATION.sub(" ", text)


def _candidates(active):
    def matches(term):
        if term.isascii():
            # ASCII word edges also recognize mixed text such as 设计AdamW替代方案.
            return re.search(
                r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", active
            )
        return term in active

    candidates = {}
    for name, terms in _CUES:
        if isinstance(terms, re.Pattern):
            hits = terms.findall(active)
        else:
            hits = [term for term in terms.split("|") if matches(term)]
        if hits:
            candidates.setdefault(name, []).extend(hits)

    return candidates


class Request(NamedTuple):
    workflow: str
    matched: list[str]
    alternatives: list[str]
    limit: Optional[str]
    background: list[str]
    derive_only: bool
    no_novelty: bool
    no_retrieval: bool


def plan_request(question: str) -> Request:
    """Infer a target and independent scope constraints for a new preset."""
    text, active = _active_text(question)
    candidates = _candidates(active)
    workflow = next(iter(candidates), "general")
    full = _normalized(question)
    past = _candidates(_NEGATION.sub(" ", full)) if _current_task(full) != full else {}
    background = [name for name in past if name not in candidates]
    if workflow in _BACKGROUND and len(_BACKGROUND.keys() & candidates.keys()) > 1:
        focus = active
        for pattern in _BACKGROUND.values():
            focus = pattern.sub(" ", focus)
        if focus != active:
            targets = [name for name in _candidates(focus) if name in _BACKGROUND]
            if targets:
                workflow = targets[0]
                background += [
                    k for k in candidates if k in _BACKGROUND and k not in targets
                ]

    # A state transition can be the observation to explain, not a requested design.
    if (
        workflow == "architecture"
        and "mechanism" in candidates
        and re.search(r"解释|为什么|为何|\b(?:explain|why)\b", active)
        and not _METHOD.search(active)
    ):
        workflow = "mechanism"

    # Share one negation across a list such as "no novelty check or training".
    text = _NEGATION.sub(lambda m: m.group().replace(" or ", " no "), text)
    limit = None
    derive_only = bool(_DERIVE_ONLY.search(active))
    if _DIRECTIONS_ONLY.search(active) or framing_request(question):
        limit = "directions"
    elif derive_only or _PROPOSAL_ONLY.search(active):
        limit = "proposal"
    elif _DESIGN_ONLY.search(text):
        limit = "design"
    if limit in ("proposal", "directions") and limit not in RECIPES[workflow]:
        # A request for directions can mention an experiment campaign, but a
        # campaign template starts at design and would drop the requested scope.
        workflow = "general"
    matched = candidates.pop(workflow, [])
    return Request(
        workflow,
        matched,
        list(candidates),
        limit,
        background,
        derive_only,
        bool(_NO_NOVELTY.search(text)),
        bool(_NO_RETRIEVAL.search(text)),
    )


def infer_intent(question: str):
    """Keep the public workflow hint, matched terms, alternatives and limit."""
    request = plan_request(question)
    return request.workflow, request.matched, request.alternatives, request.limit


def select_recipe(question: str) -> tuple[str, list[str]]:
    """Keep the v3.0 public pair for callers that only need the template."""
    workflow, matched, _, _ = infer_intent(question)
    return workflow, matched
