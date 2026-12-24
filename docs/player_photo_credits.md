# Player portrait sources and attribution

The Player Statistics pages use locally stored player portraits from API-Football / API-Sports. The collector stores each image under `images/players/` and records the API player ID, image URL, provider, and verified project player/team/league/season aliases in `images/players/manifest.json`.

The all-season collector covers the player directory represented by non-own-goal scorers and the project goalkeeper/captain reference files for both `bl1` and `bl2`, seasons 2010/11 through 2025/26. A portrait is linked to a project player only when the API profile name matches and API-Football's career team history confirms the club and season. Unmatched or ambiguous records remain without a portrait; the collector does not guess.

API-Football may not have a profile or usable portrait for every player. The collector therefore reports unresolved entries in `images/players/unmatched_players_all_seasons.csv` rather than substituting an unrelated image. Existing image files are retained during collection.

API-Football player images are provider content, not automatically public-domain or Creative Commons assets. Review the provider's current documentation and terms before redistributing images outside this educational project:

- API documentation: https://www.api-football.com/documentation-v3
- Provider terms: https://www.api-football.com/terms

The dashboard reads local files and the manifest; it does not download portraits while rendering a page.
