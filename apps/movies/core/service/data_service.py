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
            return [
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
                for row in reader
            ]
