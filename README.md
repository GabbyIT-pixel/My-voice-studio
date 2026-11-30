# MyVoice Studio

![MyVoice Studio: your voice, your song](cover.png)

**Your voice. Your song.** MyVoice Studio is a free music studio for singers and artists. Describe a song and AI makes it with vocals and instruments, or make it yourself with **your own voice**: beat maker, lyrics, guided recording, mixing, and downloads of the full song, the beat only, the vocals only, or stems.

The AI runs on **ACE-Step 1.5**, a free open-source music model (MIT license) that you run yourself, so there is no fee per song.

## How to use (video)

Watch the 2-minute guide with narration and captions: [guide/MyVoice-Studio-Guide.mp4](guide/MyVoice-Studio-Guide.mp4). It is also inside the app under **▶ How to use**.

## Features

### AI songs (needs the free AI engine, see below)
- **Describe a song → 2 full songs** with vocals and instruments, 1–4 minutes long.
- **Choose the singer:** an AI singer you describe (for example "warm female soul voice"), **sing in my voice** (your voice sample shapes the singer's tone), or instrumental only.
- **Use your own lyrics** or let the AI write them.
- **Add AI vocals to your own beat.**
- **AI full band for your song:** upload your singing and get drums, bass, keys and guitar around it.
- **Remix** any song into a new style.
- **Fix a part:** regenerate just seconds 30–45, for example, with new words or a new feel.
- **Stems:** pull out vocals, drums, bass, keyboard, guitar and more.
- **My songs library** on your device, with download and share (WhatsApp, TikTok, Instagram on phones).

### Studio (works without the AI engine, even offline)
1. **Create:** describe your song. The studio sets the genre, tempo, key and voice style and writes lyrics (lyric writing needs Claude). Or upload your own beat, or upload a song you sang to get a beat built around it.
2. **Voice:** record or upload your voice. The studio finds your range and best key and makes vocal chops from your voice. A featured singer is allowed only with their permission.
3. **Beat:** 10 genres (Amapiano, Afrobeats, Hip-Hop, Trap, R&B, Gospel, Pop, House, Lo-fi, Gqom), a step grid and song structure.
4. **Lyrics:** section labels with a teleprompter while you record.
5. **Record:** count-in, guide melody, several takes (lead, backing, ad-lib) and voice styles (auto-tune, deeper, higher, choir, robot).
6. **Mix & download:** vocal presets and a mixer. Download the full song, beat only, vocals only, or stems as WAV.

It installs like an app on Android and iPhone (*Install app* button, or *Add to Home Screen*).

## Run it with the free AI engine

You need **one** computer with either:
- an **NVIDIA graphics card with 4 GB or more** (Windows or Linux), or
- a **Mac with Apple silicon** (M1 or newer).

Steps:
1. Install **Git** (https://git-scm.com).
2. Download this repo.
3. Run the engine:
   - **Windows:** double-click `engine/start_engine.bat`
   - **Mac / Linux:** run `bash engine/start_engine.sh` in a terminal
4. Open **http://localhost:8000**. The studio connects to the AI engine by itself.

The first start downloads the AI model (several GB) and can take a while. Later starts are quick. ACE-Step reports under 10 seconds per full song on an RTX 3090.

**Other devices on the same Wi-Fi** (your phone, other artists): open `http://<that-computer's-IP>:8000`, or paste that link under **AI engine → Connect**.

### Sound quality
Artists choose a quality in **Create → Sound quality**, and the server picks the model this computer can run:

| Quality | 16 GB+ graphics card | Smaller card | Output |
|---|---|---|---|
| Fast | turbo, 8 steps | turbo, 8 steps | MP3 |
| Studio | **XL turbo** | turbo | lossless WAV |
| Maximum | **XL SFT, 64 steps, CFG 8, ADG** (ACE-Step's highest-quality setting) | turbo | lossless WAV |
| Stems, AI vocals on a beat, full band | **XL base** | base | lossless WAV |

Every song can be **mastered** in the app: clean-up EQ, gentle glue compression, loudness set to **−14 LUFS** (the level Spotify and YouTube play at), and a look-ahead limiter that keeps peaks under −1 dB so nothing clips. Downloads can be **24-bit WAV**. Stems are never mastered, so producers get the raw parts.

### Limits for public use (set in `engine/myvoice_server.py` or environment variables)
| Setting | Default | Meaning |
|---|---|---|
| `MYVOICE_SONGS_PER_HOUR` | 20 | AI jobs per visitor per hour |
| `MYVOICE_MAX_SECONDS` | 240 | longest song a visitor can ask for |
| `MYVOICE_MAX_UPLOAD_MB` | 30 | largest audio upload |
| `MYVOICE_ORIGINS` | `*` | websites allowed to use your engine |

The server only forwards safe settings to the AI engine. It never forwards file paths or model paths, and it never exposes the engine's API key.

### Testing without a GPU (for developers)
```bash
pip install -r engine/requirements.txt
python engine/dev_mock_engine.py     # fake AI engine that returns simple tone songs
python engine/myvoice_server.py      # open http://localhost:8000
```

## Studio only, on GitHub Pages (free)
Settings → Pages → Deploy from branch → `main` / root. The app will be at https://gabbyit-pixel.github.io/My-voice-studio/ . The studio works there. For the AI features, connect it to your engine computer with **AI engine → Connect**.

## Fair use of voices
MyVoice Studio is built around the artist's **own** voice. It does not copy famous singers. "Sing in my voice" and featured singers need the voice owner's permission, which the app asks you to confirm.

## Tech
- `index.html`: the whole app (HTML, CSS, JavaScript, Web Audio API, IndexedDB), plus `manifest.json` and `sw.js` to make it installable
- `engine/myvoice_server.py`: FastAPI server that hosts the app and safely forwards requests to the ACE-Step 1.5 REST API
- ACE-Step 1.5: https://github.com/ace-step/ACE-Step-1.5

## Author
Gabriel Mugisha, African Leadership University (ALU)
