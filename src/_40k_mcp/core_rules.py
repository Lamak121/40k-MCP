import pickle
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pypandoc
import requests
from pydantic import BaseModel

CORE_RULES_URL = "https://40k-rules.warhammer-community.com/en/core-rules"
SKIP_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
    "script",
    "button",
    "nav",
    "svg",
    "path",
}
CACHE_PATH = Path(__file__).parent.parent.parent / ".core_rules"


class Cache(BaseModel):
    ttl: datetime
    content: str
    sections: list[str]


class CoreRulesParser(HTMLParser):
    def __init__(
        self, *, convert_charrefs: bool = True, scripting: bool = False
    ) -> None:
        super().__init__(convert_charrefs=convert_charrefs, scripting=scripting)
        self._in_main = False
        self.output = [
            "<!DOCTYPE html>",
            "<html lang=en>",
            "<head>",
            '<meta charSet="utf-8">',
            "<title>",
            "Warhammer 40,000: Rules, Updates and Points",
            "</title>",
            "</head>",
            "<body>",
        ]
        self._check_for_section = False
        self.main_sections: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in SKIP_TAGS and self._in_main:
            self.output.append(f"<{tag}>")
        if tag == "main":
            self._in_main = True
        if tag == "h1":
            self._check_for_section = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self._in_main = False
        if tag not in SKIP_TAGS and self._in_main:
            self.output.append(f"</{tag}>")
        if tag == "h1":
            self._check_for_section = False

    def handle_data(self, data: str) -> None:
        if self._in_main:
            self.output.append(data)
            if self._check_for_section and re.match(r"\d\d. ", data):
                self.main_sections.append(data)


def load_cache() -> Cache | None:
    if CACHE_PATH.exists():
        with open(CACHE_PATH, "rb") as f:
            cache = Cache.model_validate(pickle.load(f, encoding="utf8"))
        if cache.ttl > datetime.now():
            return cache
    return None


def write_cache(content: str, sections: list[str]) -> Cache:
    cache = Cache(content=content, ttl=datetime.now() + timedelta(1), sections=sections)
    with open(CACHE_PATH, "wb") as f:
        pickle.dump(cache, f)
    return cache


cache = load_cache()
if not cache:
    response = requests.get(CORE_RULES_URL)
    response.raise_for_status()
    parser = CoreRulesParser()
    parser.feed(response.text)
    parser.close()
    html_str = "".join(parser.output)
    adoc_str = pypandoc.convert_text(
        html_str, "asciidoc", "html", extra_args=["--wrap=none", "--eol=lf"]
    )
    cache = write_cache(adoc_str, parser.main_sections)
LLM_READABLE = cache.content
SECTIONS = cache.sections
MAX_SIZE = len(LLM_READABLE)


def get_core_rules_page(page: int, page_size: int) -> str:
    max_page = MAX_SIZE // page_size
    if page > max_page:
        raise ValueError(f"Page is outside the document. Must be at most {max_page}.")

    if page + 1 > max_page:
        return LLM_READABLE[page * page_size :]
    return LLM_READABLE[page * page_size : (page + 1) * page_size]


def get_core_rules_index(page_size: int) -> str:
    result = [
        f"Core rules section index, total pages {MAX_SIZE // page_size} ({page_size=}):"
    ]
    for section in SECTIONS:
        index = LLM_READABLE.index(section)
        result.append(f"\t{section}, page: {index // page_size}")
    return "\n".join(result)


def search_for_substring(sub: str, page_size: int, max_occur: int) -> str:
    start = -1
    occurences = []
    folded_sub = sub.casefold()
    folded_llm_readable = LLM_READABLE.casefold()
    while len(occurences) < max_occur:
        start = folded_llm_readable.find(folded_sub, start + 1)
        if start == -1:
            break
        occurences.append(start)

    if not occurences:
        return f"sub='{sub}' was not found"
    result = "Occurences:\n\n"
    for occ in occurences:
        result += f"Page: {occ // page_size}\nContext:\n{LLM_READABLE[max(0, occ - 50) : min(MAX_SIZE, occ + 50)]}\n\n"
    return result
