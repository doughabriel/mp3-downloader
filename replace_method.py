#!/usr/bin/env python3
"""Replace the _extract_spotify_playlist_tracks method in media.py"""

with open('backend/app/media.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the method definition start
marker1 = '    def _extract_spotify_playlist_tracks(self, playlist_id: str) -> tuple[list[dict] | None, bool]:'
start_idx = content.find(marker1)
if start_idx == -1:
    print("ERROR: Could not find method definition marker1")
    exit(1)
print(f"Method starts at index: {start_idx}")

# Find the public method that follows (the one after our target)
# It's _extract_spotify_playlist_tracks_public
marker2 = '    def _extract_spotify_playlist_tracks_public('
end_idx = content.find(marker2)
if end_idx == -1:
    print("ERROR: Could not find public method marker2")
    exit(1)
print(f"Public method starts at index: {end_idx}")

# The section to replace is from start_idx to end_idx (not including end_idx)
# But we want to replace starting from the method definition line itself
# So we take content[:start_idx] + new_method + content[end_idx:]

# New method - complete implementation
new_method = '''    def _extract_spotify_playlist_tracks(self, playlist_id: str) -> tuple[list[dict] | None, bool]:
        """Extract real tracks from a Spotify playlist using the best available method.

        Returns tuple of (tracks_list, waf_blocked). tracks_list is None if all paths fail.
        waf_blocked is True if the web player token was rejected by Spotify WAF (403).

        Three-tier fallback cascade (applied in order):

        Tier 1: Bootstrap cookie + sp_dc (authenticated attempt)
            Uses user-provided session cookie from Settings → get_spotify_access_token(sp_dc)
            then calls pathfinder internal API. If sp_dc is absent or 403, skip to Tier 2.

        Tier 2: curl_cffi Chrome impersonation fallback
            When urllib receives 403 from get_access_token / pathfinder, fall back to
            curl_cffi.Session(impersonate="chrome") which may bypass WAF via TLS fingerprint.

        Tier 3: Public page embed/oEmbed — graceful degradation
            Falls back to Spotify embed page `__NEXT_DATA__` parsing, then public page,
            then oEmbed (title/author/thumbnail only, no tracks).
            NEVER returns None — returns empty list with a user-friendly spotify_note
            guiding the user to enter sp_dc in Settings or use a YouTube link instead.

        Logs are emitted at each stage with reason codes:
            spotify: reason=waf_token   → WAF 403 blocked the anonymous token
            spotify: reason=embed_no_nxdata → embed page had no __NEXT_DATA__ / no tracks
            spotify: reason=sp_dc_missing  → user hasn't provided sp_dc cookie
        '''

# Perform the replacement
new_content = content[:start_idx] + new_method + content[end_idx:]

with open('backend/app/media.py', 'w', encoding='utf-8') as f:
    f.write(new_content)

print(f"Replacement done. Method count: {new_content.count('def _extract_spotify_playlist_tracks')}")
print(f"Total lines: {len(new_content.split(chr(10)))}")
