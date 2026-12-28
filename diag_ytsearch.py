import yt_dlp
opts = {'quiet': True, 'extract_flat': True, 'skip_download': True,
        'default_search': 'ytsearch', 'socket_timeout': 15, 'retries': 1,
        'noprogress': True}
with yt_dlp.YoutubeDL(opts) as ydl:
    # The matcher passes the raw query "Blinding Lights The Weeknd".
    # Does yt-dlp treat a bare string as a search? Try the prefixed form too.
    for url in ["Blinding Lights The Weeknd", "ytsearch5:Blinding Lights The Weeknd"]:
        try:
            info = ydl.extract_info(url, download=False) or {}
            entries = info.get('entries') or []
            print(f"{url!r}: entries={len(entries)}")
            if entries:
                print("   first:", entries[0].get('id'), entries[0].get('title'))
        except Exception as ex:
            print(f"{url!r}: ERROR {type(ex).__name__}: {str(ex)[:200]}")
