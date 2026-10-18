"""Errors raised by the scraper."""

from __future__ import annotations


class RottenTomatoesError(Exception):
    """Base class for scraper errors."""


class ParseError(RottenTomatoesError):
    """The page came back without the data Rotten Tomatoes normally puts in it."""


class NotFoundError(RottenTomatoesError, LookupError):
    """Rotten Tomatoes has no page at that address (HTTP 404)."""


class InvalidFilterError(RottenTomatoesError, ValueError):
    """A browse filter or sort value that the list does not offer.

    Rotten Tomatoes answers an unknown value with a bare 404. The scraper turns
    that into this error, and also checks every value against the options the
    browse page itself lists (with "did you mean" suggestions).
    """

    def __init__(
        self,
        group: str,
        value: str,
        choices: list[str] | None = None,
        *,
        category: str | None = None,
    ):
        self.group = group
        self.value = value
        self.choices = choices or []
        self.category = category
        hint = f" Choose from: {', '.join(self.choices)}." if self.choices else ""
        where = f" on {category}" if category else " on this list"
        command = "rotten-tomatoes-scraper filters" + (f" {category}" if category else "")
        super().__init__(
            f"Rotten Tomatoes does not offer {group} {value!r}{where}.{hint} "
            f"Run `{command}` to see every option."
        )
