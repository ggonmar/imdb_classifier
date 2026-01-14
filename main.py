import os
import re
import json
import subprocess
import sys
import logging
import argparse
import signal
from tmdbv3api import TMDb, Movie, Search, Find

# ==========================================
# CONSTANTES DE RUTAS ABSOLUTAS
# ==========================================
# Obtenemos la ruta absoluta donde reside ESTE script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Forzamos que los archivos de config y caché se busquen SIEMPRE junto al script
CONFIG_FILE_PATH = os.path.join(SCRIPT_DIR, 'connection.json')
CACHE_FILE_PATH = os.path.join(SCRIPT_DIR, 'tmdb_cache.json')

VIDEO_EXTENSIONS = {'.avi', '.mp4', '.mkv', '.divx', '.iso', '.mpg', '.mpeg', '.m2ts', '.vob', '.wmv'}

GENERIC_FOLDERS = [
    'peliculas', 
    'peliculas niños', 
    'peliculas otros', 
    'movies', 
    'descargas', 
    'downloads',
    'videos'
]

IGNORE_WORDS = [
    'live caption', 'live action', 'liveaction', 
    'extended', 'remastered', 'directors cut', 'director\'s cut',
    'unrated', 'uncut', 'special edition', 
    '1080p', '720p', '4k', '2160p', 'bluray', 'web-dl', 'hdr', 'dvdrip', 'dvdr', 'dvd',
    'x264', 'x265', 'h264', 'hevc', 'aac', 'ac3', 'dts', '5.1', '7.1',
    'iso', 'pal', 'ntsc', 'screener', 'r5', 'rip', 'latino', 'castellano', 'spanish',
    'multi', 'subbed', 'dubbed'
]

logging.basicConfig(format='%(message)s', level=logging.INFO)
logger = logging.getLogger()

tmdb = TMDb()
movie_api = Movie()
search_api = Search()
find_api = Find()

# ==========================================
# MANEJO DE INTERRUPCIONES (CTRL+C)
# ==========================================
def signal_handler(sig, frame):
    logger.warning("\n\n🛑 INTERRUPCIÓN DETECTADA (Ctrl+C). Cerrando script...")
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

# ==========================================
# HERRAMIENTAS
# ==========================================
def load_config():
    # Usamos la ruta absoluta calculada al inicio
    if not os.path.exists(CONFIG_FILE_PATH):
        logger.error(f"❌ ERROR FATAL: No se encuentra el archivo de configuración.")
        logger.error(f"   Ruta esperada: {CONFIG_FILE_PATH}")
        sys.exit(1)

    try:
        with open(CONFIG_FILE_PATH, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        api_key = config.get('TMDB_API_KEY')
        folder = config.get('FOLDER')
        lang = config.get('LANGUAGE', 'es-ES') 
        orig_codes = config.get('ORIGINAL_AUDIO_CODES', ['en', 'eng']) 
        
        return api_key, folder, lang, orig_codes

    except Exception:
        logger.error(f"❌ ERROR: Fallo al leer '{CONFIG_FILE_PATH}'.")
        sys.exit(1)

def load_cache():
    # Usamos la ruta absoluta calculada al inicio
    if os.path.exists(CACHE_FILE_PATH):
        try:
            with open(CACHE_FILE_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except: return {}
    return {}

def save_cache(cache):
    try:
        with open(CACHE_FILE_PATH, 'w', encoding='utf-8') as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except: pass

def sanitize_filename(filename):
    filename = filename.replace(':', ' -')
    filename = re.sub(r'[<>"/\\|?*]', '', filename)
    filename = re.sub(r'\s+', ' ', filename)
    return filename.strip()

def clean_movie_title(filename):
    name = os.path.splitext(filename)[0]
    name = name.replace('.', ' ').replace('_', ' ')
    name = re.sub(r'\[(?:tt|tmdb)\d+\]', '', name)
    name = re.sub(r'[(\[\.]\d{4}[)\]\.]', '', name)
    name = re.sub(r'\([^)]*\)', '', name) 
    name = re.sub(r'\[[^]]*\]', '', name)
    
    name_lower = name.lower()
    for word in IGNORE_WORDS:
        if word in name_lower:
            name = re.sub(re.escape(word), '', name, flags=re.IGNORECASE)

    name = re.sub(r'\s+', ' ', name).strip()
    return name

def get_audio_languages(filepath):
    if filepath.lower().endswith('.iso'):
        return []

    try:
        cmd = [
            'ffprobe', '-v', 'quiet', '-print_format', 'json',
            '-show_streams', '-select_streams', 'a', filepath
        ]
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        
        result = subprocess.run(cmd, capture_output=True, text=True, startupinfo=startupinfo)
        data = json.loads(result.stdout)
        languages = []
        for stream in data.get('streams', []):
            lang = stream.get('tags', {}).get('language', 'und').lower()
            languages.append(lang)
        return languages
    except Exception:
        return []

# ==========================================
# LÓGICA TMDB
# ==========================================
def search_tmdb(title, year, current_id, cache, filename_ref):
    if current_id:
        cache_key = f"id_{current_id}"
    else:
        year_suffix = f"_{year}" if year else ""
        cache_key = f"search_{title}{year_suffix}"
    
    if cache_key in cache:
        return cache[cache_key], False 

    found_movie = None

    try:
        if current_id and current_id.startswith('tt'):
            results = find_api.find_by_imdb_id(current_id)
            if results and 'movie_results' in results and len(results['movie_results']) > 0:
                found_movie = results['movie_results'][0]
            else:
                logger.warning(f"  ⚠️ [{filename_ref}] ID {current_id} no encontrado en TMDb.")
                return None, False
        
        elif not current_id:
            if not title or len(title) < 2:
                logger.warning(f"  ⚠️ [{filename_ref}] Título demasiado corto. Saltando.")
                return None, False

            if year:
                results = search_api.movies(term=title, year=year)
            else:
                results = search_api.movies(term=title)

            if not results and year:
                logger.warning(f"  ⚠️ No encontrado con año exacto {year}. Reintentando solo por título...")
                results = search_api.movies(term=title)

            if not results:
                logger.warning(f"  ⚠️ [{filename_ref}] Sin resultados para: '{title}'")
                return None, False

            if year:
                for res in results:
                    release_date = getattr(res, 'release_date', '')
                    if release_date and release_date.startswith(year):
                        found_movie = res
                        break
            
            if not found_movie and results:
                found_movie = results[0]
        
        elif current_id and current_id.startswith('tmdb'):
             tmdb_id_num = current_id.replace('tmdb', '')
             try:
                 found_movie = movie_api.details(tmdb_id_num)
             except:
                 logger.warning(f"  ⚠️ [{filename_ref}] TMDb ID {tmdb_id_num} no válido.")
                 return None, False

        if found_movie:
            details = movie_api.details(found_movie.id)
            imdb_id_found = getattr(details, 'imdb_id', None)
            
            if current_id and current_id.startswith('tt'):
                final_id_string = current_id
            else:
                final_id_string = imdb_id_found
                if not final_id_string:
                    final_id_string = f"tmdb{details.id}"
                    if not current_id: 
                        logger.info(f"  ℹ️ [{filename_ref}] Usando fallback TMDb ID ({final_id_string}).")

            data = {
                'tmdb_id': details.id,
                'imdb_id': final_id_string,
                'title_localized': details.title,
                'title_original': details.original_title,
                'year': details.release_date.split('-')[0] if details.release_date else '0000'
            }

            cache[cache_key] = data
            return data, True

    except Exception as e:
        logger.error(f"  ❌ [{filename_ref}] Error TMDb: {e}")
        return None, False
    
    return None, False

def process_file(filepath, cache, original_codes, verbose):
    filename = os.path.basename(filepath)
    stem_name = os.path.splitext(filename)[0]
    folder = os.path.dirname(filepath)
    folder_name = os.path.basename(folder)
    ext = os.path.splitext(filename)[1]
    
    # 1. PARSEO
    prefix = ""
    filename_for_search = filename
    is_generic_folder = folder_name.lower() in [g.lower() for g in GENERIC_FOLDERS]
    
    if not is_generic_folder:
        prefix_match = re.match(r'^(\d+\.)\s*', filename)
        if prefix_match:
            prefix = prefix_match.group(1)
            filename_for_search = filename[prefix_match.end():] 

    lang_tag_str = ""
    match_lang = re.search(r'(\((en|es|fr|it)\))', filename, re.IGNORECASE)
    lang_code = None
    if match_lang:
        lang_tag_str = match_lang.group(1) 
        lang_code = match_lang.group(2).lower() 

    match_id = re.search(r'\[((?:tt|tmdb)\d+)\]', filename)
    current_id = match_id.group(1) if match_id else None

    suffix_str = ""
    match_suffix = re.search(r'\[(?:tt|tmdb)\d+\](.*)$', stem_name)
    if match_suffix:
        found_suffix = match_suffix.group(1).strip()
        if found_suffix:
            suffix_str = f" {found_suffix}" 

    # 2. EARLY EXIT
    if current_id:
        cache_key = f"id_{current_id}"
        if cache_key in cache:
            cached_data = cache[cache_key]
            
            f_prefix = f"{prefix} " if prefix else ""
            f_tag = f" {lang_tag_str}" if lang_tag_str else ""
            f_year_id = f"({cached_data['year']}) [{cached_data['imdb_id']}]"
            
            cached_local = cached_data.get('title_localized', cached_data.get('title_es'))
            cached_orig = cached_data['title_original']
            
            if cached_local:
                title_loc = sanitize_filename(cached_local)
                title_orig = sanitize_filename(cached_orig)
                
                candidate_name_loc = f"{f_prefix}{title_loc}{f_tag} {f_year_id}{suffix_str}{ext}"
                candidate_name_orig = f"{f_prefix}{title_orig}{f_tag} {f_year_id}{suffix_str}{ext}"
                
                candidate_name_loc = re.sub(r'\s+', ' ', candidate_name_loc).strip()
                candidate_name_orig = re.sub(r'\s+', ' ', candidate_name_orig).strip()
                
                if filename == candidate_name_loc or filename == candidate_name_orig:
                    if verbose: logger.info(f"  ⏭️ [CACHE] '{filename}' ya procesado. Saltando.")
                    return False 

    # 3. LIMPIEZA
    match_year = re.search(r'[(\[\.](\d{4})[)\]\.]', filename)
    current_year = match_year.group(1) if match_year else None
    
    clean_title = clean_movie_title(filename_for_search)

    if verbose:
        logger.info(f"Procesando: {filename}")

    movie_data, cache_changed = search_tmdb(clean_title, current_year, current_id, cache, filename)

    if not movie_data:
        return False 

    # 4. IDIOMA
    final_title = movie_data.get('title_localized', movie_data.get('title_es'))
    
    if lang_code:
        if lang_code in original_codes:
            if verbose: logger.info(f"  🏷️ Tag ({lang_code}) -> Título Original")
            final_title = movie_data['title_original']
        else:
            if verbose: logger.info(f"  🏷️ Tag ({lang_code}) -> Título Localizado")
    else:
        audios = get_audio_languages(filepath)
        if len(audios) == 1 and audios[0] in original_codes:
            if verbose: logger.info(f"  🔊 Audio Solo {audios[0]} -> Título Original")
            final_title = movie_data['title_original']
    
    safe_title = sanitize_filename(final_title)
    
    # 5. RENOMBRADO
    final_prefix = f"{prefix} " if prefix else ""
    final_lang_tag = f" {lang_tag_str}" if lang_tag_str else ""
    
    new_name = (
        f"{final_prefix}{safe_title}{final_lang_tag} "
        f"({movie_data['year']}) [{movie_data['imdb_id']}]"
        f"{suffix_str}{ext}"
    )
    
    new_name = re.sub(r'\s+', ' ', new_name).strip()
    new_path = os.path.join(folder, new_name)

    if filename == new_name:
        if verbose: logger.info(f"  ✓ [{filename}] Correcto.")
        return cache_changed

    try:
        os.rename(filepath, new_path)
        logger.info(f"  ✓ RENOMBRADO: '{filename}' -> '{new_name}'")
    except OSError as e:
        logger.error(f"  ❌ [{filename}] Error Windows: {e}")

    return cache_changed

# ==========================================
# MAIN
# ==========================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('-v', '--verbose', action='store_true', help='Mostrar más información')
    parser.add_argument('-f', '--file', type=str, help='Procesar un solo archivo específico')
    args = parser.parse_args()

    logger.setLevel(logging.INFO)

    api_key, root_folder, tmdb_lang, original_codes = load_config()
    
    tmdb.api_key = api_key
    tmdb.language = tmdb_lang 
    tmdb.debug = False 

    # LOG para confirmar que ha cogido bien los paths absolutos
    if args.verbose:
        logger.info(f"ℹ️ Directorio Script: {SCRIPT_DIR}")
        logger.info(f"ℹ️ Archivo Caché: {CACHE_FILE_PATH}")
        logger.info(f"ℹ️ Archivo Config: {CONFIG_FILE_PATH}")

    cache = load_cache()
    
    try:
        if args.file:
            target_file = os.path.abspath(args.file)
            if not os.path.exists(target_file):
                logger.error(f"❌ ERROR: El archivo no existe: {target_file}")
                sys.exit(1)
            
            ext = os.path.splitext(target_file)[1].lower()
            if ext not in VIDEO_EXTENSIONS:
                 logger.warning(f"⚠️ ADVERTENCIA: La extensión {ext} no está en la lista.")

            logger.info(f"--- Procesando archivo único: {target_file} ---")
            logger.info(f"--- Config: Lang={tmdb_lang}, OrigCodes={original_codes} ---")
            
            changed = process_file(target_file, cache, original_codes, args.verbose)
            
            if changed:
                save_cache(cache)
                logger.info("✓ Caché actualizada.")

        else:
            if not os.path.exists(root_folder):
                logger.error(f"❌ ERROR: La carpeta raíz no existe: {root_folder}")
                sys.exit(1)
                
            logger.info(f"--- Escaneando: {root_folder} ---")
            logger.info(f"--- Config: Lang={tmdb_lang}, OrigCodes={original_codes} ---")
            logger.info(f"--- Pulsa Ctrl+C para detener ---")
            
            files_processed = 0
            cache_dirty = False 

            for root, dirs, files in os.walk(root_folder):
                for file in files:
                    if os.path.splitext(file)[1].lower() in VIDEO_EXTENSIONS:
                        full_path = os.path.join(root, file)
                        
                        changed = process_file(full_path, cache, original_codes, args.verbose)
                        
                        if changed:
                            cache_dirty = True
                        
                        files_processed += 1
                        
                        if changed:
                            save_cache(cache)
                            cache_dirty = False

            if cache_dirty:
                save_cache(cache)
            
            if args.verbose:
                logger.info(f"--- Fin. Archivos escaneados: {files_processed} ---")

    except KeyboardInterrupt:
        logger.warning("\n\n🛑 DETENIENDO PROCESO POR EL USUARIO...")
        save_cache(cache)