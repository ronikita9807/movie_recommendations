from dataclasses import dataclass, field
from itertools import count
from uuid import UUID

from apps.bot.texts import SearchMode
from apps.watchlists.core.domain.watchlist_entry import WatchStatus
from apps.watchlists.core.ports.dto.text_import import TitleCandidateDTO


@dataclass(frozen=True)
class LastSearch:
    mode: SearchMode
    query: str


@dataclass
class ImportSession:
    """The titles added by the last import, numbered from 1 for removal."""

    # The remove button carries it: the button of an older import is outdated.
    id: int
    added: list[TitleCandidateDTO]
    # Numbers already removed from the list
    removed: set[int] = field(default_factory=set)

    @property
    def remaining(self) -> int:
        return len(self.added) - len(self.removed)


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
    # Users whose next text message is a list to import, with the chosen status
    awaiting_import: dict[int, WatchStatus] = field(default_factory=dict)
    # Users whose next text message is numbers to remove from the last import
    awaiting_removal: set[int] = field(default_factory=set)
    imports: dict[int, ImportSession] = field(default_factory=dict)
    import_ids: count[int] = field(default_factory=lambda: count(1))

    def cancel_pending(self, telegram_id: int) -> None:
        """Another menu action: the next text is a search query again."""
        self.awaiting_import.pop(telegram_id, None)
        self.awaiting_removal.discard(telegram_id)
