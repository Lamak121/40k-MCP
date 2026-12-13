from abc import ABC, abstractmethod
from html.parser import HTMLParser
from typing import ClassVar

import requests

CORE_RULES_URL = "https://40k-rules.warhammer-community.com/en/core-rules"
WANTED_TAGS = {"h1", "h2", "h3", "div", "main", "p"}


class Component(ABC):
    _registry: ClassVar[dict[str, type[Component]]] = {}
    tags: tuple[str, ...]

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        for tag in cls.tags:
            cls._registry[tag] = cls

    def __init__(self, data: str, tag: str) -> None:
        self._data = data
        self._tag = tag

    @classmethod
    def create(cls, data: str, tag: str) -> Component | None:
        component_cls = cls._registry.get(tag)
        if component_cls is None:
            return None
        return component_cls(data, tag)

    @abstractmethod
    def __repr__(self) -> str:
        raise NotImplementedError()


class Header(Component):
    tags = ("h1", "h2", "h3")

    def __repr__(self) -> str:
        level = int(self._tag[-1])
        return "\n" + "#" * level + self._data + "\n"


class Paragraph(Component):
    tags = ("div", "p")

    def __repr__(self) -> str:
        return self._data


class CoreRulesParser(HTMLParser):
    def __init__(
        self, *, convert_charrefs: bool = True, scripting: bool = False
    ) -> None:
        super().__init__(convert_charrefs=convert_charrefs, scripting=scripting)
        self._stack = []
        self.output: list[Component] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in WANTED_TAGS:
            self._stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._stack:
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        if "main" not in self._stack:
            return
        current_tag = self._stack[-1]
        component = Component.create(data, current_tag)
        if component:
            self.output.append(component)


html = """<main>
    <div class="pb-2 pl-4">This ability always takes the form <b>Firing Deck X</b>. In your
        Shooting phase, each time this <b>TRANSPORT</b> is <b>selected to shoot</b>, if one
        or more units are embarked within it, resolve the following sequence:

        1. Select up to <b>X</b> models embarked within this <b>TRANSPORT</b> (excluding
        models whose units have already been <b>selected to shoot</b> this phase).

        2. For each selected model, select one of its ranged weapons (excluding <b>[ONE
            SHOT]</b> weapons).

        3. Until this <b>TRANSPORT</b> has resolved all of its attacks, it has all of those
        selected weapons in addition to its other weapons.

        4. Until the end of the turn, units embarked within this <b>TRANSPORT</b> are
        <u>not</u> <b>eligible to shoot</b>.
    </div>
</main>"""

# response = requests.get(CORE_RULES_URL)
# response.raise_for_status()
parser = CoreRulesParser()
# parser.feed(response.text)
parser.feed(html)
parser.close()
for comp in parser.output:
    print(comp, end="")
