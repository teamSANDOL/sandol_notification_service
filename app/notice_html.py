"""Convert school HTML to text and a tree of allowed notice elements."""

import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

SCHOOL_ORIGIN = "https://www.tukorea.ac.kr"
VOID_TAGS = {"br", "hr", "img"}
BLOCK_TAGS = {
    "blockquote",
    "caption",
    "div",
    "figcaption",
    "figure",
    "h4",
    "li",
    "ol",
    "p",
    "pre",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tfoot",
    "tr",
    "ul",
}
TAGS = BLOCK_TAGS | VOID_TAGS | {"a", "b", "em", "i", "span", "strong", "u"}
SKIP_TAGS = {"head", "iframe", "math", "object", "script", "style", "svg", "template"}


def public_url(value: str, *, image: bool = False) -> str | None:
    if not value or "\\" in value or any(ord(c) < 32 for c in value):
        return None
    try:
        address = urljoin(SCHOOL_ORIGIN + "/", value)
        parsed = urlsplit(address)
        host = parsed.hostname
        if parsed.scheme != "https" or not host or parsed.username or parsed.password:
            return None
        if image and not (host == "tukorea.ac.kr" or host.endswith(".tukorea.ac.kr")):
            return None
        if image and parsed.port not in (None, 443):
            return None
    except ValueError:
        return None
    return address


class NoticeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.nodes: list = []
        self.stack: list[tuple[str, list]] = []
        self.skipped: list[str] = []

    @property
    def children(self) -> list:
        return self.stack[-1][1] if self.stack else self.nodes

    def handle_starttag(self, source_tag, attrs) -> None:
        if source_tag in SKIP_TAGS:
            self.skipped.append(source_tag)
        if self.skipped:
            return
        tag = "h4" if source_tag in {"h1", "h2", "h3", "h5", "h6"} else source_tag
        if tag not in TAGS or len(self.stack) >= 40:
            return
        attributes = dict(attrs)
        node = {"tag": tag}
        if tag == "a":
            url = public_url(attributes.get("href") or "")
            if url:
                node["href"] = url
            else:
                node["tag"] = "span"
        elif tag == "img":
            url = public_url(attributes.get("src") or "", image=True)
            if not url:
                return
            node.update(src=url, alt=(attributes.get("alt") or "")[:500])
        elif tag in {"td", "th"}:
            for key in ("colspan", "rowspan"):
                value = attributes.get(key) or ""
                if re.fullmatch(r"[0-9]{1,2}", value) and 1 <= int(value) <= 50:
                    node[key] = int(value)
        self.children.append(node)
        if tag not in VOID_TAGS:
            node["children"] = []
            self.stack.append((source_tag, node["children"]))

    def handle_endtag(self, tag) -> None:
        if self.skipped:
            if tag == self.skipped[-1]:
                self.skipped.pop()
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data) -> None:
        if not self.skipped:
            self.children.append(data.replace("\0", ""))


def plain_text(nodes: list) -> str:
    parts = []
    for node in nodes:
        if isinstance(node, str):
            parts.append(node)
        elif node["tag"] == "img":
            parts.extend((" ", node["alt"], " "))
        elif node["tag"] in BLOCK_TAGS | {"br", "hr"}:
            parts.extend(("\n", plain_text(node.get("children", [])), "\n"))
        else:
            parts.append(plain_text(node.get("children", [])))
    return "".join(parts)


def parse_notice_html(source: str) -> tuple[str | None, list | None]:
    parser = NoticeParser()
    parser.feed(source)
    parser.close()
    text = "\n".join(
        cleaned
        for line in plain_text(parser.nodes).splitlines()
        if (cleaned := " ".join(line.split()))
    )
    rich = (
        parser.nodes if any(isinstance(node, dict) for node in parser.nodes) else None
    )
    return text or None, rich
