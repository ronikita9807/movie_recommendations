from dataclasses import dataclass, field
from itertools import count
from uuid import UUID

from apps.bot.texts import SearchMode
from apps.watchlists.core.ports.dto.text_import import ImportItemDTO


@dataclass(frozen=True)
class LastSearch:
    mode: SearchMode
    query: str


@dataclass
class ImportSession:
    """A parsed list while the user resolves ambiguous titles and picks a status."""

    # Callback buttons carry it: buttons of an older import are outdated.
    id: int
    items: list[ImportItemDTO]
    # item index -> chosen movie; matched titles not yet in the list from the start
    chosen: dict[int, UUID]
    # Indexes of ambiguous items still to ask about, in order
    pending: list[int]


@dataclass
class BotMemory:
    """Per-user state kept in the bot process only.

    Lost on restart (e.g. after a deploy), which is fine: the user is logged in
    again on the next update, and the bot asks for the search mode once more.
    """

    # telegram_id -> our user_id, so the API login is called once per process
    users: dict[int, UUID] = field(default_factory=dict)
    modes: dict[int, SearchMode] = field(default_factory=dict)
    # A query typed before any search mode was chosen
    pending_queries: dict[int, str] = field(default_factory=dict)
    # For the "more results" button
    last_searches: dict[int, LastSearch] = field(default_factory=dict)
    # Users whose next text message is a list to import
    awaiting_import: set[int] = field(default_factory=set)
    imports: dict[int, ImportSession] = field(default_factory=dict)
    import_ids: count[int] = field(default_factory=lambda: count(1))
