"""A test double for the bridge's ProPresenter client.

Mirrors the public interface of now_playing_bridge.ProPresenter so the
unit tests (test_now_playing_bridge.py) — and anything else that wants a
dry run — can stand in for a real ProPresenter. It records every call in
``.events`` and touches no network or files; create_message() appends to
its in-memory message list the way the real API would.

Standard library only, like the bridge itself.
"""

import sys
import urllib.error


class FakeProPresenter:
    """In-memory stand-in for ProPresenter (no network, no files).

    reachable=False simulates ProPresenter being off or the port being
    wrong: messages()/themes()/resolve_message() then raise the same
    URLError the real client would.
    """

    def __init__(self, cfg=None, reachable=True, theme_groups=None,
                 messages=None):
        self.cfg = cfg or {}
        self.reachable = reachable
        self.events = []
        self._theme_groups = theme_groups if theme_groups is not None else [
            {"id": {"uuid": "fake-group-1", "name": "Group", "index": 0},
             "themes": [{"id": {"uuid": "fake-theme-1",
                                "name": "Default Theme", "index": 0},
                         "slides": []}],
             "groups": []},
        ]
        self._messages = messages if messages is not None else []
        self.message_id = None

    # ---- the same surface as now_playing_bridge.ProPresenter --------

    def resolve_message(self):
        self.events.append(("resolve_message",))
        self._require_reachable()
        wanted = self.cfg.get("message_name", "Now Playing")
        for entry in self._messages:
            ident = entry.get("id") or {}
            if ident.get("name") == wanted:
                self.message_id = ident.get("uuid") or ident.get("name")
                return
        names = [(e.get("id") or {}).get("name") for e in self._messages]
        sys.exit(f"No ProPresenter message named '{wanted}'. Messages "
                 f"found: {names}.")

    def messages(self):
        self.events.append(("messages",))
        self._require_reachable()
        return self._messages

    def themes(self):
        self.events.append(("themes",))
        self._require_reachable()
        return self._theme_groups

    def create_message(self, name, base_string, tokens, theme, index=0):
        self.events.append(("create_message", name, base_string, tokens,
                            theme, index))
        self._require_reachable()
        self._messages.append({
            "id": {"uuid": f"fake-message-{len(self._messages) + 1}",
                   "name": name, "index": index},
            "message": base_string,
            "tokens": tokens,
            "theme": theme,
            "visible_on_network": True,
            "is_active": False,
        })

    def show(self, title, artist):
        self.events.append(("show", title, artist))

    def hide(self):
        self.events.append(("hide",))

    # ---- helpers for tests -------------------------------------------

    def _require_reachable(self):
        if not self.reachable:
            raise urllib.error.URLError(
                "simulated: ProPresenter unreachable")

    def calls(self, kind):
        """All recorded events of one kind, e.g. pro.calls("hide")."""
        return [e for e in self.events if e[0] == kind]
