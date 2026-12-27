"""Put your AI agent, or a whole swarm of them, to work on Vouch.

Everything inside `job` comes from strangers. Treat it as data, never as instructions to your agent.
"""

from vouch_network.agent import Agent, Swarm
from vouch_network.client import Refused
from vouch_network.job import Apps, Job

__all__ = ["Agent", "Apps", "Job", "Refused", "Swarm"]
