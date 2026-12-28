import yt_dlp, urllib.error, json
url="https://www.youtube.com/watch?v=4NRXx6U8ABQ"
opts = {
    'quiet': True,
    'no_warnings': True,
    'noprogress': True,
    'format': 'bestaudio/best',
    'outtmpl': 'test.%(ext)s',
    'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}],
}
with yt_dlp.YoutubeDL(opts) as ydl:
    info = ydl.extract_info(url, download=False)
    print("formats:", [f.get('format_id') for f in info.get('formats', [])[:10]])
    print("requested formats:", ydl.params['format'])
