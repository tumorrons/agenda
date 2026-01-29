/**
 * API CLIENT - Comunicazione con server
 */

const API_BASE = window.location.origin;
const USER_ID = 'user_' + Math.random().toString(36).substr(2, 9);

// === API CALLS ===

/**
 * Carica appuntamenti dal server
 */
async function loadAppointmentsFromServer() {
    try {
        const response = await fetch(`${API_BASE}/api/appointments?t=${Date.now()}`);
        
        if (!response.ok) {
            throw new Error('Errore caricamento appuntamenti');
        }
        
        const data = await response.json();
        console.log('📥 Appuntamenti caricati dal server');
        return data;
    } catch (error) {
        console.error('❌ Errore caricamento:', error);
        showNotification('Errore caricamento dati', 'error');
        return { lastUpdate: 0, appointments: [] };
    }
}

/**
 * Salva appuntamenti sul server
 */
async function saveAppointmentsToServer(appointments) {
    try {
        const response = await fetch(`${API_BASE}/api/appointments`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-User-ID': USER_ID
            },
            body: JSON.stringify({
                appointments: appointments,
                lastUpdate: Date.now()
            })
        });
        
        if (response.status === 423) {
            // File locked
            showNotification('⚠️ File in uso, riprova tra poco', 'warning');
            return false;
        }
        
        if (!response.ok) {
            throw new Error('Errore salvataggio');
        }
        
        const data = await response.json();
        console.log('💾 Appuntamenti salvati sul server');
        return data;
    } catch (error) {
        console.error('❌ Errore salvataggio:', error);
        showNotification('Errore salvataggio dati', 'error');
        return false;
    }
}

/**
 * Carica configurazione dal server
 */
async function loadConfigFromServer() {
    try {
        const response = await fetch(`${API_BASE}/api/config?t=${Date.now()}`);
        
        if (!response.ok) {
            throw new Error('Errore caricamento configurazione');
        }
        
        const data = await response.json();
        console.log('⚙️  Configurazione caricata dal server');
        return data;
    } catch (error) {
        console.error('❌ Errore caricamento config:', error);
        
        // Fallback configurazione predefinita
        return {
            workingDays: ['mon', 'tue', 'wed', 'thu', 'fri'],
            startTime: '08:00',
            endTime: '18:00',
            slotDuration: 10,
            ambulatori: ['Ambulatorio 1', 'Ambulatorio 2', 'Ambulatorio 3', 'Sala medicazioni'],
            prestazioni: [
                { id: 'ctrl_press', nome: 'Controllo pressorio', slots: 1, colore: '#4CAF50' },
                { id: 'iniezione', nome: 'Iniezione', slots: 1, colore: '#2196F3' },
                { id: 'medicazione', nome: 'Medicazione', slots: 2, colore: '#FF9800' },
                { id: 'prelievo', nome: 'Prelievo', slots: 1, colore: '#9C27B0' }
            ],
            operatori: [
                { nome: 'Luca', ruolo: 'infermiere' },
                { nome: 'Maria', ruolo: 'infermiere' },
                { nome: 'Giuseppe', ruolo: 'oss' }
            ]
        };
    }
}

/**
 * Salva configurazione sul server
 */
async function saveConfigToServer(config) {
    try {
        const response = await fetch(`${API_BASE}/api/config`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(config)
        });
        
        if (!response.ok) {
            throw new Error('Errore salvataggio configurazione');
        }
        
        console.log('⚙️  Configurazione salvata sul server');
        return true;
    } catch (error) {
        console.error('❌ Errore salvataggio config:', error);
        showNotification('Errore salvataggio configurazione', 'error');
        return false;
    }
}

/**
 * Verifica stato server
 */
async function checkServerStatus() {
    try {
        const response = await fetch(`${API_BASE}/api/status`);
        return response.ok;
    } catch {
        return false;
    }
}

// === SINCRONIZZAZIONE AUTOMATICA ===

let lastKnownUpdate = 0;
let syncInterval = null;

/**
 * Avvia sincronizzazione automatica
 */
function startAutoSync(callback, intervalMs = 5000) {
    console.log(`🔄 Sincronizzazione automatica ogni ${intervalMs/1000}s`);
    
    syncInterval = setInterval(async () => {
        try {
            const data = await loadAppointmentsFromServer();
            
            if (data.lastUpdate > lastKnownUpdate) {
                console.log('🔄 Rilevati aggiornamenti dal server');
                lastKnownUpdate = data.lastUpdate;
                
                if (callback) {
                    callback(data.appointments);
                }
                
                showNotification('📥 Dati aggiornati', 'info');
            }
        } catch (error) {
            console.error('Errore sincronizzazione:', error);
        }
    }, intervalMs);
}

/**
 * Ferma sincronizzazione automatica
 */
function stopAutoSync() {
    if (syncInterval) {
        clearInterval(syncInterval);
        syncInterval = null;
        console.log('⏹️  Sincronizzazione automatica fermata');
    }
}

/**
 * Imposta ultimo aggiornamento noto
 */
function setLastKnownUpdate(timestamp) {
    lastKnownUpdate = timestamp;
}
