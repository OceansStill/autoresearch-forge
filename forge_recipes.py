"""Composable research plans. Selecting a plan never executes a skill."""

import re
import unicodedata


def step(goal, *skills):
    return {"skills": list(skills), "goal": goal}


def novelty(goal):
    # One comparison with shared sources. ARIS owns the final assessment.
    return step(
        goal,
        "aris:novelty-check",
        "researchstudio-idea:scoop-check",
        "researchstudio-idea:paper-search",
    )


def assessment(goal):
    return step(goal, "aris:experiment-audit", "aris:result-to-claim")


def archive(goal):
    return step(goal, "aris:research-wiki")


RECIPES = {
    "general": {
        "directions": step(
            "Challenge a hidden assumption and propose two explanations with different predictions.",
            "orchestra-ai-research:creative-thinking-for-research",
        ),
        "evidence": step(
            "Check relevant project memory against the original evidence. Say which prediction changed.",
            "evoskills:evo-memory",
        ),
        "proposal": step(
            "Develop one mechanism and describe an observation that would count against it.",
            "researchstudio-idea:idea-spark",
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
        "directions": step(
            "Identify what information the model must retain or transform. Map a mechanism from another domain to that need.",
            "orchestra-ai-research:creative-thinking-for-research",
        ),
        "evidence": step(
            "Compare published architectures with project observations. Separate effects of training from fixed-model probes.",
            "aris:research-lit",
            "evoskills:evo-memory",
        ),
        "proposal": step(
            "Derive the proposed computation and specify its trainable parameters. Predict when it should outperform a simpler block.",
            "aris:formula-derivation",
            "researchstudio-idea:idea-spark",
        ),
        "novelty": novelty(
            "Check whether existing blocks implement an equivalent operation under a different parameterization."
        ),
        "design": step(
            "Plan matched training runs from initialization, with comparable data and compute. Specify the ablation and where learning curves should diverge.",
            "aris:experiment-plan",
            "orchestra-ai-research:ml-training-recipes",
        ),
        "results": step(
            "For authorized training, record seeds, checkpoints, learning curves, validation metrics and actual compute for each variant.",
            "aris:run-experiment",
        ),
        "decision": assessment(
            "Test whether the architecture explains the gain after accounting for capacity and compute. Limit conclusions to the training horizon observed."
        ),
        "memory": archive(
            "Connect each architectural choice to the comparison that tested it."
        ),
    },
    "optimizer": {
        "directions": step(
            "Separate update direction, step size and optimizer state as competing explanations for the learning curve.",
            "orchestra-ai-research:brainstorming-research-ideas",
        ),
        "evidence": step(
            "Find evidence about schedules, warmup and state initialization. Flag which quantities prior trials actually measured.",
            "evoskills:paper-navigator",
            "evoskills:evo-memory",
        ),
        "proposal": step(
            "Derive the update rule and its limiting cases. Identify a trajectory that a rescaled baseline cannot reproduce.",
            "aris:formula-derivation",
        ),
        "novelty": novelty(
            "Compare the update equations and state variables with prior optimizers, including algebraically equivalent rules."
        ),
        "design": step(
            "Match initialization, batches and tuning budgets. Include a tuned baseline, an update-norm control and multiple training horizons.",
            "orchestra-ai-research:ml-training-recipes",
            "aris:experiment-plan",
        ),
        "results": step(
            "For authorized runs, track step norms, validation curves, stability, state memory and time per step.",
            "aris:run-experiment",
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
            "State the observed phenomenon and competing causal explanations before changing the model.",
            "orchestra-ai-research:brainstorming-research-ideas",
        ),
        "evidence": step(
            "Trace the observation to individual examples and existing measurements. Check for scoring or selection effects.",
            "aris:analyze-results",
        ),
        "proposal": step(
            "Describe the causal path and derive opposing predictions for removing and restoring a suspected signal.",
            "researchstudio-idea:idea-spark",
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
            "Record the surviving explanations and the observation that would separate them."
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
            "Propose the smallest change that addresses the bottleneck and predict an unaffected case.",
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


# Specific intents precede subject names. For example, a proof about an
# optimizer needs a proof checker, and a sweep over architectures needs a budget.
_CUES = (
    (
        "theory",
        "证明|定理|引理|反例|猜想|prove|disprove|proof|theorem|lemma|counterexample|conjecture",
    ),
    (
        "campaign",
        "自动实验|批量实验|并行实验|实验搜索|超参搜索|超参数搜索|参数扫描|"
        "campaign|sweep|hyperparameter search|parallel experiments|automated experiments",
    ),
    (
        "mechanism",
        "因果分析|因果干预|因果机制|机制分析|机制诊断|现象解释|激活干预|"
        "causal tracing|causal effect|causal mechanism|mechanistic|activation patching",
    ),
    (
        "improvement",
        "修复|调试|改进现有|优化现有|fix|debug|improve existing|improve the existing",
    ),
    (
        "optimizer",
        "优化器|优化算法|学习率|梯度更新|更新规则|optimizer|optimizers|optimiser|"
        "optimisers|learning rate|update rule|adamw|muon|sgd",
    ),
    (
        "architecture",
        "架构|模型结构|网络结构|新模型|新模块|architecture|architectures|model design|new block",
    ),
    ("theory", "理论|数学推导|theory|theoretical"),
    (
        "mechanism",
        "为什么|为何|机制|机理|现象|因果|why|explain|mechanism|phenomenon|causal",
    ),
    ("improvement", "改进|提升|调优|improve|improvement|optimize|optimise|regression"),
)


def select_recipe(question: str) -> tuple[str, list[str]]:
    """Return the first matching intent and its cues, with a generic fallback."""
    normalized = unicodedata.normalize("NFKC", question).casefold()
    text = re.sub(r"[\s_-]+", " ", normalized)

    def matches(term):
        if term.isascii():
            # ASCII word edges also recognize mixed text such as 设计AdamW替代方案.
            return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text)
        return term in text

    for recipe, terms in _CUES:
        hits = [term for term in terms.split("|") if matches(term)]
        if hits:
            return recipe, hits
    return "general", []
