from workshop_agent.navigator.base import ScopeItem


class LiveNavigator:
    """Live SAP Process Navigator API client (not wired yet).

    Same two methods as OfflineNavigator, so nothing else changes when this
    is implemented. Set NAVIGATOR_URL (and NAVIGATOR_TOKEN) to switch to it.
    """

    def __init__(self, base_url: str, token: str = ""):
        self.base_url = base_url.rstrip("/")
        self.token = token

    def get_scope_item(self, item_id: str) -> ScopeItem | None:
        raise NotImplementedError("Live Process Navigator API is not implemented yet")

    def list_scope_items(self) -> list[ScopeItem]:
        raise NotImplementedError("Live Process Navigator API is not implemented yet")