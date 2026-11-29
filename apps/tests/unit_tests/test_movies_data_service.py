from pathlib import Path

from apps.movies.core.service.data_service import MoviesDataService

HEADER = "Release Year,Title,Origin/Ethnicity,Director,Cast,Genre,Wiki Page,Plot\n"


def test_get_movies_data_strips_surrounding_whitespace(tmp_path: Path) -> None:
    csv_path = tmp_path / "movies.csv"
    csv_path.write_text(
        HEADER + '2000, Cast Away,American,\xa0Robert Zemeckis,"Tom Hanks\r\n",'
        'drama ,https://en.wikipedia.org/wiki/Cast_Away,"\r\nA man is stranded. "\n',
        encoding="utf-8",
    )

    [movie] = MoviesDataService(csv_path).get_movies_data()

    assert movie.title == "Cast Away"
    assert movie.director == "Robert Zemeckis"
    assert movie.cast == "Tom Hanks"
    assert movie.genre == "drama"
    assert movie.plot == "A man is stranded."


def test_get_movies_data_keeps_line_breaks_inside_quoted_values(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "movies.csv"
    csv_path.write_text(
        HEADER + '1997,Titanic,American,James Cameron,"Leonardo DiCaprio\r\nKate '
        'Winslet",drama,https://w/Titanic,"Line one.\nLine two."\n',
        encoding="utf-8",
    )

    [movie] = MoviesDataService(csv_path).get_movies_data()

    assert movie.cast == "Leonardo DiCaprio\r\nKate Winslet"
    assert movie.plot == "Line one.\nLine two."
