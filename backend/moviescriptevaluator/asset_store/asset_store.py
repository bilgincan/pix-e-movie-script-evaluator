from abc import ABC, abstractmethod


class AssetStore(ABC):
    def __init__(self):
        pass

    @abstractmethod
    def get_info_about_asset(self, asset_id):
        pass

    @abstractmethod
    def search_asset_by_keyword(self, keyword) -> dict:
        pass

    @abstractmethod
    def download_asset_by_url(self, download_link) -> dict:
        pass

