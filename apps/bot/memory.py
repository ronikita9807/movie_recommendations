from dataclasses import dataclass, field
from uuid import UUID

from apps.bot.texts import SearchMode


@dataclass(frozen=True)
class LastSearch:
    mode: SearchMode
    query: str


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
