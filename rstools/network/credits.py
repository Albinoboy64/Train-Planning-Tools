"""The credit the network view shows in its bottom left corner for the map data it draws now, as the OpenStreetMap and
Ordnance Survey terms ask (every source is credited in full under Help > Third-party software)."""
from __future__ import annotations

from typing import List

OSM = "© OpenStreetMap contributors"
OS = "Contains OS data © Crown copyright and database right"
OSM_OVERLAYS = ("electric",)        # overlays drawn from OpenStreetMap (rstools.network.overlays.SOURCE)


def map_credit(tracks: str, overlay_source: str = "", background: bool = False) -> List[str]:
    """The credit lines for what is drawn: OpenStreetMap's when every track round the view is drawn (`tracks` is
    'tracks': the tracks Network Rail's model leaves out, and the signals and platforms, come from it) or an overlay
    made from it is shown; Ordnance Survey's when the background map (OS Open Zoomstack) is under the network."""
    lines = []
    if tracks == "tracks" or overlay_source in OSM_OVERLAYS:
        lines.append(OSM)
    if background:
        lines.append(OS)
    return lines
