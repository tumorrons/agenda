"""
AGENDA DAY HOSPITAL - SERVER PORTABLE
Sistema multi-utente con file JSON condiviso

NOTA IMPORTANTE SULLA CONCORRENZA
---------------------------------
Ogni PC lancia la propria copia del server puntando alla stessa cartella di rete.
Quindi NON c'e' un solo processo che scrive: ce ne sono N, su macchine diverse.
L'unico punto di coordinamento e' il file di lock sulla condivisione.
Per questo motivo:
  - ogni scrittura e' ATOMICA (file temporaneo + rename), cosi' un lettore non
    puo' mai vedere il file troncato a meta';
  - il lock viene creato in modo ATOMICO (O_CREAT|O_EXCL), non con
    "controllo poi scrivo" (che lascia passare due processi insieme);
  - ogni lettura ha retry e, se il file e' illeggibile, ripiega sull'ultimo
    backup valido invece di restituire errore al client.
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import json
import os
import time
from datetime import datetime
import threading

app = Flask(__name__, static_folder='.')
CORS(app)

# === CONFIGURAZIONE ===
DATA_DIR = './data'
CONFIG_DIR = './config'
BACKUP_DIR = './backup'
APPOINTMENTS_FILE = os.path.join(DATA_DIR, 'appuntamenti.json')
CONFIG_FILE = os.path.join(CONFIG_DIR, 'impostazioni.json')
LOCK_FILE = os.path.join(DATA_DIR, 'appuntamenti.lock')
# Copia dell'ultimo stato salvato con successo: i backup sono presi PRIMA di
# sovrascrivere, quindi da soli farebbero perdere l'ultimo salvataggio.
LAST_GOOD_FILE = os.path.join(BACKUP_DIR, 'ultimo_valido.json')

LOCK_TIMEOUT = 30      # secondi: oltre questa eta' un lock e' considerato abbandonato
LOCK_WAIT = 5          # secondi: quanto aspettiamo il lock prima di rispondere 423
READ_RETRIES = 4       # tentativi di lettura prima di dichiarare il file illeggibile
READ_RETRY_DELAY = 0.15
WRITE_RETRIES = 5      # il rename su SMB puo' fallire se un altro lo tiene aperto
WRITE_RETRY_DELAY = 0.2
BACKUP_PRUNE_EVERY = 10  # ripulisci la cartella backup ogni N salvataggi (listdir su rete e' lento)
MAX_BACKUPS = 50

# Oltre questa soglia il file condiviso diventa pesante da leggere e scrivere
# sulla rete, e conviene archiviare lo storico (vedi /api/appointments/archive)
SIZE_WARNING_MB = 1.0
ARCHIVE_DIR = './archivio'

# Serializza le scritture provenienti dai thread di QUESTO processo.
# Il file di lock si occupa invece dei processi sugli altri PC.
_write_lock = threading.Lock()
_save_counter = 0

EMPTY_APPOINTMENTS = {'lastUpdate': 0, 'appointments': []}


# === INIZIALIZZAZIONE ===
def init_directories():
    """Crea le directory necessarie se non esistono"""
    for directory in [DATA_DIR, CONFIG_DIR, BACKUP_DIR, ARCHIVE_DIR]:
        if not os.path.exists(directory):
            os.makedirs(directory)
            print(f"✅ Creata directory: {directory}")

def init_files():
    """Crea i file iniziali se non esistono"""
    # File appuntamenti
    if not os.path.exists(APPOINTMENTS_FILE):
        default_data = {
            'lastUpdate': int(time.time() * 1000),
            'appointments': []
        }
        write_json_atomic(APPOINTMENTS_FILE, default_data)
        print(f"✅ Creato file: {APPOINTMENTS_FILE}")

    # File configurazione
    if not os.path.exists(CONFIG_FILE):
        default_config = {
            'workingDays': ['mon', 'tue', 'wed', 'thu', 'fri'],
            'startTime': '08:00',
            'endTime': '18:00',
            'slotDuration': 10,
            'ambulatori': ['Ambulatorio 1', 'Ambulatorio 2', 'Ambulatorio 3', 'Sala medicazioni'],
            'prestazioni': [
                {'id': 'ctrl_press', 'nome': 'Controllo pressorio', 'slots': 1, 'colore': '#4CAF50'},
                {'id': 'iniezione', 'nome': 'Iniezione', 'slots': 1, 'colore': '#2196F3'},
                {'id': 'medicazione', 'nome': 'Medicazione', 'slots': 2, 'colore': '#FF9800'},
                {'id': 'prelievo', 'nome': 'Prelievo', 'slots': 1, 'colore': '#9C27B0'}
            ],
            'operatori': [
                {'nome': 'Luca', 'ruolo': 'infermiere'},
                {'nome': 'Maria', 'ruolo': 'infermiere'},
                {'nome': 'Giuseppe', 'ruolo': 'oss'}
            ]
        }
        write_json_atomic(CONFIG_FILE, default_config)
        print(f"✅ Creato file: {CONFIG_FILE}")


# === LETTURA / SCRITTURA SICURA ===
def write_json_atomic(path, data):
    """
    Scrive il JSON in modo atomico: prima su un file temporaneo nella stessa
    cartella, poi rename sopra l'originale.

    Perche' e' importante: open(path, 'w') TRONCA subito il file e lo riempie
    dopo. Su una condivisione di rete con piu' PC che leggono ogni 2-3 secondi,
    qualcuno legge quasi sicuramente il file a meta' -> JSON non valido ->
    "Errore caricamento dati". E se la scrittura si interrompe (rete che cade,
    finestra del server chiusa), il file resta troncato PER SEMPRE.
    Con il rename il file visibile passa da vecchio a nuovo in un colpo solo.
    """
    directory = os.path.dirname(os.path.abspath(path))
    tmp_path = os.path.join(
        directory,
        f'.tmp_{os.getpid()}_{int(time.time() * 1000)}_{os.path.basename(path)}'
    )

    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())

    last_error = None
    for attempt in range(WRITE_RETRIES):
        try:
            os.replace(tmp_path, path)
            return
        except OSError as e:
            # Su SMB il rename fallisce se un altro processo tiene il file aperto
            last_error = e
            time.sleep(WRITE_RETRY_DELAY * (attempt + 1))

    # Non siamo riusciti a sostituire il file: togliamo di mezzo il temporaneo
    try:
        os.remove(tmp_path)
    except OSError:
        pass
    raise last_error

def read_json_retry(path, retries=READ_RETRIES):
    """
    Legge un JSON riprovando qualche volta.
    Un file vuoto viene trattato come errore: su rete capita di leggere 0 byte
    mentre un altro PC sta lavorando sul file.
    """
    last_error = None
    for attempt in range(retries):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            if not content.strip():
                raise ValueError('file vuoto')
            return json.loads(content)
        except Exception as e:
            last_error = e
            time.sleep(READ_RETRY_DELAY * (attempt + 1))
    raise last_error

def is_valid_appointments(data):
    """Un contenuto e' accettabile solo se ha la lista appuntamenti"""
    return isinstance(data, dict) and isinstance(data.get('appointments'), list)

def latest_valid_backup():
    """
    Restituisce (nome, dati) della copia di sicurezza piu' recente ancora
    leggibile, considerando sia ultimo_valido.json sia i backup progressivi.
    A parita' di validita' vince quella con lastUpdate piu' alto.
    """
    candidates = []

    try:
        with open(LAST_GOOD_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if is_valid_appointments(data):
            candidates.append((os.path.basename(LAST_GOOD_FILE), data))
    except Exception:
        pass

    try:
        names = sorted(
            f for f in os.listdir(BACKUP_DIR)
            if f.startswith('backup_') and f.endswith('.json')
        )
    except OSError:
        names = []

    for name in reversed(names):
        try:
            with open(os.path.join(BACKUP_DIR, name), 'r', encoding='utf-8') as f:
                data = json.load(f)
            if is_valid_appointments(data):
                candidates.append((name, data))
                break  # ci basta il piu' recente dei backup progressivi
        except Exception:
            continue

    if not candidates:
        return None, None

    return max(candidates, key=lambda c: c[1].get('lastUpdate', 0))

def read_appointments():
    """
    Legge gli appuntamenti con recupero automatico.

    Ritorna (dati, origine) dove origine e':
      'file'    -> letto normalmente
      'backup'  -> file principale illeggibile, servito l'ultimo backup valido
      'vuoto'   -> nessun dato recuperabile
    """
    try:
        data = read_json_retry(APPOINTMENTS_FILE)
        if is_valid_appointments(data):
            return data, 'file'
        raise ValueError('struttura non valida (manca "appointments")')
    except Exception as e:
        print(f"⚠️  appuntamenti.json non leggibile: {e}")

    # Seconda conferma: se era solo una scrittura in corso, ora deve funzionare
    time.sleep(1)
    try:
        data = read_json_retry(APPOINTMENTS_FILE, retries=2)
        if is_valid_appointments(data):
            print("✅ appuntamenti.json rileggibile (era una scrittura in corso)")
            return data, 'file'
    except Exception:
        pass

    name, backup_data = latest_valid_backup()
    if backup_data is not None:
        print(f"🛟 Recupero dati dall'ultimo backup valido: {name}")
        # Ripristina il file principale, cosi' gli altri PC smettono di errare
        try:
            with _write_lock:
                write_json_atomic(APPOINTMENTS_FILE, backup_data)
            print("✅ appuntamenti.json ripristinato dal backup")
        except Exception as e:
            print(f"❌ Ripristino automatico fallito: {e}")
        return backup_data, 'backup'

    print("❌ Nessun backup valido disponibile")
    return dict(EMPTY_APPOINTMENTS), 'vuoto'


def describe_data_file():
    """Dimensione e numero di appuntamenti, per capire quando serve archiviare"""
    info = {'fileMB': 0.0, 'appuntamenti': 0, 'troppoGrande': False}
    try:
        info['fileMB'] = round(os.path.getsize(APPOINTMENTS_FILE) / 1048576, 2)
        data = read_json_retry(APPOINTMENTS_FILE, retries=1)
        if is_valid_appointments(data):
            info['appuntamenti'] = len(data['appointments'])
    except Exception:
        pass
    info['troppoGrande'] = info['fileMB'] >= SIZE_WARNING_MB
    return info

def log_data_file_size():
    """Stampa in console la dimensione del file dati, con avviso se eccessiva"""
    info = describe_data_file()
    print(f"📊 File dati: {info['fileMB']} MB, {info['appuntamenti']} appuntamenti")
    if info['troppoGrande']:
        print(f"⚠️  Il file supera {SIZE_WARNING_MB} MB: ogni PC lo rilegge in continuazione")
        print( "    dalla cartella di rete. Conviene archiviare lo storico:")
        print( "    POST /api/appointments/archive  {\"before\": \"AAAA-MM-GG\"}")
    return info


# === GESTIONE LOCK ===
def lock_is_stale():
    """
    Verifica se il lock e' abbandonato.
    Usiamo sia il timestamp scritto dentro sia la data di modifica del file:
    i PC sono su domino AD quindi gli orologi sono allineati, ma se uno e'
    sfasato non vogliamo bloccare tutti per sempre.
    """
    try:
        age_mtime = time.time() - os.path.getmtime(LOCK_FILE)
    except OSError:
        return True  # sparito nel frattempo

    try:
        with open(LOCK_FILE, 'r') as f:
            lock_data = json.load(f)
        age_field = time.time() - float(lock_data['timestamp'])
    except Exception:
        return True  # lock corrotto o illeggibile: non ci fidiamo

    # Un valore negativo significa orologio sfasato: usiamo solo l'altro
    ages = [a for a in (age_mtime, age_field) if a >= 0]
    if not ages:
        return True
    return min(ages) > LOCK_TIMEOUT

def force_remove_lock():
    try:
        os.remove(LOCK_FILE)
        print("🧹 Lock abbandonato rimosso")
    except OSError:
        pass

def acquire_lock(user_id, timeout=LOCK_WAIT):
    """
    Crea il lock in modo atomico. O_CREAT|O_EXCL fallisce se il file esiste
    gia': e' il sistema operativo a garantire che un solo processo vinca.
    (Il vecchio codice faceva "se non esiste allora crea": tra il controllo e
    la creazione due PC potevano passare entrambi.)
    """
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, 'w') as f:
                json.dump({'timestamp': time.time(), 'user': user_id}, f)
            print(f"🔒 Lock creato per utente: {user_id}")
            return True
        except FileExistsError:
            if lock_is_stale():
                force_remove_lock()
                continue
        except OSError as e:
            print(f"⚠️  Errore creazione lock: {e}")

        if time.time() >= deadline:
            return False
        time.sleep(0.2)

def remove_lock():
    """Rimuove il file di lock"""
    try:
        os.remove(LOCK_FILE)
        print("🔓 Lock rimosso")
    except OSError:
        pass

def lock_is_active():
    """True se esiste un lock non scaduto"""
    if not os.path.exists(LOCK_FILE):
        return False
    if lock_is_stale():
        force_remove_lock()
        return False
    return True


# === BACKUP ===
def prune_backups():
    """Mantiene solo gli ultimi MAX_BACKUPS backup"""
    try:
        backups = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith('backup_'))
        for old_backup in backups[:-MAX_BACKUPS]:
            os.remove(os.path.join(BACKUP_DIR, old_backup))
            print(f"🗑️  Rimosso backup vecchio: {old_backup}")
    except Exception as e:
        print(f"⚠️  Errore pulizia backup: {e}")

def create_backup(current_data):
    """
    Salva una copia dei dati attuali prima di sovrascriverli.
    Riceve i dati gia' letti dal chiamante: cosi' non rileggiamo il file dalla
    rete una seconda volta e non rischiamo di salvare un backup vuoto.
    """
    global _save_counter
    try:
        if not is_valid_appointments(current_data):
            print("⚠️  Backup saltato: dati correnti non validi")
            return

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_file = os.path.join(BACKUP_DIR, f'backup_{timestamp}.json')
        write_json_atomic(backup_file, current_data)
        print(f"📦 Backup creato: {backup_file}")

        _save_counter += 1
        if _save_counter % BACKUP_PRUNE_EVERY == 0:
            prune_backups()
    except Exception as e:
        print(f"❌ Errore creazione backup: {e}")


# === API ROUTES ===

@app.route('/')
def index():
    """Serve la pagina principale"""
    return send_from_directory('.', 'agenda_interactive.html')

@app.route('/<path:path>')
def serve_static(path):
    """Serve file statici"""
    return send_from_directory('.', path)

@app.route('/api/appointments', methods=['GET'])
def get_appointments():
    """
    Legge gli appuntamenti.
    Non restituisce piu' 500 per un problema temporaneo di lettura: il client
    ripeteva la chiamata ogni pochi secondi e riempiva il log di errori.
    """
    data, source = read_appointments()

    if source == 'vuoto':
        return jsonify({'error': 'Dati non recuperabili', **EMPTY_APPOINTMENTS}), 500

    payload = dict(data)
    if source == 'backup':
        payload['recovered'] = True
    return jsonify(payload)

@app.route('/api/appointments', methods=['POST'])
def save_appointments():
    """Salva gli appuntamenti con sistema lock"""
    user_id = request.headers.get('X-User-ID', 'unknown')

    new_data = request.get_json(silent=True)
    if not is_valid_appointments(new_data):
        print(f"⛔ Salvataggio rifiutato da {user_id}: dati non validi")
        return jsonify({'error': 'Dati non validi'}), 400

    # Attendiamo un attimo il lock invece di rispondere subito 423:
    # la maggior parte dei conflitti si risolve in poche centinaia di ms.
    if not acquire_lock(user_id):
        print(f"⏳ Lock occupato, salvataggio rimandato per: {user_id}")
        return jsonify({'error': 'File in uso da altro utente'}), 423

    try:
        with _write_lock:
            # Backup dei dati attualmente su disco (non di quelli in arrivo)
            current_data, source = read_appointments()
            if source != 'vuoto':
                create_backup(current_data)

            new_data['lastUpdate'] = int(time.time() * 1000)
            write_json_atomic(APPOINTMENTS_FILE, new_data)

            # Snapshot dello stato appena salvato: se il file principale si
            # danneggia, il recupero non perde l'ultima modifica
            try:
                write_json_atomic(LAST_GOOD_FILE, new_data)
            except Exception as e:
                print(f"⚠️  Snapshot ultimo_valido non riuscito: {e}")

        print(f"💾 Appuntamenti salvati da utente: {user_id} "
              f"({len(new_data['appointments'])} appuntamenti)")
        return jsonify({'success': True, 'lastUpdate': new_data['lastUpdate']})

    except Exception as e:
        print(f"❌ Errore salvataggio: {e}")
        return jsonify({'error': str(e)}), 500

    finally:
        remove_lock()

@app.route('/api/config', methods=['GET'])
def get_config():
    """Legge la configurazione"""
    try:
        data = read_json_retry(CONFIG_FILE)
        return jsonify(data)
    except Exception as e:
        print(f"❌ Errore lettura configurazione: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/config', methods=['POST'])
def save_config():
    """Salva la configurazione"""
    try:
        config_data = request.get_json(silent=True)
        if not isinstance(config_data, dict) or not config_data:
            return jsonify({'error': 'Configurazione non valida'}), 400

        with _write_lock:
            write_json_atomic(CONFIG_FILE, config_data)

        print("⚙️  Configurazione salvata")
        return jsonify({'success': True})

    except Exception as e:
        print(f"❌ Errore salvataggio configurazione: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/appointments/archive', methods=['POST'])
def archive_appointments():
    """
    Sposta nell'archivio gli appuntamenti precedenti a una data.

    Il file condiviso viene riletto e riscritto da tutti i PC in continuazione:
    piu' e' grande, piu' lente diventano le operazioni e piu' si allarga la
    finestra in cui qualcosa puo' andare storto. Archiviare lo storico lo
    riporta a dimensioni ragionevoli.

    Richiede una data esplicita (nessun valore predefinito: non archiviamo
    dati clinici per iniziativa del programma):
        POST /api/appointments/archive  {"before": "2026-01-01"}

    Gli appuntamenti archiviati NON vengono cancellati: finiscono in
    archivio/appuntamenti_fino_<data>.json, e il file principale viene
    riscritto solo dopo che l'archivio e' stato verificato rileggendolo.
    """
    body = request.get_json(silent=True) or {}
    before = body.get('before')

    if not isinstance(before, str) or len(before) != 10:
        return jsonify({'error': 'Specificare "before" in formato AAAA-MM-GG'}), 400

    try:
        datetime.strptime(before, '%Y-%m-%d')
    except ValueError:
        return jsonify({'error': 'Data non valida, usare AAAA-MM-GG'}), 400

    user_id = request.headers.get('X-User-ID', 'unknown')
    if not acquire_lock(user_id, timeout=15):
        return jsonify({'error': 'File in uso da altro utente'}), 423

    try:
        with _write_lock:
            data, source = read_appointments()
            if source == 'vuoto':
                return jsonify({'error': 'Dati non leggibili, archiviazione annullata'}), 500

            # Un appuntamento senza data valida resta nel file principale:
            # meglio tenerlo sotto gli occhi che archiviarlo per sbaglio
            da_archiviare = [a for a in data['appointments']
                             if isinstance(a.get('date'), str) and a['date'] < before]
            da_tenere = [a for a in data['appointments'] if a not in da_archiviare]

            if not da_archiviare:
                return jsonify({'success': True, 'archiviati': 0,
                                'rimasti': len(da_tenere),
                                'messaggio': 'Nessun appuntamento precedente a questa data'})

            archive_file = os.path.join(ARCHIVE_DIR, f'appuntamenti_fino_{before}.json')

            # Se esiste gia' un archivio per lo stesso periodo, lo uniamo
            esistenti = []
            if os.path.exists(archive_file):
                try:
                    vecchio = read_json_retry(archive_file)
                    if is_valid_appointments(vecchio):
                        esistenti = vecchio['appointments']
                except Exception as e:
                    return jsonify({'error': f'Archivio esistente illeggibile: {e}'}), 500

            ids_nuovi = {a.get('id') for a in da_archiviare}
            uniti = [a for a in esistenti if a.get('id') not in ids_nuovi] + da_archiviare

            write_json_atomic(archive_file, {
                'lastUpdate': int(time.time() * 1000),
                'archiviatoIl': datetime.now().isoformat(timespec='seconds'),
                'appointments': uniti
            })

            # Verifica: rileggiamo l'archivio PRIMA di toccare il file principale
            verifica = read_json_retry(archive_file)
            if not is_valid_appointments(verifica) or len(verifica['appointments']) != len(uniti):
                return jsonify({'error': 'Verifica archivio fallita, file principale non modificato'}), 500

            create_backup(data)

            nuovo = dict(data)
            nuovo['appointments'] = da_tenere
            nuovo['lastUpdate'] = int(time.time() * 1000)
            write_json_atomic(APPOINTMENTS_FILE, nuovo)
            write_json_atomic(LAST_GOOD_FILE, nuovo)

        print(f"📚 Archiviati {len(da_archiviare)} appuntamenti precedenti al {before} "
              f"({archive_file}), rimasti {len(da_tenere)}")
        return jsonify({
            'success': True,
            'archiviati': len(da_archiviare),
            'rimasti': len(da_tenere),
            'archivio': os.path.basename(archive_file)
        })

    except Exception as e:
        print(f"❌ Errore archiviazione: {e}")
        return jsonify({'error': str(e)}), 500

    finally:
        remove_lock()

@app.route('/api/lock/check', methods=['GET'])
def check_lock_status():
    """Verifica stato lock"""
    return jsonify({'locked': lock_is_active()})

@app.route('/api/status', methods=['GET'])
def get_status():
    """Stato del server"""
    return jsonify({
        'status': 'running',
        'version': '1.1',
        'timestamp': int(time.time() * 1000),
        **describe_data_file()
    })

@app.route('/api/appointments/lastupdate', methods=['GET'])
def get_last_update():
    """
    Solo il timestamp dell'ultima modifica.
    Il client puo' interrogare questo endpoint per capire se serve ricaricare,
    invece di scaricare tutti gli appuntamenti ogni due secondi.
    """
    try:
        mtime = os.path.getmtime(APPOINTMENTS_FILE)
        return jsonify({'lastUpdate': int(mtime * 1000)})
    except OSError as e:
        return jsonify({'error': str(e)}), 500


# === CLEANUP AUTOMATICO ===
def cleanup_old_locks():
    """Rimuove periodicamente i lock abbandonati"""
    while True:
        try:
            if os.path.exists(LOCK_FILE) and lock_is_stale():
                force_remove_lock()
        except Exception:
            pass
        time.sleep(15)


# === AVVIO SERVER ===
if __name__ == '__main__':
    print("\n" + "="*60)
    print("📅 AGENDA DAY HOSPITAL - SERVER PORTABLE")
    print("="*60 + "\n")

    # Inizializza
    init_directories()
    init_files()

    # Controllo salute del file dati all'avvio
    _, _source = read_appointments()
    if _source == 'backup':
        print("⚠️  Il file appuntamenti era danneggiato ed e' stato ripristinato dal backup")
    elif _source == 'vuoto':
        print("⛔ ATTENZIONE: nessun dato leggibile. Ripristina un backup manualmente!")

    log_data_file_size()

    # Avvia thread cleanup
    cleanup_thread = threading.Thread(target=cleanup_old_locks, daemon=True)
    cleanup_thread.start()

    print("\n✅ Server avviato!")
    print("\n📍 Accedi all'agenda da:")
    print("   http://localhost:5000")
    print("   oppure")
    print("   http://[IP-computer]:5000")
    print("\n💡 Per trovare l'IP del computer:")
    print("   Windows: ipconfig")
    print("   Linux/Mac: ifconfig")
    print("\n⚠️  NON chiudere questa finestra!")
    print("="*60 + "\n")

    # Avvia Flask
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
