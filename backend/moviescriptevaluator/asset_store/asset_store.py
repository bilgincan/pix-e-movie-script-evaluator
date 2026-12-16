from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from moviescriptevaluator.models import AssetMetaData

@dataclass
class AssetStoreSearchResult:
    asset_id: str
    asset_name: str
    asset_type: str
    score: float
    description: str
    thumbnail_url: str

    def __init__(self, asset_id: str, asset_name: str, asset_type: str, score: float = 0.0, description: str = "", thumbnail_url: str = ""):
        self.asset_id = asset_id
        self.asset_name = asset_name
        self.asset_type = asset_type
        self.score = score
        self.description = description
        self.thumbnail_url = thumbnail_url

    def to_asset_meta_data(self):
        return AssetMetaData(
            asset_id=self.asset_id,
            asset_name=self.asset_name,
            asset_type=self.asset_type,
            description=self.description
        )

class AssetStore(ABC):
    def __init__(self):
        pass

    @abstractmethod
    def get_info_about_asset(self, asset_id):
        pass

    @abstractmethod
    def search_asset_by_keyword(self, keyword,
        asset_type: str = "all",
        limit: int = 20,
        min_score: Optional[float] = None) -> list[AssetStoreSearchResult]:
        pass

    @abstractmethod
    def download_asset_by_url(self, download_link) -> dict:
        pass

