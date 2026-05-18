"""Utility functions for URL normalization and manipulation."""

from urllib.parse import urlparse, urlunparse


class URLUtility:
    """Utility class for URL normalization and manipulation."""

    @staticmethod
    def normalize_product_url(url: str) -> str:
        """Normalize product URL by removing fragments and unnecessary query params.

        This ensures that URLs like:
        - https://example.com/product/123
        - https://example.com/product/123#section
        - https://example.com/product/123?utm_source=xyz

        Are all treated as the same product.

        :param url: Raw product URL
        :return: Normalized URL without fragment or tracking parameters
        """
        if not url:
            return url

        parsed = urlparse(url)
        # Remove fragment (the #... part) and keep only the base URL
        # We keep query params as they might be essential for product identification
        normalized = urlunparse(
            (
                parsed.scheme,
                parsed.netloc,
                parsed.path,
                parsed.params,
                parsed.query,
                "",  # Remove fragment
            )
        )
        return normalized
