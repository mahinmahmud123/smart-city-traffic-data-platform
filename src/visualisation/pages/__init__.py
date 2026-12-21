"""Page renderers for the eight-page SCTP Intelligence Console."""

from src.visualisation.pages.api_explorer import page_api_explorer
from src.visualisation.pages.discovery import page_semantic_discovery
from src.visualisation.pages.graph import page_mobility_graph
from src.visualisation.pages.overview import page_overview
from src.visualisation.pages.products import page_products
from src.visualisation.pages.quality import page_quality_performance
from src.visualisation.pages.streaming import page_streaming
from src.visualisation.pages.traffic import page_traffic

__all__ = [
    "page_api_explorer",
    "page_mobility_graph",
    "page_overview",
    "page_products",
    "page_quality_performance",
    "page_semantic_discovery",
    "page_streaming",
    "page_traffic",
]
