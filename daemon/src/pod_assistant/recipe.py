"""Recipe 的資料模型，對應 schema/recipe.md。只負責形狀；語意檢查在 lint.py。"""

from typing import Annotated, Any, Literal, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    StringConstraints,
    Tag,
    TypeAdapter,
    model_validator,
)
from datetime import datetime


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Text = Annotated[str, StringConstraints(min_length=1)]
Name = Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_]*$")]
_SEGMENT = r"[a-z0-9]+(?:[-_][a-z0-9]+)*"
ID_PATTERN = rf"^{_SEGMENT}(?:/{_SEGMENT})*$"
RecipeId = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
Scalar = bool | int | float | str

ContextSource = Literal[
    "selection.text",
    "selection.file",
    "clipboard.text",
    "clipboard.file",
    "window.class",
    "window.title",
    "window.cwd",
    "window.cwd_pick",
    "terminal.last_output",
]
RiskLevel = Literal["read", "write", "system", "sudo"]


def keyed_union(*variants: tuple[str, type[BaseModel], str | None], default: str):
    """以「出現哪個欄位」決定用哪個模型的聯集。

    variants 為 (tag, model, 辨識用的 key)；key 為 None 的那個是 default。
    比起讓 pydantic 逐一嘗試，這樣錯誤訊息只會指向真正想寫的那一種。
    """
    by_class = {cls: tag for tag, cls, _ in variants}
    keys = [(tag, key) for tag, _, key in variants if key is not None]

    def pick(value: Any) -> str:
        if isinstance(value, dict):
            return next((tag for tag, key in keys if key in value), default)
        return by_class.get(type(value), default)

    members = tuple(Annotated[cls, Tag(tag)] for tag, cls, _ in variants)
    return Annotated[Union[members], Discriminator(pick)]


class Say(StrictModel):
    tag: Literal["report", "proposal", "alert", "query"]
    text: Text


class Source(StrictModel):
    type: Literal[
        "manual", "learned", "hyprland-binds", "desktop", "systemd", "tldr", "navi", "llm"
    ]
    ref: str = ""
    generated_at: datetime | None = None


class MatchContext(StrictModel):
    mime: list[Text] = []
    window_class: list[Text] = []


MAX_EXAMPLES = 10


class Match(StrictModel):
    examples: list[Text] = Field(min_length=1, max_length=MAX_EXAMPLES)
    keywords: list[Text] = Field(min_length=1)
    negative: list[Text] = []
    context: MatchContext | None = None


class Requires(StrictModel):
    cmd: list[Text] = []
    pkg: list[Text] = []
    facts: list[Text] = []


class SlotBase(StrictModel):
    required: bool = False
    from_: list[ContextSource] = Field(default=[], alias="from")
    ask: Text | None = None


class PathSlot(SlotBase):
    type: Literal["path"]
    glob: Text | None = None
    default: Text | None = None


class StringSlot(SlotBase):
    type: Literal["string"]
    default: str | None = None
    # 值要整串符合的正規表示式（2026-12-07 #75：判斷模型把「核心版本」抽成 pacman-installed-check 的 package）
    pattern: str | None = None
    pattern_hint: Text | None = None  # 不符合時怎麼說，例如「套件名稱是英文、數字與 -._+@」


class IntSlot(SlotBase):
    type: Literal["int"]
    default: int | None = None


class FloatSlot(SlotBase):
    type: Literal["float"]
    default: float | None = None


class BoolSlot(SlotBase):
    type: Literal["bool"]
    default: bool | None = None


class EnumSlot(SlotBase):
    model_config = ConfigDict(
        json_schema_extra={"oneOf": [{"required": ["choices"]}, {"required": ["choices_cmd"]}]}
    )

    type: Literal["enum"]
    choices: list[Text] | None = Field(default=None, min_length=1)
    choices_cmd: list[Text] | None = Field(default=None, min_length=1)
    default: Text | None = None

    @model_validator(mode="after")
    def _one_source_of_choices(self):
        if (self.choices is None) == (self.choices_cmd is None):
            raise ValueError("choices 與 choices_cmd 必須擇一")
        if self.default is not None and self.choices is not None and self.default not in self.choices:
            raise ValueError(f"預設值 {self.default!r} 不在 choices 裡")
        return self


Slot = Annotated[
    Union[PathSlot, StringSlot, IntSlot, FloatSlot, BoolSlot, EnumSlot],
    Field(discriminator="type"),
]


class ConditionalArgv(StrictModel):
    if_: Name = Field(alias="if")
    argv: list[Text] = Field(min_length=1)


ArgvItem = Text | ConditionalArgv


class Exec(StrictModel):
    model_config = ConfigDict(
        json_schema_extra={"oneOf": [{"required": ["argv"]}, {"required": ["shell"]}]}
    )

    argv: list[ArgvItem] | None = Field(default=None, min_length=1)
    shell: Text | None = None

    @model_validator(mode="after")
    def _argv_xor_shell(self):
        if (self.argv is None) == (self.shell is None):
            raise ValueError("argv 與 shell 必須擇一")
        return self


class StepsRun(StrictModel):
    steps: list[Exec] = Field(min_length=1)


Run = keyed_union(("exec", Exec, None), ("steps", StepsRun, "steps"), default="exec")


class Action(Exec):
    """內嵌的動作：指令加上風險等級（answer.offer.run、playbook 的 fix 與 run step）。"""

    risk: RiskLevel


class RecipeRef(StrictModel):
    recipe: RecipeId


Fix = keyed_union(("action", Action, None), ("recipe", RecipeRef, "recipe"), default="action")


class Risk(StrictModel):
    level: RiskLevel
    confirm: Literal["auto", "always", "never"] = "auto"
    undo: list[Text] | None = Field(default=None, min_length=1)


class Alternative(StrictModel):
    tool: Text
    when: Text


SeeAlso = Annotated[str, StringConstraints(pattern=r"^(man|archwiki|tldr|file):\S.*$")]


class Explain(StrictModel):
    concept: str | None = None
    args: dict[Text, Text] = {}
    alternatives: list[Alternative] = []
    see_also: list[SeeAlso] = []


class ExistsCheck(StrictModel):
    exists: Text


class ExitZeroCheck(StrictModel):
    exit_zero: Literal[True]


class MatchSpec(StrictModel):
    var: Name
    regex: Text


class MatchCheck(StrictModel):
    match: MatchSpec


Check = keyed_union(
    ("exit_zero", ExitZeroCheck, None),
    ("exists", ExistsCheck, "exists"),
    ("match", MatchCheck, "match"),
    default="exit_zero",
)


class After(StrictModel):
    check: Check | None = None
    say: list[Say] = []
    on_fail: Literal["escalate", "say", "none"] = "escalate"


class Trim(StrictModel):
    grep: Text | None = None
    context: int | None = Field(default=None, ge=0)
    dedupe: bool = False
    tail: int | None = Field(default=None, gt=0)
    head: int | None = Field(default=None, gt=0)
    max_tokens: int | None = Field(default=None, gt=0)


class MatchCond(StrictModel):
    var: Name
    match: Text
    negate: bool = False


class FieldCond(StrictModel):
    var: Name
    field: Text
    equals: Scalar


class MatchCase(MatchCond):
    goto: Name


class FieldCase(FieldCond):
    goto: Name


Cond = keyed_union(("match", MatchCond, None), ("field", FieldCond, "field"), default="match")


class AllCase(StrictModel):
    all: list[Cond] = Field(min_length=1)
    goto: Name


Case = keyed_union(
    ("match", MatchCase, None),
    ("field", FieldCase, "field"),
    ("all", AllCase, "all"),
    default="match",
)


class CollectStep(Exec):
    do: Literal["collect"]
    var: Name
    trim: Trim | None = None


class RuleStep(StrictModel):
    do: Literal["rule"]
    cases: list[Case] = Field(min_length=1)


class AskStep(StrictModel):
    do: Literal["ask"]
    slot: Name


class RunStep(Action):
    do: Literal["run"]


class InterpretStep(StrictModel):
    do: Literal["interpret"]
    model: Literal["instruct", "thinking"]
    inputs: list[Name] = Field(min_length=1)
    focus: Text


class EscalateStep(StrictModel):
    do: Literal["escalate"]


Step = Annotated[
    Union[CollectStep, RuleStep, AskStep, RunStep, InterpretStep, EscalateStep],
    Field(discriminator="do"),
]


class Conclusion(StrictModel):
    say: list[Say] = Field(min_length=1)
    fix: Fix | None = None


class Offer(StrictModel):
    label: Text
    run: Action
    # 使用者直接下指令（「大聲一點」，不是「怎麼調高音量」）時不先問、直接執行（brain.runs_on_request）。
    # 只用在像按下快捷鍵一樣可逆、不需要先把 Pod 移開的動作（音量、亮度、媒體）；截圖不開（Pod 還在畫面上）
    on_request: bool = False


class AnswerBlock(StrictModel):
    say: list[Say] = Field(min_length=1)
    data: dict[Name, Scalar] = {}
    offer: Offer | None = None


class RecipeBase(StrictModel):
    schema_: Literal[1] = Field(alias="schema")
    id: RecipeId
    title: Text
    summary: Text
    tags: list[Text] = []
    trust: Literal["curated", "config", "imported", "draft"]
    source: Source
    match: Match
    requires: Requires = Requires()
    slots: dict[Name, Slot] = {}
    risk: Risk | None = None
    explain: Explain | None = None
    after: After | None = None

    def scope_names(self) -> set[str]:
        """模板裡 `{name}` 可以引用的名稱。"""
        return set(self.slots)


class CommandRecipe(RecipeBase):
    kind: Literal["command"]
    run: Run


class PlaybookRecipe(RecipeBase):
    kind: Literal["playbook"]
    steps: list[Step] = Field(min_length=1)
    conclusions: dict[Name, Conclusion] = {}

    def collected_vars(self) -> list[str]:
        return [s.var for s in self.steps if isinstance(s, CollectStep)]

    def scope_names(self) -> set[str]:
        return super().scope_names() | set(self.collected_vars())


class AnswerRecipe(RecipeBase):
    kind: Literal["answer"]
    answer: AnswerBlock

    def scope_names(self) -> set[str]:
        return super().scope_names() | set(self.answer.data)


Recipe = Annotated[
    Union[CommandRecipe, PlaybookRecipe, AnswerRecipe], Field(discriminator="kind")
]
RECIPE_ADAPTER: TypeAdapter[CommandRecipe | PlaybookRecipe | AnswerRecipe] = TypeAdapter(Recipe)


def recipe_json_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Pod recipe",
        **RECIPE_ADAPTER.json_schema(by_alias=True),
    }
