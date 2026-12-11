"""Fetch and cache Warhammer 40k Core Rules via Next.js RSC Flight payload (no HTML parsing)."""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from typing import Any

CORE_RULES_URL = "https://40k-rules.warhammer-community.com/en/core-rules"
CACHE_TTL_SECONDS = 3600
DEFAULT_PAGE_SIZE = 2000
MIN_PAGE_SIZE = 100
MAX_PAGE_SIZE = 50000
_BLOCK_TAGS = frozenset({"h1", "h2", "h3", "h4", "p", "div", "li"})

_cache_lock = threading.Lock()
_cached_sections: list[str] | None = None
_cached_at: float = 0.0


def fetch_rsc_records(
    url: str = CORE_RULES_URL, timeout: float = 15.0
) -> dict[str, tuple[str, str]]:
    """Fetch a Next.js App Router page with `RSC: 1` and parse its Flight records."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "RSC": "1",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()

    records: dict[str, tuple[str, str]] = {}
    i = 0
    n = len(raw)
    while i < n:
        colon = raw.find(b":", i)
        if colon == -1:
            break
        rec_id = raw[i:colon].decode("ascii", errors="ignore")
        pos = colon + 1

        # Text chunks use `<id>:T<hex_byte_len>,<utf8_bytes>` and may contain newlines.
        if pos < n and raw[pos : pos + 1] == b"T":
            comma = raw.find(b",", pos + 1)
            if comma != -1:
                try:
                    length = int(raw[pos + 1 : comma].decode("ascii"), 16)
                    text_start = comma + 1
                    text_end = text_start + length
                    if rec_id:
                        records[rec_id] = (
                            "T",
                            raw[text_start:text_end].decode("utf-8", errors="replace"),
                        )
                    i = text_end
                    if i < n and raw[i : i + 1] == b"\n":
                        i += 1
                    continue
                except ValueError:
                    pass

        nl = raw.find(b"\n", pos)
        if nl == -1:
            nl = n
        if rec_id:
            records[rec_id] = ("J", raw[pos:nl].decode("utf-8", errors="replace"))
        i = nl + 1

    return records


def _resolve_component_name(tag: Any, records: dict[str, tuple[str, str]]) -> str:
    """Resolve an RSC tag (HTML tag name or `$L<id>` client component import) to its name."""
    if not isinstance(tag, str):
        return ""
    if not tag.startswith("$L"):
        return tag
    rec = records.get(tag[2:])
    if not rec:
        return ""
    kind, val = rec
    if kind == "J" and val.startswith("I["):
        try:
            arr = json.loads(val[1:])
            if isinstance(arr, list) and len(arr) >= 3 and isinstance(arr[2], str):
                return arr[2]
        except (json.JSONDecodeError, ValueError):
            pass
    return ""


def _resolve_node_children(
    node: Any,
    records: dict[str, tuple[str, str]],
    depth: int,
) -> Any:
    """Dereference `$L<id>` nodes when walking structured elements like tables."""
    if depth > 30:
        return None
    if isinstance(node, str) and node.startswith("$L"):
        rec = records.get(node[2:])
        if not rec:
            return None
        kind, val = rec
        if kind == "T":
            return val
        try:
            return json.loads(val)
        except (json.JSONDecodeError, ValueError):
            return None
    return node


def _extract_table_rows(
    node: Any,
    records: dict[str, tuple[str, str]],
    rows: list[list[str]],
    depth: int = 0,
) -> None:
    """Collect rows of formatted cell strings from a Table/table RSC subtree."""
    node = _resolve_node_children(node, records, depth)
    if depth > 30 or node is None:
        return

    if isinstance(node, list):
        if len(node) >= 4 and node[0] == "$":
            comp = _resolve_component_name(node[1], records)
            props = node[3] if isinstance(node[3], dict) else {}
            children = props.get("children", "")
            if comp in ("TableRow", "tr"):
                cells: list[str] = []
                _extract_row_cells(children, records, cells, depth + 1)
                if cells:
                    rows.append(cells)
                return
            _extract_table_rows(children, records, rows, depth + 1)
            return
        for item in node:
            _extract_table_rows(item, records, rows, depth + 1)
    elif isinstance(node, dict):
        _extract_table_rows(node.get("children", ""), records, rows, depth + 1)


def _extract_row_cells(
    node: Any,
    records: dict[str, tuple[str, str]],
    cells: list[str],
    depth: int = 0,
) -> None:
    """Collect cell strings from a TableRow/tr RSC subtree."""
    node = _resolve_node_children(node, records, depth)
    if depth > 30 or node is None:
        return

    if isinstance(node, list):
        if len(node) >= 4 and node[0] == "$":
            comp = _resolve_component_name(node[1], records)
            props = node[3] if isinstance(node[3], dict) else {}
            children = props.get("children", "")
            if comp in ("TableHead", "TableCell", "th", "td"):
                raw_text = resolve_rsc_text(children, records, depth + 1)
                cleaned = " ".join(raw_text.split()).replace("|", "\\|")
                cells.append(cleaned)
                return
            _extract_row_cells(children, records, cells, depth + 1)
            return
        for item in node:
            _extract_row_cells(item, records, cells, depth + 1)
    elif isinstance(node, dict):
        _extract_row_cells(node.get("children", ""), records, cells, depth + 1)


def _format_markdown_table(
    props: dict[str, Any],
    records: dict[str, tuple[str, str]],
    depth: int,
) -> str:
    """Render an RSC Table/table element as a Markdown table."""
    rows: list[list[str]] = []
    _extract_table_rows(props.get("children", ""), records, rows, depth + 1)
    if not rows:
        return ""

    num_cols = max(len(r) for r in rows)
    padded = [r + [""] * (num_cols - len(r)) for r in rows]
    format_row = lambda r: "| " + " | ".join(r) + " |"
    sep = "| " + " | ".join(":---" for _ in range(num_cols)) + " |"

    lines = [format_row(padded[0]), sep]
    lines.extend(format_row(r) for r in padded[1:])
    return "\n" + "\n".join(lines) + "\n"


def resolve_rsc_text(
    node: Any,
    records: dict[str, tuple[str, str]],
    depth: int = 0,
) -> str:
    """Recursively resolve `$L<id>` references and React element nodes into plain text."""
    if depth > 30:
        return ""

    if isinstance(node, str):
        if node.startswith("$L"):
            rec = records.get(node[2:])
            if not rec:
                return ""
            kind, val = rec
            if kind == "T":
                return val
            try:
                return resolve_rsc_text(json.loads(val), records, depth + 1)
            except (json.JSONDecodeError, ValueError):
                return ""
        if node.startswith("$"):
            return ""
        return node

    if isinstance(node, list):
        # React element tuple: ["$", tag, key, props]
        if len(node) >= 4 and node[0] == "$":
            tag = node[1]
            props = node[3] if isinstance(node[3], dict) else {}
            comp = _resolve_component_name(tag, records)
            if comp in ("Table", "table"):
                return _format_markdown_table(props, records, depth)
            if comp in ("Separator", "hr"):
                return "\n---\n"
            if comp == "br":
                return "\n"
            inner = resolve_rsc_text(props.get("children", ""), records, depth + 1)
            if tag in _BLOCK_TAGS:
                stripped = inner.strip()
                return f"{stripped}\n" if stripped else ""
            return inner
        return "".join(resolve_rsc_text(child, records, depth + 1) for child in node)

    if isinstance(node, dict):
        return resolve_rsc_text(node.get("children", ""), records, depth + 1)

    return ""


def _find_section_refs(records: dict[str, tuple[str, str]]) -> list[str]:
    """Locate all Core Rules section references dynamically from the RSC payload."""
    for kind, val in records.values():
        if kind != "J" or '"CORE RULES"' not in val or not val.startswith("["):
            continue
        try:
            data = json.loads(val)
        except json.JSONDecodeError, ValueError:
            continue
        if not (
            isinstance(data, list) and len(data) >= 4 and isinstance(data[3], dict)
        ):
            continue
        for child in data[3].get("children", []):
            if (
                isinstance(child, list)
                and child
                and isinstance(child[0], str)
                and child[0].startswith("$L")
            ):
                return [
                    ref
                    for ref in child
                    if isinstance(ref, str) and ref.startswith("$L")
                ]
    return []


def get_core_rules_sections(force_refresh: bool = False) -> list[str]:
    """Return cached Core Rules sections, refreshing from the remote RSC endpoint every hour."""
    global _cached_sections, _cached_at

    now = time.monotonic()
    with _cache_lock:
        if (
            not force_refresh
            and _cached_sections is not None
            and (now - _cached_at) < CACHE_TTL_SECONDS
        ):
            return _cached_sections

        records = fetch_rsc_records()
        refs = _find_section_refs(records)
        if not refs:
            raise RuntimeError("Could not locate Core Rules sections in RSC payload")

        sections = [
            text for ref in refs if (text := resolve_rsc_text(ref, records).strip())
        ]
        _cached_sections = sections
        _cached_at = time.monotonic()
        return _cached_sections


def _paginate_text(text: str, page_size: int) -> list[str]:
    """Split text into pages of at most `page_size` chars, preferring line boundaries."""
    pages: list[str] = []
    current: list[str] = []
    current_len = 0

    for line in text.splitlines():
        # Break oversized single lines into chunks so no page exceeds page_size.
        while len(line) > page_size:
            if current:
                pages.append("\n".join(current))
                current = []
                current_len = 0
            pages.append(line[:page_size])
            line = line[page_size:]

        added_len = len(line) + (1 if current else 0)
        if current and current_len + added_len > page_size:
            pages.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += added_len

    if current:
        pages.append("\n".join(current))

    return pages or [""]


def get_core_rules_index(page_size: int = DEFAULT_PAGE_SIZE) -> str:
    """Return section names and their starting page (with the given page size)."""
    if not (MIN_PAGE_SIZE <= page_size <= MAX_PAGE_SIZE):
        raise ValueError(
            f"page_size must be between {MIN_PAGE_SIZE} and {MAX_PAGE_SIZE}"
        )

    sections = get_core_rules_sections()
    full_text = "\n\n".join(sections)
    pages = _paginate_text(full_text, page_size)
    total_pages = len(pages)

    lines = [f"Core Rules Index ({total_pages} pages, page_size={page_size})"]
    search_from = 0
    for section in sections:
        title = section.splitlines()[0]
        start_page = search_from + 1
        for idx in range(search_from, total_pages):
            if title in pages[idx]:
                start_page = idx + 1
                search_from = idx
                break
        lines.append(f"- {title} -> page {start_page} (core://{start_page}?page_size={page_size})")
    return "\n".join(lines)


def get_core_rules_page(page: str, page_size: int = DEFAULT_PAGE_SIZE) -> str:
    """Return a single page (1-based) or `index` of the cached Core Rules."""
    if not (MIN_PAGE_SIZE <= page_size <= MAX_PAGE_SIZE):
        raise ValueError(
            f"page_size must be between {MIN_PAGE_SIZE} and {MAX_PAGE_SIZE}"
        )

    if page == "index":
        return get_core_rules_index(page_size=page_size)

    sections = get_core_rules_sections()
    full_text = "\n\n".join(sections)
    pages = _paginate_text(full_text, page_size)
    total_pages = len(pages)

    try:
        page_num = int(page)
    except ValueError as exc:
        raise ValueError(
            f"Invalid page {page!r}: expected a 1-based integer or 'index'"
        ) from exc

    if not (1 <= page_num <= total_pages):
        raise ValueError(f"Page {page_num} out of range (1..{total_pages})")

    nav: list[str] = []
    if page_num > 1:
        nav.append(f"Prev: core://{page_num - 1}?page_size={page_size}")
    if page_num < total_pages:
        nav.append(f"Next: core://{page_num + 1}?page_size={page_size}")

    header = f"Core Rules — Page {page_num}/{total_pages} (page_size={page_size})"
    if nav:
        header = f"{header}\n{' | '.join(nav)}"

    return f"{header}\n\n{pages[page_num - 1]}"
