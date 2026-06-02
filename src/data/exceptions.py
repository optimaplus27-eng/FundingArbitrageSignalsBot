"""Data layer exceptions."""


class DataSourceError(Exception):
    """Raised when a single data source (REST/WS/Web) fails."""