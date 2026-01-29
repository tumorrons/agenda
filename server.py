"""
AGENDA DAY HOSPITAL - SERVER PORTABLE
Sistema multi-utente con file JSON condiviso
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

LOCK_TIMEOUT = 30  # secondi

# === INIZIALIZZAZIONE ===
def init_directories():
    """Crea le directory necessarie se non esistono"""
    for directory in [DATA_DIR, CONFIG_DIR, BACKUP_DIR]:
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
        with open(APPOINTMENTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(default_data, f, indent=2, ensure_ascii=False)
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
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=2, ensure_ascii=False)
        print(f"✅ Creato file: {CONFIG_FILE}")

# === GESTIONE LOCK ===
def check_lock():
    """Verifica se esiste un lock attivo"""
    if not os.path.exists(LOCK_FILE):
        return False
    
    try:
        with open(LOCK_FILE, 'r') as f:
            lock_data = json.load(f)
        
        # Verifica timeout
        lock_age = time.time() - lock_data['timestamp']
        if lock_age > LOCK_TIMEOUT:
            print(f"⚠️  Lock scaduto ({lock_age:.1f}s), rimuovo")
            os.remove(LOCK_FILE)
            return False
        
        return True
    except:
        # Lock corrotto, rimuovi
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
        return False

def create_lock(user_id):
    """Crea un file di lock"""
    lock_data = {
        'timestamp': time.time(),
        'user': user_id
    }
    with open(LOCK_FILE, 'w') as f:
        json.dump(lock_data, f)
    print(f"🔒 Lock creato per utente: {user_id}")

def remove_lock():
    """Rimuove il file di lock"""
    if os.path.exists(LOCK_FILE):
        os.remove(LOCK_FILE)
        print("🔓 Lock rimosso")

# === BACKUP ===
def create_backup():
    """Crea un backup del file appuntamenti"""
    try:
        if not os.path.exists(APPOINTMENTS_FILE):
            return
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_file = os.path.join(BACKUP_DIR, f'backup_{timestamp}.json')
        
        with open(APPOINTMENTS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        with open(backup_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"📦 Backup creato: {backup_file}")
        
        # Mantieni solo ultimi 50 backup
        backups = sorted([f for f in os.listdir(BACKUP_DIR) if f.startswith('backup_')])
        if len(backups) > 50:
            for old_backup in backups[:-50]:
                os.remove(os.path.join(BACKUP_DIR, old_backup))
                print(f"🗑️  Rimosso backup vecchio: {old_backup}")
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
    """Legge gli appuntamenti"""
    try:
        with open(APPOINTMENTS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        print(f"❌ Errore lettura appuntamenti: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/appointments', methods=['POST'])
def save_appointments():
    """Salva gli appuntamenti con sistema lock"""
    try:
        # Verifica lock
        if check_lock():
            return jsonify({'error': 'File in uso da altro utente'}), 423
        
        # Ottieni dati
        new_data = request.json
        user_id = request.headers.get('X-User-ID', 'unknown')
        
        # Crea lock
        create_lock(user_id)
        
        try:
            # Backup prima di salvare
            create_backup()
            
            # Aggiungi timestamp
            new_data['lastUpdate'] = int(time.time() * 1000)
            
            # Salva
            with open(APPOINTMENTS_FILE, 'w', encoding='utf-8') as f:
                json.dump(new_data, f, indent=2, ensure_ascii=False)
            
            print(f"💾 Appuntamenti salvati da utente: {user_id}")
            
            return jsonify({'success': True, 'lastUpdate': new_data['lastUpdate']})
        
        finally:
            # Rimuovi lock
            remove_lock()
    
    except Exception as e:
        print(f"❌ Errore salvataggio: {e}")
        remove_lock()
        return jsonify({'error': str(e)}), 500

@app.route('/api/config', methods=['GET'])
def get_config():
    """Legge la configurazione"""
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        print(f"❌ Errore lettura configurazione: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/config', methods=['POST'])
def save_config():
    """Salva la configurazione"""
    try:
        config_data = request.json
        
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=2, ensure_ascii=False)
        
        print("⚙️  Configurazione salvata")
        return jsonify({'success': True})
    
    except Exception as e:
        print(f"❌ Errore salvataggio configurazione: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/lock/check', methods=['GET'])
def check_lock_status():
    """Verifica stato lock"""
    locked = check_lock()
    return jsonify({'locked': locked})

@app.route('/api/status', methods=['GET'])
def get_status():
    """Stato del server"""
    return jsonify({
        'status': 'running',
        'version': '1.0',
        'timestamp': int(time.time() * 1000)
    })

# === CLEANUP AUTOMATICO ===
def cleanup_old_locks():
    """Rimuove lock scaduti periodicamente"""
    while True:
        try:
            check_lock()
            time.sleep(10)
        except:
            pass

# === AVVIO SERVER ===
if __name__ == '__main__':
    print("\n" + "="*60)
    print("📅 AGENDA DAY HOSPITAL - SERVER PORTABLE")
    print("="*60 + "\n")
    
    # Inizializza
    init_directories()
    init_files()
    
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
