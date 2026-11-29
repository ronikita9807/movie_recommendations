import csv
from pathlib import Path

from apps.movies.core.domain.movie import Movie


class MoviesDataService:
    def __init__(self, csv_path: Path) -> None:
        self._csv_path = csv_path

    def get_movies_data(self) -> list[Movie]:
        # newline="" lets the csv module handle line breaks inside quoted plots
        with self._csv_path.open(newline="", encoding="utf-8") as csv_file:
            reader = csv.reader(csv_file)
            next(reader)  # header
            movies = []
            for raw_row in reader:
                # Hundreds of values carry stray spaces, NBSPs or \r\n at the edges
                # (" Cast Away"), which break exact and prefix title search.
                row = [value.strip() for value in raw_row]
                movies.append(
                    Movie(
                        release_year=int(row[0]),
                        title=row[1],
                        origin=row[2],
                        director=row[3],
                        cast=row[4],
                        genre=row[5],
                        wiki_page=row[6],
                        plot=row[7],
                    )
                )
            return movies
