import yt_dlp, urllib.error, json
url="https://www.youtube.com/watch?v=4NRXx6U8ABQ"
# Try explicit audio-only format selection
opts = {
    'quiet': True,
    'no_warnings': True,
    'noprogress': True,
    'format': 'bestaudio',  # simplified
    'outtmpl': 'test.%(ext)s',
    'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}],
}
with yt_dlp.YoutubeDL(opts) as ydl:
    info = ydl.extract_info(url, download=False)
    print("formats:", [f.get('format_id') for f in info.get('formats', [])[:10]])
    print("requested formats:", ydl.params['format'])
    # Try actual download
    try:
        ydl.download([url])
        print("Download successful")
    except Exception as e:
        print(f"Download failed: {e}")
EOF
"C:/Users/gabri/AppData/Local/Programs/Python/Python314/python.exe" /c/Users/gabri/Documents/projects/mp3-downloader/debug_format2.py