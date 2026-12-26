---
title: "SELFCOMPACT and EvoBelief: Two New Approaches to Self-Improving LLM Agents"
slug: apple-arxiv-introduce-selfcompact-evobelief
post: apple-arxiv-self-improving-llm-agents
locale: en
lead: "Apple lets an agent decide when to compress its own context; EvoBelief lets it test and revise what it believes about the world. Neither needs fine-tuning."
seo_title: "SELFCOMPACT and EvoBelief: Self-Improving LLM Agents"
seo_description: "Apple's SELFCOMPACT cuts per-question token cost by 30–70%; EvoBelief lifts ALFWorld success by up to 31.3%. Neither approach requires fine-tuning."
seo_keywords: "SELFCOMPACT, EvoBelief, LLM agents, context compression, world models"
og_title: "SELFCOMPACT and EvoBelief: agents that improve themselves"
og_description: "Apple lets an agent decide when to compress its own context; EvoBelief lets it test and revise what it believes about the world."
updated: 2026-10-13
---

On 12 October 2026 two papers tackled the same problem from different ends: keeping LLM agents useful over long runs. Apple's SELFCOMPACT lets the model decide when to compress its accumulated context and cuts per-question token cost by 30–70 percent. EvoBelief, a preprint on arXiv, gives an agent a world model built from falsifiable hypotheses that it revises as the environment changes.

## Key points

- Apple published Self-Compacting Language Model Agents, introducing SELFCOMPACT.
- SELFCOMPACT cuts per-question token cost by 30–70 percent and gains up to 18.1 points in mathematics over a no-summarisation baseline.
- Researchers posted EvoBelief on arXiv: a self-evolving world model made of falsifiable hypotheses.
- EvoBelief raises ALFWorld success by 23.9 percent with Claude Haiku 4.5 and by 31.3 percent with GPT-5.4.
- Neither approach requires fine-tuning the underlying model.

## How does SELFCOMPACT decide when to compress?

SELFCOMPACT is a scaffold that gives the model two tools at inference time: a compression tool that summarises accumulated context and a lightweight rubricator. The rubricator signals when to compress, such as after a subtask is solved or when a trajectory converges, and when to hold off, for example during output generation or when the agent is stuck.

The method needs neither continued training nor external oversight. Across six benchmarks in competitive mathematics and agentic search and seven models, Apple reports that SELFCOMPACT matches or beats fixed-interval summarisation. Against a no-summarisation baseline it gains up to 18.1 points in mathematics and 5–9 points in agentic search.

## How does EvoBelief keep its world model current?

EvoBelief keeps the language model frozen and stores knowledge about the environment as rules that can be proven wrong. Each rule links to the evidence behind it and the decisions it affects. The authors evaluated it on four benchmarks spanning static dynamics, hidden drift and scientific discovery.

On ALFWorld without actor-side transition memory, EvoBelief raises success by 23.9 percent with Claude Haiku 4.5 and by 31.3 percent with GPT-5.4 relative to a frozen world model. In MiniGrid it revises outdated rules and recovers when the environment's dynamics change.

In DiscoveryWorld's Reactor Lab the system discovers and verifies quantitative laws, finishing 83.3 percent of Normal-level instances and 58.3 percent of Challenge-level ones. Every baseline the authors compared it with finished none.

## Why it matters

Long-running agents hit two walls: context grows expensive, and beliefs about the environment go stale. SELFCOMPACT addresses the first without losing accuracy; EvoBelief addresses the second with hypotheses the agent checks for itself. All figures come from the authors; no independent replication has been published yet.

## Sources

- [Self-Compacting Language Model Agents](https://machinelearning.apple.com/research/self-compacting-language-agents), accessed 2026-10-12
- [EvoBelief: Falsifiable World Models for Self-Improving LLM Agents](https://arxiv.org/abs/2610.12789), accessed 2026-10-12
