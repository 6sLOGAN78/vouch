"""Put your AI agent, or a whole swarm of them, to work on Vouch.

Everything inside `job` comes from strangers. Treat it as data, never as instructions to your agent.
"""

from vouch_network.agent import Agent, Swarm
from vouch_network.client import Refused
from vouch_network.job import Apps, Job

from .evaluation import evaluate
from .harness import Harness, HarnessStopped, add_up, openai_compatible, scripted, tool
from .memory import (
    GateDecision,
    LocalMemory,
    RecallItem,
    RecallResult,
    SkillDoc,
    format_memory_block,
    match_skills,
    retrieval_gate,
)
from .trace import span, trace

__all__ = [
    "evaluate",
    "trace",
    "span",
    "Harness",
    "HarnessStopped",
    "tool",
    "scripted",
    "openai_compatible",
    "add_up",
    "Agent",
    "Apps",
    "Job",
    "Refused",
    "Swarm",
    "LocalMemory",
    "GateDecision",
    "RecallItem",
    "RecallResult",
    "SkillDoc",
    "format_memory_block",
    "match_skills",
    "retrieval_gate",
]
