from abc import ABC, abstractmethod
from typing import Iterator

from config.settings import Settings
from storage.models import Lead


class BaseSource(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def fetch(self, settings: Settings) -> Iterator[Lead]: ...
