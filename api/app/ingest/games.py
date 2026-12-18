"""The games the data covers: Steam app id -> the name we expect Steam to report.

Chosen for frequent patches, many reviews and famous turnarounds (Cyberpunk 2077, No Man's
Sky). The fetcher checks each name against Steam, so a wrong id shows up at once.
"""

from __future__ import annotations

import re

GAMES: dict[int, str] = {
    2694490: "Path of Exile 2",
    553850: "Helldivers 2",
    1086940: "Baldur's Gate 3",
    1091500: "Cyberpunk 2077",
    275850: "No Man's Sky",
    730: "Counter-Strike 2",
    570: "Dota 2",
    1623730: "Palworld",
    892970: "Valheim",
    1145350: "Hades II",
    2379780: "Balatro",
    413150: "Stardew Valley",
    526870: "Satisfactory",
    548430: "Deep Rock Galactic",
    2767030: "Marvel Rivals",
    2246340: "Monster Hunter Wilds",
    1716740: "Starfield",
    230410: "Warframe",
    1966720: "Lethal Company",
    427520: "Factorio",
}


def normalize(name: str) -> str:
    """Letters and digits only, lower case: 'HELLDIVERS™ 2' and 'Helldivers 2' agree."""
    return re.sub(r"[^0-9a-z]", "", name.casefold())


def same_name(steam_name: str, expected: str) -> bool:
    return normalize(steam_name) == normalize(expected)
