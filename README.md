# MP3 Downloader

Un'applicazione desktop autonomo per scaricare musica da YouTube, SoundCloud, Vimeo e molti altri siti (tramite yt-dlp) in formato MP3.

---

## Caratteristiche

- **100% autonomo** — Include Python, yt-dlp e FFmpeg incorporati. **Nessuna installazione esterna richiesta.**
- **Download intelligente** — Video singoli, playlist intere e ZIP di più video
- **Retry automatico** — Gestisce errori di rete, limiti di velocità e timeout
- **Playlist complete** — Supporto cookie da browser (Chrome, Edge, Firefox, Brave, Opera) o file `cookies.txt` per video privati/limitati per età
- **Pannello Admin** — Stato sistema, aggiornamento yt-dlp, visualizzazione log
- **Impostazioni persistenti** — Cartella destinazione, bitrate preferito, cookie
- **Windows-native** — Installer NSIS con installer automatico della cartella `~/Music/YouTube MP3`

---

## Installazione Windows

1. **Scarica l'installer** dalla [Release più recente](https://github.com/doughabriel/mp3-downloader/releases/latest)
2. **Esegui `MP3 Downloader_0.1.0_x64-setup.exe`**
3. **Se Windows SmartScreen blocca:** Clicca **"Ulteriori informazioni"** → **"Esegui comunque"**
4. Avvia l'app dal menu Start o dal desktop

> 🔐 **Nota di sicurezza:** L'applicazione è firmata con certificato auto-firmato per lo sviluppo. Per uso produttivo, si consiglia un certificato EV Code Signing.

---

## Utilizzo

1. Avvia l'app
2. Inserisci un URL (video, playlist, o lista di URL separati da newline)
3. Scegli il bitrate (128k, 192k, 256k, 320k)
4. Clicca **Scarica**
5. I file MP3 vengono salvati in `~/Music/YouTube MP3` (configurabile in Impostazioni)

---

## Playlist private / Video con restrizioni

Per scaricare playlist private o video con restrizione d'età:

1. **Metodo browser:** Vai in Impostazioni → Cookie → Seleziona il tuo browser (Chrome, Edge, Firefox, ecc.)
2. **Metodo file:** Genera un file `cookies.txt` con l'estensione "Get cookies.txt LOCALLY" (o `yt-dlp --cookies-from-browser edge cookies.txt`) e indicane il percorso in Impostazioni

> Solo le impostazioni **Desktop/Locale** supportano i cookie. La modalità Web pubblica non espone mai i cookie personali.

---

## Pannello Admin (Desktop/Locale)

Accessibile da `http://127.0.0.1:5173` → **Accedi all'area Admin**

- **Stato sistema** — Versione yt-dlp, cookie configurati, modalità app
- **Aggiorna yt-dlp** — Aggiorna manualmente il downloader
- **Log** — Visualizza e copia i log di sistema (filtrabili per parola chiave)

---

## Sviluppo (se vuoi compilare da sorgente)

### Prerequisiti
- Visual Studio Build Tools (C++ x64)
- Python 3.14+
- Node.js 24+
- yt-dlp, FFmpeg

### Build
```bash
# Installa dipendenze
npm install

# Inizializza Tauri (una tantum)
npm run tauri init

# Compila Windows
npm run tauri build

# L'eseguibile sarà in ./src-tauri/target/release/bundle/nsis/
```

---

## Licenza

MIT License — Vedi [LICENSE](LICENSE) per dettagli.

---

## Supporto

- [Issues](https://github.com/doughabriel/mp3-downloader/issues)
- [Discussioni](https://github.com/doughabriel/mp3-downloader/discussions)

---

**© 2026 MP3 Downloader — Realizzato con Tauri, yt-dlp e FFmpeg**