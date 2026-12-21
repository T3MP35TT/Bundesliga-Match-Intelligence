# Player portrait sources and licences

The player profile initially supports four exact OpenLigaDB display-name aliases observed in the 2025/26 Bundesliga scorer list. These photographs are an independent Wikimedia Commons enrichment; OpenLigaDB does not provide the portraits.

| OpenLigaDB display name | Matched player | Image author / credit | Licence | Source |
|---|---|---|---|---|
| `H. Kane` | Harry Kane | Werner100359 (cropped by DvTor8303) | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:FC_Red_Bull_Salzburg_gegen_Bayern_M%C3%BCnchen_(2025-01-06_Testspiel)_16_(cropped).jpg |
| `D. Undav` | Deniz Undav | Jeollo (VfB-exklusiv.de) | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Deniz_undav.jpg |
| `P. Schick` | Patrik Schick | Dave Berghoff | CC0 1.0 | https://commons.wikimedia.org/wiki/File:Patrik_Schick,_2024.jpg |
| `S. Guirassy` | Serhou Guirassy | Fédération Guinéenne Football | Public Domain Mark | https://commons.wikimedia.org/wiki/File:Serhou_Guirassy_2024_2_(cropped).jpg |

The UI displays the source page and licence beside each matched portrait. Exact, case-insensitive alias matching is intentional: no fuzzy matching is performed. Players without a verified entry display a neutral “No verified portrait is mapped” message. Add new players only after verifying both identity and the Commons file's licence on its source page.

The image links are served by Wikimedia Commons thumbnails at render time; this feature does not download or store copies, call OpenLigaDB, alter PostgreSQL, or require a schema migration.
