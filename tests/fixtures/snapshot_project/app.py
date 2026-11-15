"""A small application used only to pin the output format of the extractor."""
from helpers.util import slugify


class Report:
    """Builds a report line."""

    def line(self, title):
        return slugify(title)


def build(titles):
    """Return the report lines for the titles."""
    report = Report()
    return [report.line(t) for t in titles]


def main():
    print(build(["Hello World"]))
