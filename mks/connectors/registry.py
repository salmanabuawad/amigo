from __future__ import annotations

from ..models import SourceType
from .data import FilesConnector, ManualConnector, OpenDataConnector, RestApiConnector
from .web import UrlConnector, WebsiteSectionConnector

CONNECTORS = {
    SourceType.url: UrlConnector(),
    SourceType.website_section: WebsiteSectionConnector(),
    SourceType.files: FilesConnector(),
    SourceType.internal_documents: FilesConnector(allow_urls=True),
    SourceType.rest_api: RestApiConnector(),
    SourceType.open_data: OpenDataConnector(),
    SourceType.manual: ManualConnector(),
}


def get_connector(t: SourceType):
    return CONNECTORS[SourceType(t)]
