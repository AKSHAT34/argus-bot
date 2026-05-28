"""
Cognitive Layer for Argus AI Trading Bot.
"""
from . import integrator
from .memory_retriever import memory_retriever
from .context_builder import context_builder
from .reasoner import reasoner
from .working_memory import working_memory
from .evaluator import evaluator, install_evaluator
from .reflection import reflection_engine, install_reflection
from .strategy import strategy_tracker, install_strategy_tracker
from .integrator import CognitiveIntegrator, install_cognitive_layer

__all__ = [
    "integrator",  # module
    "memory_retriever",
    "context_builder",
    "reasoner",
    "working_memory",
    "evaluator",
    "reflection_engine",
    "strategy_tracker",
    "CognitiveIntegrator",
    "install_cognitive_layer",
    "install_evaluator",
    "install_reflection",
    "install_strategy_tracker",
]
