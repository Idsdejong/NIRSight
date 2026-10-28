"""Small widgets shared by the header and the tabs, styled only through ``app.theme``.

A widget that renders a view has ``update_view(view)``, which returns at once when the view
equals the last one, so a snapshot tick that changes nothing costs nothing. Widgets send user
actions as commands through a ``submit`` callable they were given, or as Qt signals.
"""
