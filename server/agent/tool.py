from __future__ import annotations

from abc import ABC, abstractmethod
from copy import deepcopy
from functools import lru_cache
from typing import ClassVar

from pydantic import BaseModel

from server.agent.enums import AgentIntent
from server.agent.schemas import AgentContext, AgentToolDefinition


@lru_cache(maxsize=128)
def _model_schema(model: type[BaseModel]) -> dict:
    # Tool schemas depend on immutable application model classes, not users.
    # The caller copies the cached schema before constructing a tool DTO.
    return model.model_json_schema()


class AgentTool(ABC):
    """Explicit tool contract. Registry never accepts raw callables."""

    name: ClassVar[str]
    description: ClassVar[str]
    input_model: ClassVar[type[BaseModel]]
    output_model: ClassVar[type[BaseModel]]
    read_only: ClassVar[bool] = True
    independent_read: ClassVar[bool] = False
    requires_confirmation: ClassVar[bool] = False
    allowed_intents: ClassVar[tuple[AgentIntent, ...]]
    provided_fact_domains: ClassVar[tuple[str, ...]] = ()

    @property
    def definition(self) -> AgentToolDefinition:
        return AgentToolDefinition(
            name=self.name,
            description=self.description,
            input_schema=deepcopy(_model_schema(self.input_model)),
            output_schema=deepcopy(_model_schema(self.output_model)),
            read_only=self.read_only,
            requires_confirmation=self.requires_confirmation,
            allowed_intents=list(self.allowed_intents),
            provided_fact_domains=list(self.provided_fact_domains),
        )

    @abstractmethod
    def execute(self, arguments: BaseModel, context: AgentContext) -> BaseModel | dict:
        """Execute a bounded operation and return data matching ``output_model``."""

