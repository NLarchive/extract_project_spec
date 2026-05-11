"""
html_parser.py
Extracts page title, meta tags (description, keywords, author, og:*),
headings (h1-h3), and landmark sections from HTML / HTM files using
Python's built-in html.parser.

Returns list of dicts: name, type, parent, signature, docstring, line
  type ∈ {'title', 'meta', 'heading-1', 'heading-2', 'heading-3', 'section'}

Meta tags filtered out (technical/boilerplate with no semantic value):
  viewport, charset, x-ua-compatible, format-detection, theme-color,
  generator, rating, revisit-after, referrer, msapplication-*, google-*,
  mobile-web-app-capable, apple-mobile-web-app-*, HandheldFriendly, etc.
"""

from html.parser import HTMLParser
from typing import FrozenSet, List, Dict, Any, Tuple

# Meta name prefixes / exact names that are technical noise, not spec content.
# Uses exact match OR prefix match (name.startswith(prefix)).
_SKIP_META_EXACT: FrozenSet[str] = frozenset(
    {
        "viewport",
        "x-ua-compatible",
        "format-detection",
        "theme-color",
        "theme_color",
        "generator",
        "rating",
        "revisit-after",
        "referrer",
        "mobile-web-app-capable",
        "apple-touch-fullscreen",
        "handheldfriendly",
        "mobileoptimized",
        "application-name",
        "google",
        "yandex-verification",
        "msvalidate.01",
        "p:domain_verify",
        "norton-safeweb-site-verification",
    }
)
_SKIP_META_PREFIXES: Tuple[str, ...] = (
    "msapplication-",
    "apple-mobile-web-app-",
    "google-site-verification",
    "twitter:app:",
)


def _is_noisy_meta(name: str) -> bool:
    """Return True when a meta tag name is technical noise.

    @param name: Meta tag name or property value.
    @returns: True when the meta tag should be omitted from semantic output.
    """
    n = name.lower()
    if n in _SKIP_META_EXACT:
        return True
    return any(n.startswith(p) for p in _SKIP_META_PREFIXES)


class _Analyzer(HTMLParser):
    """Collect semantic HTML structures while streaming through markup."""

    def __init__(self) -> None:
        """Initialize an analyzer with empty capture buffers."""
        super().__init__()
        self.results: List[Dict[str, Any]] = []
        self._tag: str = ""
        self._data: List[str] = []
        self._capture = {"title", "h1", "h2", "h3"}

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Any]]) -> None:
        """Capture semantic information for a newly-opened HTML tag.

        @param tag: Lowercase or mixed-case tag name reported by HTMLParser.
        @param attrs: Attribute name and value pairs for the current tag.
        """
        tag = tag.lower()
        ad = dict(attrs)

        if tag in self._capture:
            self._tag = tag
            self._data = []

        elif tag == "meta":
            name = (ad.get("name") or ad.get("property") or "").lower()
            content = ad.get("content", "").strip()
            if name and content and not _is_noisy_meta(name):
                line = self.getpos()[0]
                self.results.append(
                    {
                        "name": f"<meta {name}>",
                        "type": "meta",
                        "parent": "",
                        "signature": f"meta[{name}]",
                        "docstring": content[:200],
                        "line": line,
                    }
                )

        elif tag in ("section", "article", "aside", "nav", "header", "main", "footer"):
            id_val = ad.get("id") or ""
            cls_val = (ad.get("class") or "").split()[0] if ad.get("class") else ""
            label = id_val or cls_val
            if label:
                line = self.getpos()[0]
                self.results.append(
                    {
                        "name": f"<{tag} {label}>",
                        "type": "section",
                        "parent": "",
                        "signature": f"<{tag} id=\"{label}\">",
                        "docstring": "",
                        "line": line,
                    }
                )

    def handle_endtag(self, tag: str) -> None:
        """Flush captured heading or title text when a tag closes.

        @param tag: Closing tag name reported by HTMLParser.
        """
        tag = tag.lower()
        if tag == self._tag:
            text = " ".join(self._data).strip()
            if text:
                level_map = {
                    "title": "title",
                    "h1": "heading-1",
                    "h2": "heading-2",
                    "h3": "heading-3",
                }
                self.results.append(
                    {
                        "name": text[:120],
                        "type": level_map.get(tag, "heading"),
                        "parent": "",
                        "signature": f"<{tag}>{text[:120]}</{tag}>",
                        "docstring": "",
                        "line": self.getpos()[0],
                    }
                )
            self._tag = ""
            self._data = []

    def handle_data(self, data: str) -> None:
        """Accumulate text content for the currently captured semantic tag.

        @param data: Raw text content reported by HTMLParser.
        """
        if self._tag:
            self._data.append(data.strip())


def parse(file_path: str) -> List[Dict[str, Any]]:
    """Parse an HTML file and return semantic structure entries.

    @param file_path: Absolute path to the HTML or HTM file to parse.
    @returns: Ordered definition entries for titles, meta tags, headings, and sections.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError:
        return []

    analyzer = _Analyzer()
    try:
        analyzer.feed(content)
    except Exception:
        pass

    return sorted(analyzer.results, key=lambda d: d["line"])
