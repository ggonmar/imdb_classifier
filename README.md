# 🎬 TMDb Movie Renamer

A robust, intelligent Python script to automatically rename your movie collection using metadata from **The Movie Database (TMDb)**. It normalizes filenames, adds release years, appends IMDb/TMDb IDs for scraping precision, and handles audio language detection.

## ✨ Features

* **Smart Identification:**
    * Identifies movies by existing IMDb IDs (`[tt12345]`) or TMDb IDs (`[tmdb12345]`) with absolute priority.
    * Falls back to Title + Year search if no ID is present.
    * **Safety Lock:** Prevents renaming if the detected movie title is too dissimilar to the current filename (prevents accidents).
* **Intelligent Renaming:**
    * **Format:** `Title (Year) [tt12345].ext`
    * **Language Logic:**
        * **Configurable:** You decide your preferred metadata language (Spanish, French, German, etc.).
        * **Audio Analysis:** Uses **FFmpeg** to analyze audio streams. If the audio matches your configured "Original Audio Codes" (e.g., English), it uses the **Original Title**. Otherwise, it uses your **Preferred Language Title**.
        * **Manual Overrides:** Detects tags like `(en)`, `(es)`, `(fr)` to force specific naming conventions.
    * **Saga Support:** Preserves numerical prefixes (e.g., `1. Harry Potter`) *unless* the file is in a generic folder (like `Downloads` or `Movies`).
    * **Edition Preservation:** Keeps custom suffixes (e.g., `- Director's Cut`, `- 4K Remaster`).
* **Performance:**
    * **Local Caching:** Saves API results to `tmdb_cache.json` to prevent banning and speed up subsequent runs.
    * **Early Exit:** Skips `ffprobe` analysis and API checks if the filename is already correct.
* **Scene Release Cleanup:** Automatically cleans "garbage" words from filenames (e.g., `DVDRip`, `x264`, `AC3`, `[protos]`) before searching.
* **Format Support:** Supports `.mkv`, `.mp4`, `.avi`, `.divx`, `.iso`, `.mpg`, `.m2ts`, etc.

## 🚀 Prerequisites

1.  **Python 3.x** installed.
2.  **FFmpeg** installed and added to your system PATH (required for `ffprobe` audio detection).
3.  **TMDb API Key** (Free). Get it [here](https://www.themoviedb.org/settings/api).

## 📦 Installation

1.  Clone this repository or download the script.
2.  Install the required Python library:

```bash
pip install tmdbv3api
```
