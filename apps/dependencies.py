from collections.abc import Callable

from dependency_injector import containers, providers

from apps.movies.core.service.catalog_import_service import CatalogImportService
from apps.movies.core.service.catalog_lookup_service import CatalogLookupService
from apps.movies.core.service.catalog_sync_service import CatalogSyncService
from apps.movies.core.service.data_service import MoviesDataService
from apps.movies.core.service.movie_vectors_generation_service import (
    MovieVectorsGenerationService,
)
from apps.movies.core.service.movies_save_service import MoviesSaveService
from apps.movies.core.service.search_movie_by_description_service import (
    SearchMovieByDescriptionService,
)
from apps.movies.core.service.search_movie_by_name_service import (
    SearchMovieByNameService,
)
from apps.movies.core.service.vectorization_job import VectorizationJob
from apps.movies.infra.catalog.tmdb_catalog_source import (
    create_tmdb_catalog_source,
)
from apps.movies.infra.embeddings.fastembed_vectorizer import (
    create_fastembed_vectorizer,
)
from apps.movies.infra.persistence.database.movie.sql_movies_repo import (
    PostgreSQLMoviesRepository,
)
from apps.movies.infra.persistence.database.movie_vector.sql_movie_vectors_repo import (
    PostgreSQLMovieVectorsRepository,
)
from apps.movies.infra.queries.sql_movie_vectors_query_service import (
    PostgreSQLMovieVectorsQueryService,
)
from apps.movies.infra.queries.sql_movies_query_service import (
    PostgreSQLMoviesQueryService,
)
from apps.reviews.core.service.reviews_creation_service import ReviewsCreationService
from apps.reviews.infra.persistence.database.review.sql_reviews_repo import (
    PostgreSQLReviewsRepository,
)
from apps.reviews.infra.queries.sql_reviews_query_service import (
    PostgreSQLReviewsQueryService,
)
from apps.shared.infra.persistence.database.session import DatabaseSessionManager
from apps.shared.settings import get_settings
from apps.users.core.service.telegram_accounts_service import TelegramAccountsService
from apps.users.core.service.users_creation_service import UsersCreationService
from apps.users.infra.persistence.database.telegram_account.sql_telegram_accounts_repo import (  # noqa: E501
    PostgreSQLTelegramAccountsRepository,
)
from apps.users.infra.persistence.database.user.sql_users_repo import (
    PostgreSQLUsersRepository,
)
from apps.users.infra.queries.sql_telegram_accounts_query_service import (
    PostgreSQLTelegramAccountsQueryService,
)
from apps.users.infra.queries.sql_users_query_service import (
    PostgreSQLUsersQueryService,
)
from apps.watchlists.core.service.line_title_extractor import LineTitleExtractor
from apps.watchlists.core.service.watchlist_import_service import (
    WatchlistImportService,
)
from apps.watchlists.core.service.watchlist_service import WatchlistService
from apps.watchlists.infra.extractors.claude_titles import (
    create_claude_client,
    create_claude_title_extractor,
    create_claude_title_resolver,
)
from apps.watchlists.infra.persistence.database.text_import.sql_text_imports_repo import (  # noqa: E501
    PostgreSQLTextImportsRepository,
)
from apps.watchlists.infra.persistence.database.watchlist_entry.sql_watchlist_repo import (  # noqa: E501
    PostgreSQLWatchlistRepository,
)
from apps.watchlists.infra.queries.sql_title_match_query_service import (
    PostgreSQLTitleMatchQueryService,
)
from apps.watchlists.infra.queries.sql_watchlist_query_service import (
    PostgreSQLWatchlistQueryService,
)


def _optional(
    enabled: bool, factory: Callable[[], CatalogLookupService]
) -> CatalogLookupService | None:
    return factory() if enabled else None


class Container(containers.DeclarativeContainer):
    wiring_config = containers.WiringConfiguration(
        modules=[
            "apps.routers.movies",
            "apps.routers.users",
            "apps.routers.reviews",
            "apps.routers.watchlists",
            "apps.routers.telegram",
        ]
    )

    # Provider choice:
    # - ThreadSafeSingleton for objects created lazily on the first request:
    #   endpoints run in a threadpool, and two concurrent first requests must
    #   not build two engines or load the embedding model twice.
    # - Singleton for stateless repositories/services: they hold no session,
    #   the per-request session comes from DatabaseSessionManager.
    settings = providers.Singleton(get_settings)

    db = providers.ThreadSafeSingleton(
        DatabaseSessionManager, url=settings.provided.database_url
    )

    movies_repo = providers.Singleton(PostgreSQLMoviesRepository, session_manager=db)
    movie_vectors_repo = providers.Singleton(
        PostgreSQLMovieVectorsRepository, session_manager=db
    )
    users_repo = providers.Singleton(PostgreSQLUsersRepository, session_manager=db)
    reviews_repo = providers.Singleton(PostgreSQLReviewsRepository, session_manager=db)
    telegram_accounts_repo = providers.Singleton(
        PostgreSQLTelegramAccountsRepository, session_manager=db
    )
    watchlist_repo = providers.Singleton(
        PostgreSQLWatchlistRepository, session_manager=db
    )
    text_imports_repo = providers.Singleton(
        PostgreSQLTextImportsRepository, session_manager=db
    )

    movie_vectors_query_service = providers.Singleton(
        PostgreSQLMovieVectorsQueryService, session_manager=db
    )
    movies_query_service = providers.Singleton(
        PostgreSQLMoviesQueryService, session_manager=db
    )
    users_query_service = providers.Singleton(
        PostgreSQLUsersQueryService, session_manager=db
    )
    reviews_query_service = providers.Singleton(
        PostgreSQLReviewsQueryService, session_manager=db
    )
    telegram_accounts_query_service = providers.Singleton(
        PostgreSQLTelegramAccountsQueryService, session_manager=db
    )
    watchlist_query_service = providers.Singleton(
        PostgreSQLWatchlistQueryService, session_manager=db
    )
    title_match_query_service = providers.Singleton(
        PostgreSQLTitleMatchQueryService, session_manager=db
    )

    movies_data_service = providers.ThreadSafeSingleton(
        MoviesDataService, csv_path=settings.provided.movies_csv_path
    )
    # Built on first use only (CLI import-tmdb): fails there if the token is unset.
    catalog_source = providers.ThreadSafeSingleton(
        create_tmdb_catalog_source,
        token=providers.Callable(
            lambda settings: (
                settings.tmdb_api_token.get_secret_value()
                if settings.tmdb_api_token
                else None
            ),
            settings,
        ),
    )
    vector_representation_service = providers.ThreadSafeSingleton(
        create_fastembed_vectorizer, cache_dir=settings.provided.models_cache_dir
    )

    movies_save_service = providers.Singleton(
        MoviesSaveService,
        movies_repo=movies_repo,
        movie_vectors_repo=movie_vectors_repo,
        movies_data_service=movies_data_service,
        transactions=db,
    )
    movie_vectors_generation_service = providers.Singleton(
        MovieVectorsGenerationService,
        movies_query_service=movies_query_service,
        movie_vectors_repo=movie_vectors_repo,
        vector_representation_service=vector_representation_service,
        transactions=db,
    )
    # One per process: holds the background thread and its state.
    vectorization_job = providers.ThreadSafeSingleton(
        VectorizationJob,
        generation_service_factory=movie_vectors_generation_service.provider,
        movie_vectors_query_service=movie_vectors_query_service,
    )
    search_movie_by_description_service = providers.Singleton(
        SearchMovieByDescriptionService,
        vector_representation_service=vector_representation_service,
        movie_vectors_query_service=movie_vectors_query_service,
        movies_query_service=movies_query_service,
    )
    users_creation_service = providers.Singleton(
        UsersCreationService, users_repo=users_repo, transactions=db
    )
    reviews_creation_service = providers.Singleton(
        ReviewsCreationService, reviews_repo=reviews_repo, transactions=db
    )
    telegram_accounts_service = providers.Singleton(
        TelegramAccountsService,
        telegram_accounts_repo=telegram_accounts_repo,
        users_repo=users_repo,
        transactions=db,
    )
    watchlist_service = providers.Singleton(
        WatchlistService,
        watchlist_repo=watchlist_repo,
        reviews_repo=reviews_repo,
        transactions=db,
    )
    catalog_import_service = providers.Singleton(
        CatalogImportService,
        catalog_source=catalog_source,
        movies_repo=movies_repo,
        movie_vectors_repo=movie_vectors_repo,
        transactions=db,
    )
    catalog_sync_service = providers.Singleton(
        CatalogSyncService,
        catalog_source=catalog_source,
        movies_repo=movies_repo,
        catalog_import_service=catalog_import_service,
        transactions=db,
    )
    # Titles we do not have are looked up in TMDB on demand; needs the token.
    catalog_lookup_enabled = providers.Callable(
        lambda settings: settings.tmdb_api_token is not None, settings
    )
    catalog_lookup_service = providers.Singleton(
        _optional,
        enabled=catalog_lookup_enabled,
        # Factory: called once by the Singleton above, so resetting that one
        # drops the service with its lookup cache.
        factory=providers.Factory(
            CatalogLookupService,
            catalog_source=catalog_source,
            movies_repo=movies_repo,
            catalog_import_service=catalog_import_service,
            transactions=db,
            on_titles_added=vectorization_job.provided.start,
        ).provider,
    )
    search_movie_by_name_service = providers.Singleton(
        SearchMovieByNameService,
        movies_query_service=movies_query_service,
        title_lookup=catalog_lookup_service,
    )
    # None without ANTHROPIC_API_KEY: imports parse the text line by line.
    # None without ANTHROPIC_API_KEY: imports then work without the LLM.
    claude_client = providers.Singleton(
        create_claude_client,
        api_key=providers.Callable(
            lambda settings: (
                settings.anthropic_api_key.get_secret_value()
                if settings.anthropic_api_key
                else None
            ),
            settings,
        ),
    )
    llm_title_extractor = providers.Singleton(
        create_claude_title_extractor,
        client=claude_client,
        model=settings.provided.anthropic_model,
    )
    llm_title_resolver = providers.Singleton(
        create_claude_title_resolver,
        client=claude_client,
        model=settings.provided.anthropic_model,
    )
    watchlist_import_service = providers.Singleton(
        WatchlistImportService,
        llm_extractor=llm_title_extractor,
        line_extractor=providers.Singleton(LineTitleExtractor),
        llm_resolver=llm_title_resolver,
        title_match_query_service=title_match_query_service,
        title_lookup=catalog_lookup_service,
        watchlist_repo=watchlist_repo,
        text_imports_repo=text_imports_repo,
        transactions=db,
        llm_imports_per_day=settings.provided.llm_imports_per_day,
    )
