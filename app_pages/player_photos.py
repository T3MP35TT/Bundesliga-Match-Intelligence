"""Curated Wikimedia Commons portraits for exact OpenLigaDB scorer aliases.

Only exact display-name aliases and their known club are accepted. No fuzzy matching.
"""
from __future__ import annotations

PLAYER_PHOTOS: dict[str, dict[str, str]] = {
    "h. kane": {
        "full_name": "Harry Kane",
        "team_name": "FC Bayern München",
        "image_url": "https://thumb.wikimedia.org/wikipedia/commons/thumb/9/97/FC_Red_Bull_Salzburg_gegen_Bayern_M%C3%BCnchen_%282025-01-06_Testspiel%29_16_%28cropped%29.jpg/500px-FC_Red_Bull_Salzburg_gegen_Bayern_M%C3%BCnchen_%282025-01-06_Testspiel%29_16_%28cropped%29.jpg",
        "source_url": "https://commons.wikimedia.org/wiki/File:FC_Red_Bull_Salzburg_gegen_Bayern_M%C3%BCnchen_(2025-01-06_Testspiel)_16_(cropped).jpg",
        "credit": "Werner100359 (cropped by DvTor8303)",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    },
    "d. undav": {
        "full_name": "Deniz Undav",
        "team_name": "VfB Stuttgart",
        "image_url": "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a5/Deniz_undav.jpg/500px-Deniz_undav.jpg",
        "source_url": "https://commons.wikimedia.org/wiki/File:Deniz_undav.jpg",
        "credit": "Jeollo (VfB-exklusiv.de)",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    },
    "p. schick": {
        "full_name": "Patrik Schick",
        "team_name": "Bayer 04 Leverkusen",
        "image_url": "https://thumb.wikimedia.org/wikipedia/commons/thumb/1/10/Patrik_Schick%2C_2024.jpg/500px-Patrik_Schick%2C_2024.jpg",
        "source_url": "https://commons.wikimedia.org/wiki/File:Patrik_Schick,_2024.jpg",
        "credit": "Dave Berghoff",
        "license": "CC0 1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    },
    "s. guirassy": {
        "full_name": "Serhou Guirassy",
        "team_name": "Borussia Dortmund",
        "image_url": "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/8d/Serhou_Guirassy_2024_2_%28cropped%29.jpg/500px-Serhou_Guirassy_2024_2_%28cropped%29.jpg",
        "source_url": "https://commons.wikimedia.org/wiki/File:Serhou_Guirassy_2024_2_(cropped).jpg",
        "credit": "Fédération Guinéenne Football",
        "license": "Public Domain Mark",
        "license_url": "https://creativecommons.org/publicdomain/mark/1.0/",
    },
}


def find_player_photo(player_name: str | None) -> dict[str, str] | None:
    """Return a curated photo only for an exact, case-insensitive alias."""
    if not player_name:
        return None
    key = " ".join(str(player_name).split()).casefold()
    photo = PLAYER_PHOTOS.get(key)
    return dict(photo) if photo else None
