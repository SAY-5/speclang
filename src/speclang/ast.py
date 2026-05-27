"""Typed AST nodes for SpecLang programs."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TypeRef(StrEnum):
    STRING = "string"
    NUMBER = "number"
    BOOL = "bool"
    LIST = "list"
    DICT = "dict"
    UNKNOWN = "unknown"


class _Node(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    line: int = 0
    column: int = 0


class TypeField(_Node):
    name: str
    type: TypeRef


class StringValue(_Node):
    kind: Literal["string"] = "string"
    value: str


class NumberValue(_Node):
    kind: Literal["number"] = "number"
    value: float


class BoolValue(_Node):
    kind: Literal["bool"] = "bool"
    value: bool


class NameValue(_Node):
    kind: Literal["name"] = "name"
    name: str


Value = StringValue | NumberValue | BoolValue | NameValue


class Kwarg(_Node):
    name: str
    value: Value


class CallExpr(_Node):
    target: str
    kwargs: list[Kwarg] = Field(default_factory=list)


class LetStmt(_Node):
    kind: Literal["let"] = "let"
    name: str
    call: CallExpr


class ReturnStmt(_Node):
    kind: Literal["return"] = "return"
    value: Value


class ParallelBlock(_Node):
    kind: Literal["parallel"] = "parallel"
    lets: list[LetStmt]


Statement = LetStmt | ReturnStmt | ParallelBlock


class StepBodyText(_Node):
    kind: Literal["text"] = "text"
    body: str


class StepBodyPy(_Node):
    kind: Literal["py"] = "py"
    body: str


StepBody = StepBodyText | StepBodyPy


class StepDecl(_Node):
    name: str
    inputs: list[TypeField]
    outputs: list[TypeField]
    body: StepBody
    sequential: bool = False


class Param(_Node):
    name: str
    type: TypeRef


class ProcedureDecl(_Node):
    name: str
    params: list[Param]
    return_type: TypeRef
    body: list[Statement]


class ImportClause(_Node):
    name: str


class Module(_Node):
    name: str
    imports: list[ImportClause] = Field(default_factory=list)
    steps: list[StepDecl] = Field(default_factory=list)
    procedures: list[ProcedureDecl] = Field(default_factory=list)

    def step_map(self) -> dict[str, StepDecl]:
        return {s.name: s for s in self.steps}

    def procedure_map(self) -> dict[str, ProcedureDecl]:
        return {p.name: p for p in self.procedures}
