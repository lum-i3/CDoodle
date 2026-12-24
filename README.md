<div align="center">

  <img src="assets/logo2.png" alt="CDoodle Logo" width="340" />

  <h3>✦ Tu música física y digital, con letras sincronizadas y un cuaderno de dibujo en cada pista ✦</h3>

  <p>
    <em>Un reproductor portátil estilo cyberdeck diseñado para pantalla táctil de 800×480 px en Raspberry Pi Zero 2 W (con soporte completo en Windows).</em>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.x-b388ff?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/GUI-PyQt5-ff80ab?style=for-the-badge&logo=qt&logoColor=white" alt="PyQt5" />
    <img src="https://img.shields.io/badge/Audio-libmpv%20%2B%20MCI-80d8ff?style=for-the-badge" alt="Audio" />
    <img src="https://img.shields.io/badge/Database-SQLite3-a5d6a7?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
    <img src="https://img.shields.io/badge/Target-Raspberry%20Pi%20Zero%202%20W-f48fb1?style=for-the-badge&logo=raspberrypi&logoColor=white" alt="Raspberry Pi" />
  </p>

  <p>
    <a href="#-tracklist-características">Tracklist</a> •
    <a href="#-galería">Galería</a> •
    <a href="#-press-play-instalación">Instalación</a> •
    <a href="#-personaliza-tu-skin">Personalización</a> •
    <a href="#-inside-the-case-hardware">Hardware</a>
  </p>

</div>

---

## ✦ ¿Qué es CDoodle?

**CDoodle** nació para devolverle lo táctil y personal a escuchar un álbum completo. En lugar de ser un reproductor minimalista más, combina un lector de **CDs físicos y archivos locales** con una interfaz inspirada en los escritorios personalizables de los 2000: el disco gira con la portada real del álbum, las letras avanzan en vivo tipo karaoke y cada canción guarda su propia hoja de libreta para dibujar mientras la escuchas.

---

## ♪ Tracklist (Características)

| # | Módulo | Qué hace |
| :-: | :--- | :--- |
| **01** | **Reproducción Dual** | Alterna con un toque entre **CDs físicos** (lector USB) y música local (`.mp3`, `.flac`, `.wav`). Incluye auto-avance de pistas, reinicio inteligente en *Prev* y barra de progreso interactiva (`seek`). |
| **02** | **CD Giratorio Dinámico** | Recorta la portada del álbum en forma de disco con centro perforado. Resuelve carátulas automáticamente desde SQLite, etiquetas incrustadas (`mutagen`) o en segundo plano vía **iTunes Search API**, con opción de carga manual. |
| **03** | **Letras Karaoke (.lrc)** | Descarga letras automáticamente en segundo plano desde **LRCLIB**, resalta el verso activo con autoscroll centrado y permite editar o escribir letras manualmente. |
| **04** | **Cuaderno de Dibujo** | Lienzo compartido (`740×320 px`) con vista compacta y expandida, paleta de hasta **14 colores**, 4 grosores (`2`, `4`, `6`, `8 px`), borrador no destructivo, *Undo* (5 pasos) y guardado automático en `.png` ligado a cada canción. |
| **05** | **Skins Intercambiables** | Motor propio (`ThemeManager` + `ThemedView`) con fondos, botones, overlays transparentes, fotos reemplazables y tipografía configurable por skin. |
| **06** | **100% Offline & Resistente** | Identifica CDs por su `DiscID` (MusicBrainz con reintento HTTP 503) y guarda metadatos, portadas y letras en SQLite (`data/cdoodle.db`). Incluye recuperación automática del lector USB tras suspensión en Windows. |

---

## ◈ Galería

<div align="center">
  <table>
    <tr>
      <td align="center" width="50%">
        <img src="assets/Pantalla_bienvenida_preview.png" alt="Pantalla de bienvenida" width="100%" />
        <br />
        <sub><b>Pantalla de bienvenida</b> — Mini CD giratorio y botón de entrada</sub>
      </td>
      <td align="center" width="50%">
        <img src="assets/skins/bedroom/preview_bedroom.png" alt="Skin Bedroom" width="100%" />
        <br />
        <sub><b>Skin "Bedroom"</b> — Reproductor principal, fotos y stickers</sub>
      </td>
    </tr>
  </table>
</div>

---

## ▶ Press Play (Instalación)

### 1. Clonar el repositorio y crear entorno virtual

```bash
git clone https://github.com/lum-i3/CDoodle.git
cd CDoodle
python -m venv venv
```

Activar el entorno virtual:
- **Windows (PowerShell):**
  ```powershell
  .\venv\Scripts\activate
  ```
- **Linux / Raspberry Pi OS:**
  ```bash
  source venv/bin/activate
  ```

### 2. Instalar dependencias de Python

```bash
pip install PyQt5 python-mpv mutagen discid
```

### 3. Librerías nativas según tu sistema

- **En Windows:**
  Descarga y coloca `libmpv-2.dll` (x86_64) y `discid.dll` (64 bits) en la carpeta raíz del proyecto junto a `main.py` *(estos binarios se excluyen del repositorio)*.
- **En Raspberry Pi OS (Linux):**
  ```bash
  sudo apt update
  sudo apt install libmpv-dev libdiscid0 libcdio-paranoia2
  ```

### 4. Ejecutar CDoodle

Coloca tus archivos de audio locales en `data/music/` (o inserta un CD de audio en el lector USB) y ejecuta:

```bash
python main.py
```

## ◉ Liner Notes (Arquitectura y Stack)

<details>
<summary><strong>Ver estructura de carpetas del proyecto</strong></summary>

```text
CDoodle/
├── main.py                     # Punto de entrada de la aplicación
├── assets/                     # Assets globales (logo, bienvenida, menú, overlays)
│   └── skins/
│       └── bedroom/            # Skin activa (backgrounds, buttons, overlays, photos, fonts)
├── core/
│   ├── audio_engine.py         # Motor de audio (libmpv + cdda:// en Linux / MCI en Windows)
│   ├── cd_reader.py            # Lectura de TOC (discid) y consultas a MusicBrainz
│   ├── cover_manager.py        # Extracción con mutagen y descarga vía iTunes Search API
│   ├── lyrics_fetcher.py       # Descarga asíncrona en LRCLIB y parseo de marcas .lrc
│   ├── media_scanner.py        # Escaneo recursivo de archivos locales
│   ├── skin_config.py          # Configuración rápida de textos, fotos y tipografía por skin
│   ├── state_manager.py        # Estado compartido (Observer con pyqtSignal)
│   └── theme_manager.py        # Gestor de temas, iconos y ClickableProgressBar
├── data/
│   ├── db_manager.py           # Persistencia SQLite (albums, artists, tracks, track_notes)
│   ├── covers/                 # Caché local de portadas de álbumes
│   ├── drawings/               # Dibujos en .png vinculados por ID de pista
│   └── music/                  # Biblioteca local (.mp3, .flac, .wav)
└── ui/
    ├── main_window.py          # Ventana fija 800×480 px con QStackedWidget
    ├── welcome_view.py         # Pantalla de bienvenida inicial con mini CD giratorio
    ├── skins_view.py           # Selector de skins con marco translúcido
    ├── player_view.py          # Reproductor principal, SpinningCD y editor de metadatos
    ├── lyrics_view.py          # Vista karaoke sincronizada y editor de letras
    └── draw_view.py            # Lienzo compacto y vista expandida sincronizada
```

</details>

<details>
<summary><strong>Ver stack tecnológico y APIs</strong></summary>

- **Interfaz y gráficos:** Python 3, PyQt5 (`QPainter`, `QPainterPath`, `QThread`, `QStackedWidget`, `QFontDatabase`)
- **Motor de audio y disco:** `python-mpv` (`libmpv`), `mutagen`, `discid`, `winmm.dll` (MCI para CDs físicos en Windows)
- **Almacenamiento local:** SQLite3 (`data/cdoodle.db`) + caché de archivos en `data/covers/` y `data/drawings/`
- **APIs públicas (sin API key):** MusicBrainz (metadatos de CD), LRCLIB (letras `.lrc`), iTunes Search API (portadas 500×500)

</details>


<div align="center">
  <p>
    <sub>✦ Hecho con ♡, Python y demasiados CDs por <a href="https://github.com/lum-i3">@lum-i3</a> ✦</sub>
  </p>
</div>