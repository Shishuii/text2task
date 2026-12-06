"""The generator contract. Every domain generator implements this; nothing else is domain-specific."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol

from PIL import Image

AnswerType = Literal["number_unit", "yes_no", "label", "set", "time"]  # time: "H:MM", tolerance in minutes


@dataclass(frozen=True)
class Knob:
    name: str
    kind: Literal["semantic", "nuisance"]  # semantic changes answers, nuisance must not
    levels: list[Any]                      # index 0 = easiest


@dataclass
class Render:
    image: Image.Image
    aux: dict[str, Any] = field(default_factory=dict)  # masks, keypoints, angles, geometry


@dataclass(frozen=True)
class Family:
    name: str
    skill: str
    answer_type: AnswerType
    template: Callable[[Any], str]   # spec -> question text
    program: Callable[[Any], Any]    # spec -> answer. The ONLY path that produces answers.
    tolerance: Callable[[Any], float] = lambda spec: 0.0


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: dict[str, Any] = field(default_factory=dict)


class TaskGenerator(Protocol):
    name: str
    version: str

    def knobs(self) -> list[Knob]: ...
    def sample_spec(self, seed: int, level: int) -> Any: ...
    def render(self, spec: Any) -> Render: ...
    def families(self) -> list[Family]: ...
    def domain_checks(self, spec: Any, render: Render) -> list[CheckResult]: ...
