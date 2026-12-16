import dataclasses
import hashlib
import os
from typing import Optional
from urllib.parse import urlparse

import requests

from moviescriptevaluator.asset_store.asset_store import AssetStore, AssetStoreSearchResult


class PolyhavenError(Exception):
    """Raised when the Poly Haven API returns an error or unexpected data."""

@dataclasses.dataclass
class SearchResult:
    slug: str
    score: float
    thumbnail_url: str

    @staticmethod
    def to_asset_store_search_result(asset_data: dict) -> AssetStoreSearchResult:
        asset_store_result = AssetStoreSearchResult(
            asset_id=asset_data.get("slug", ""),
            asset_name=asset_data.get("name", ""),
            score=asset_data.get("score", 0.0),
            thumbnail_url=asset_data.get("thumbnail_url", ""),
            asset_type=asset_data.get("type", ""),
            description=asset_data.get("description", ""),
        )

        return asset_store_result

@dataclasses.dataclass
class PolyHavenAssetSearchResult:
    query: str
    type: str
    model: str
    minScore: float
    hybrid: bool
    keywordMatches: int
    total: int
    considered: int
    results: list[SearchResult]

    def __init__(self, dict):
        self.query = dict.get("query")
        self.type = dict.get("type")
        self.model = dict.get("model")
        self.minScore = dict.get("minScore")
        self.hybrid = dict.get("hybrid")
        self.keywordMatches = dict.get("keywordMatches")
        self.total = dict.get("total")
        self.considered = dict.get("considered")
        self.results = [SearchResult(**result) for result in dict.get("results", [])]


class Polyhaven(AssetStore):
    """Client for the public Poly Haven API (https://api.polyhaven.com).

    Docs / spec: https://api.polyhaven.com/api-docs/swagger.json
    """

    BASE_URL = "https://api.polyhaven.com"
    ASSET_TYPES = ("hdris", "textures", "models", "all")

    def __init__(
        self,
        download_dir: str = "downloads/polyhaven",
        user_agent: str = "MovieScriptEvaluator/1.0",
        timeout: float = 30.0,
        session: Optional[requests.Session] = None,
    ):
        self.download_dir = download_dir
        self.timeout = timeout
        self.session = session or requests.Session()
        # Poly Haven asks API users to send an identifying User-Agent.
        self.session.headers.update({"User-Agent": user_agent})

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _get(self, path: str, params: Optional[dict] = None):
        url = f"{self.BASE_URL}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise PolyhavenError(f"Request to {url} failed: {exc}") from exc

        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "?")
            raise PolyhavenError(f"Rate limited by Poly Haven, retry after {retry}s")
        if response.status_code == 404:
            raise PolyhavenError(f"Not found: {url}")
        if not response.ok:
            raise PolyhavenError(
                f"Poly Haven returned {response.status_code} for {url}: {response.text[:200]}"
            )
        return response.json()

    # ------------------------------------------------------------------ #
    # AssetStore interface
    # ------------------------------------------------------------------ #
    def search_asset_by_keyword(
        self,
        keyword,
        asset_type: str = "all",
        limit: int = 20,
        min_score: Optional[float] = None,
    ) -> list[AssetStoreSearchResult]:
        """Search assets by free text.

        Uses GET /search (hybrid keyword + semantic search). If that endpoint
        is unavailable (503), falls back to filtering GET /assets locally on
        name, tags and categories.

        Returns a dict keyed by asset slug:
            {"brick_wall_001": {"score": 0.82, ...asset fields...}, ...}
        """
        if not keyword or not str(keyword).strip():
            raise ValueError("keyword must be a non-empty string")
        if asset_type not in self.ASSET_TYPES:
            raise ValueError(f"asset_type must be one of {self.ASSET_TYPES}")

        keyword = str(keyword).strip()[:100]  # API limit: 100 chars
        params = {"q": keyword, "t": asset_type, "limit": limit}
        if min_score is not None:
            params["min"] = min_score

        try:
            data = self._get("/search", params=params)
            hits = data.get("results", [])
        except PolyhavenError as exc:
            if "503" not in str(exc):
                raise
            search_results = self._search_locally(keyword, asset_type, limit)
            results = []

            for asset_data in search_results:
                results.append(SearchResult.to_asset_store_search_result(asset_data))

        if not hits:
            return []

        results = []
        for hit in hits:
            info = self.get_info_about_asset(asset_id=hit["slug"])
            asset_store_search_result: AssetStoreSearchResult = AssetStoreSearchResult(
                asset_id=hit["slug"],
                score=hit["score"],
                thumbnail_url=info["thumbnail_url"],
                asset_name=info["name"],
                asset_type=", ".join(info["tags"])
            )

            results.append(asset_store_search_result)

        return results

    def download_asset_by_url(
        self,
        download_link,
        destination: Optional[str] = None,
        expected_md5: Optional[str] = None,
    ) -> dict:
        """Download a file from a Poly Haven download URL (as returned by
        GET /files/{id}, e.g. https://dl.polyhaven.org/file/...).

        Returns {"url", "path", "size", "md5"}.
        """
        parsed = urlparse(download_link)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"Invalid download URL: {download_link}")

        if destination is None:
            filename = os.path.basename(parsed.path) or "polyhaven_asset"
            destination = os.path.join(self.download_dir, filename)
        os.makedirs(os.path.dirname(os.path.abspath(destination)), exist_ok=True)

        md5 = hashlib.md5()
        size = 0
        tmp_path = destination + ".part"
        try:
            with self.session.get(download_link, stream=True, timeout=self.timeout) as r:
                r.raise_for_status()
                with open(tmp_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                            md5.update(chunk)
                            size += len(chunk)
        except requests.RequestException as exc:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise PolyhavenError(f"Download of {download_link} failed: {exc}") from exc

        digest = md5.hexdigest()
        if expected_md5 and digest != expected_md5:
            os.remove(tmp_path)
            raise PolyhavenError(
                f"MD5 mismatch for {download_link}: expected {expected_md5}, got {digest}"
            )

        os.replace(tmp_path, destination)
        return {"url": download_link, "path": destination, "size": size, "md5": digest}

    def get_info_about_asset(self, asset_id) -> dict:
        """Metadata for one asset (GET /info/{id}): name, type, tags,
        categories, authors, max_resolution, thumbnail_url, ..."""
        if not asset_id:
            raise ValueError("asset_id must be provided")
        return self._get(f"/info/{asset_id}")

    # ------------------------------------------------------------------ #
    # Extra helpers (not part of AssetStore, but needed to get a link)
    # ------------------------------------------------------------------ #
    def get_files_of_asset(self, asset_id) -> dict:
        """File tree of an asset (GET /files/{id}), grouped by
        format/map -> resolution -> extension -> {url, md5, size}."""
        return self._get(f"/files/{asset_id}")

    def get_download_info(
        self,
        asset_id,
        resolution: str = "1k",
        file_format: Optional[str] = None,
    ) -> dict:
        """Pick one downloadable file for an asset.

        Defaults: HDRIs -> 'hdri'/'hdr', models -> 'gltf', textures -> 'blend'.
        Returns the file object {"url", "md5", "size", ...}.
        """
        files = self.get_files_of_asset(asset_id)

        defaults = [("hdri", "hdr"), ("hdri", "exr"), ("gltf", "gltf"),
                    ("blend", "blend"), ("fbx", "fbx")]
        candidates = (
            [(file_format, file_format)] + [d for d in defaults if d[0] == file_format]
            if file_format
            else defaults
        )

        for group, ext in candidates:
            by_res = files.get(group, {})
            entry = by_res.get(resolution, {}).get(ext)
            if entry and "url" in entry:
                return entry

        raise PolyhavenError(
            f"No file for asset '{asset_id}' with resolution '{resolution}' "
            f"and format '{file_format}'. Available groups: {list(files)}"
        )

    def download_asset(self, asset_id, resolution: str = "1k",
                       file_format: Optional[str] = None) -> dict:
        """Convenience: resolve the URL for an asset and download it."""
        entry = self.get_download_info(asset_id, resolution, file_format)
        return self.download_asset_by_url(entry["url"], expected_md5=entry.get("md5"))

    def _search_locally(self, keyword: str, asset_type: str, limit: int) -> dict:
        assets = self._get("/assets", params={"type": asset_type})
        terms = keyword.lower().split()
        results = {}
        for slug, asset in assets.items():
            haystack = " ".join(
                [slug, asset.get("name", "")]
                + asset.get("tags", [])
                + asset.get("categories", [])
            ).lower()
            if all(term in haystack for term in terms):
                results[slug] = {"score": None, **asset}
                if len(results) >= limit:
                    break
        return results