/**
 * API CLIENT - Comunicazione con server
 */

const API_BASE = window.location.origin;
const USER_ID = 'user_' + Math.random().toString(36).substr(2, 9);

// Timeout di rete: su condivisione lenta una fetch puo' restare appesa
const FETCH_TIMEOUT = 8000;

// Stato connessione: serve per non ripetere la stessa notifica ad ogni ciclo
let consecutiveFailures = 0;
let offlineNotified = false;

// === UTILITY ===

function notify(message, type) {
    if (typeof showNotification === 'function') {
        showNotification(message, type);
    }
}

/**
 * fetch con timeout, cosi' una chiamata bloccata non congela la sincronizzazione
 */
async function fetchWithTimeout(url, options = {}, timeout = FETCH_TIMEOUT) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
        return await fetch(url, { ...options, cache: 'no-store', signal: controller.signal });
    } finally {
        clearTimeout(timer);
    }
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

/**
 * Segnala la caduta della connessione UNA volta sola.
 * Prima ogni tentativo fallito mostrava (e registrava sul server) un errore:
 * con la sincronizzazione ogni pochi secondi il log diventava illeggibile.
 */
function registerFailure(message) {
    consecutiveFailures++;
    if (!offlineNotified) {
        offlineNotified = true;
        notify(message, 'error');
    }
}

function registerSuccess() {
    if (offlineNotified) {
        notify('✅ Connessione ripristinata', 'success');
    }
    consecutiveFailures = 0;
    offlineNotified = false;
}

// === API CALLS ===

/**
 * Carica appuntamenti dal server.
 *
 * ATTENZIONE: in caso di errore restituisce null, NON una lista vuota.
 * Restituire { appointments: [] } faceva apparire l'agenda vuota e, al
 * salvataggio successivo, quella lista vuota poteva finire sul file
 * condiviso cancellando gli appuntamenti di tutti.
 */
async function loadAppointmentsFromServer() {
    try {
        const response = await fetchWithTimeout(`${API_BASE}/api/appointments?t=${Date.now()}`);

        if (!response.ok) {
            throw new Error('HTTP ' + response.status);
        }

        const data = await response.json();

        if (!data || !Array.isArray(data.appointments)) {
            throw new Error('Risposta non valida dal server');
        }

        registerSuccess();

        if (data.recovered) {
            notify('⚠️ Dati ripristinati da backup: verifica gli ultimi inserimenti', 'warning');
        }

        console.log('📥 Appuntamenti caricati dal server');
        return data;
    } catch (error) {
        console.error('❌ Errore caricamento:', error);
        registerFailure('Errore caricamento dati');
        return null;
    }
}

/**
 * Salva appuntamenti sul server.
 * Se il file e' occupato da un altro utente riprova da solo invece di
 * scaricare subito il problema sull'utente.
 */
async function saveAppointmentsToServer(appointments, options = {}) {
    if (!Array.isArray(appointments)) {
        console.error('❌ Salvataggio annullato: appuntamenti non validi');
        return false;
    }

    const maxRetries = options.retries !== undefined ? options.retries : 3;

    for (let attempt = 0; attempt <= maxRetries; attempt++) {
        try {
            const response = await fetchWithTimeout(`${API_BASE}/api/appointments`, {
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
                // File occupato: attesa crescente e nuovo tentativo
                if (attempt < maxRetries) {
                    await sleep(400 * Math.pow(2, attempt));
                    continue;
                }
                notify('⚠️ File in uso, riprova tra poco', 'warning');
                return false;
            }

            if (!response.ok) {
                throw new Error('HTTP ' + response.status);
            }

            const data = await response.json();
            registerSuccess();
            setLastKnownUpdate(data.lastUpdate);

            // Abbiamo appena scritto noi: allineiamo il riferimento cosi' la
            // sincronizzazione non riscarica l'intera agenda subito dopo
            const modified = await fetchLastModified();
            if (modified !== null) {
                lastKnownModified = modified;
                lastFullSync = Date.now();
            }

            console.log('💾 Appuntamenti salvati sul server');
            return data;

        } catch (error) {
            console.error('❌ Errore salvataggio:', error);
            if (attempt < maxRetries) {
                await sleep(400 * Math.pow(2, attempt));
                continue;
            }
            notify('Errore salvataggio dati', 'error');
            return false;
        }
    }

    return false;
}

/**
 * Carica configurazione dal server
 */
async function loadConfigFromServer() {
    try {
        const response = await fetchWithTimeout(`${API_BASE}/api/config?t=${Date.now()}`);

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
        const response = await fetchWithTimeout(`${API_BASE}/api/config`, {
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
        notify('Errore salvataggio configurazione', 'error');
        return false;
    }
}

/**
 * Chiede al server solo la data di modifica del file, senza scaricarlo.
 *
 * Serve a non riscaricare l'intera agenda ad ogni ciclo: con qualche migliaio
 * di appuntamenti il file arriva a diversi MB e ogni utente lo rileggeva ogni
 * pochi secondi dalla cartella di rete. Questa chiamata sono poche decine di
 * byte e lato server e' una sola lettura di attributi, non del contenuto.
 */
async function fetchLastModified() {
    try {
        const response = await fetchWithTimeout(
            `${API_BASE}/api/appointments/lastupdate?t=${Date.now()}`, {}, 4000
        );
        if (!response.ok) return null;
        const data = await response.json();
        return typeof data.lastUpdate === 'number' ? data.lastUpdate : null;
    } catch {
        return null;
    }
}

/**
 * Verifica stato server
 */
async function checkServerStatus() {
    try {
        const response = await fetchWithTimeout(`${API_BASE}/api/status`, {}, 4000);
        return response.ok;
    } catch {
        return false;
    }
}

// === SINCRONIZZAZIONE AUTOMATICA ===

let lastKnownUpdate = 0;      // valore del campo lastUpdate dentro i dati
let lastKnownModified = 0;    // data di modifica del file vista dal server
let lastFullSync = 0;         // quando abbiamo scaricato tutto l'ultima volta
let syncTimer = null;
let syncStopped = true;

// Ogni tanto ricarichiamo comunque tutto, anche se la data di modifica sembra
// invariata: su SMB gli attributi del file possono restare in cache e farci
// perdere una modifica fatta da un altro PC.
const FULL_SYNC_EVERY = 60000;

/**
 * Avvia sincronizzazione automatica.
 *
 * Usa setTimeout ricorsivo invece di setInterval: con setInterval, se il
 * server e' lento, i cicli si accavallano e ogni utente moltiplica le
 * chiamate. In piu' l'intervallo si allunga progressivamente quando il
 * server non risponde (fino a 60s), invece di martellare ogni 2-3 secondi.
 */
function startAutoSync(callback, intervalMs = 5000) {
    console.log(`🔄 Sincronizzazione automatica ogni ${intervalMs / 1000}s`);
    syncStopped = false;

    const scheduleNext = () => {
        if (syncStopped) return;
        // backoff esponenziale sui fallimenti, massimo 60 secondi
        const delay = consecutiveFailures > 0
            ? Math.min(intervalMs * Math.pow(2, Math.min(consecutiveFailures, 4)), 60000)
            : intervalMs;
        syncTimer = setTimeout(runSync, delay);
    };

    const runSync = async () => {
        if (syncStopped) return;
        try {
            // 1. Chiediamo solo se il file e' cambiato (poche decine di byte)
            const modified = await fetchLastModified();
            const scaduto = Date.now() - lastFullSync > FULL_SYNC_EVERY;

            if (modified !== null && modified === lastKnownModified && !scaduto) {
                return;  // niente di nuovo: nessun download
            }

            // 2. Solo ora scarichiamo davvero gli appuntamenti
            const data = await loadAppointmentsFromServer();

            // null = errore di rete: teniamo i dati che abbiamo gia' a video
            if (!data) return;

            lastFullSync = Date.now();
            if (modified !== null) {
                lastKnownModified = modified;
            }

            if (data.lastUpdate > lastKnownUpdate) {
                console.log('🔄 Rilevati aggiornamenti dal server');
                lastKnownUpdate = data.lastUpdate;

                if (callback) {
                    callback(data.appointments);
                }

                notify('📥 Dati aggiornati', 'info');
            }
        } catch (error) {
            console.error('Errore sincronizzazione:', error);
        } finally {
            scheduleNext();
        }
    };

    scheduleNext();
}

/**
 * Ferma sincronizzazione automatica
 */
function stopAutoSync() {
    syncStopped = true;
    if (syncTimer) {
        clearTimeout(syncTimer);
        syncTimer = null;
    }
    console.log('⏹️  Sincronizzazione automatica fermata');
}

/**
 * Imposta ultimo aggiornamento noto
 */
function setLastKnownUpdate(timestamp) {
    if (typeof timestamp === 'number') {
        lastKnownUpdate = timestamp;
    }
}
