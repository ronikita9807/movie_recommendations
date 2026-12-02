from apps.movies.infra.persistence.database.movie.movie import MovieRow
from apps.movies.infra.persistence.database.movie_vector.movie_vector import (
    MovieVectorRow,
)
from apps.reviews.infra.persistence.database.review.review import ReviewRow
from apps.shared.infra.persistence.database.base import Base
from apps.users.infra.persistence.database.telegram_account.telegram_account import (
    TelegramAccountRow,
)
from apps.users.infra.persistence.database.user.user import UserRow
from apps.watchlists.infra.persistence.database.text_import.text_import import (
    TextImportRow,
)
from apps.watchlists.infra.persistence.database.watchlist_entry.watchlist_entry import (
    WatchlistEntryRow,
)


def init_all_mappers() -> list[type[Base]]:
    return [
        MovieRow,
        MovieVectorRow,
        UserRow,
        ReviewRow,
        TelegramAccountRow,
        WatchlistEntryRow,
        TextImportRow,
    ]
