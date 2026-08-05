# MODIFICHE PER USARE IL SERVER

## File: agenda_interactive.html

### 1. Aggiungere script API client nell'HEAD

Dopo il tag `<title>`, aggiungi:

```html
<script src="api-client.js"></script>
```

### 2. Modificare funzione loadConfig()

PRIMA (localStorage):
```javascript
function loadConfig() {
    try {
        const saved = localStorage.getItem('agendaConfig');
        if (saved) {
            config = JSON.parse(saved);
        }
    } catch (error) {
        // ...
    }
}
```

DOPO (server):
```javascript
async function loadConfig() {
    config = await loadConfigFromServer();
}
```

### 3. Modificare funzione init()

PRIMA:
```javascript
function init() {
    loadConfig();
    // ...
}
```

DOPO:
```javascript
async function init() {
    await loadConfig();
    
    // Carica appuntamenti dal server
    const data = await loadAppointmentsFromServer();
    
    // ATTENZIONE: data e' null se il server non risponde.
    // NON scrivere `appointments = data.appointments || []`: in caso di errore
    // si parte con l'agenda vuota e il primo salvataggio cancella gli
    // appuntamenti di tutti sul file condiviso.
    if (data) {
        appointments = data.appointments;
        setLastKnownUpdate(data.lastUpdate);
        showNotification('✅ Connesso al server', 'success');
    } else {
        appointments = [];
        serverReachable = false;   // blocca i salvataggi finche' non si ricarica
        showNotification('❌ Server non raggiungibile: sola lettura', 'error');
    }
    
    // ... resto del codice ...
    
    renderAppointments();
    
    // Avvia sincronizzazione automatica
    startAutoSync((newAppointments) => {
        appointments = newAppointments;
        serverReachable = true;
        renderAppointments();
    });
}
```

### 4. Modificare saveQuickAppointment()

Dopo `appointments.push(newApp);`, aggiungi:

```javascript
// Salva sul server
const saved = await saveAppointmentsToServer(appointments);
if (!saved) {
    // Rollback se fallisce
    appointments = appointments.filter(a => a.id !== newApp.id);
    renderAppointments();
    return;
}
```

### 5. Modificare moveAppointment()

Dopo aver modificato l'appuntamento, aggiungi:

```javascript
const saved = await saveAppointmentsToServer(appointments);
if (saved) {
    showNotification('Appuntamento spostato', 'success');
} else {
    // Rollback
    app.date = oldDate;
    app.time = oldTime;
    renderAppointments();
}
```

### 6. Modificare deleteSelectedAppointment()

Dopo `appointments = appointments.filter(...)`, aggiungi:

```javascript
const saved = await saveAppointmentsToServer(appointments);
if (saved) {
    deselectAppointment();
    showNotification('Appuntamento eliminato', 'success');
}
```

### 7. Modificare editAppointment()

Nella funzione onclick di btn-save-quick, sostituisci con:

```javascript
document.getElementById('btn-save-quick').onclick = async () => {
    app.patient = document.getElementById('quick-patient').value.trim();
    app.prestazione = document.getElementById('quick-prestazione').value;
    app.ambulatorio = document.getElementById('quick-ambulatorio').value;
    app.notes = document.getElementById('quick-notes').value.trim();
    app.slots = prestazioni[app.prestazione].slots;
    
    const saved = await saveAppointmentsToServer(appointments);
    if (saved) {
        renderAppointments();
        closeQuickInput();
        showNotification('Appuntamento modificato', 'success');
    }
    
    document.getElementById('btn-save-quick').onclick = saveQuickAppointment;
};
```

### 8. Aggiungere indicatore connessione

Nel header HTML, aggiungi:

```html
<div class="status-indicator">
    <span class="status-dot"></span>
    <span id="connection-status">Connesso</span>
</div>
```

E nel CSS:

```css
.status-indicator {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    background: rgba(255,255,255,0.2);
    padding: 0.5rem 1rem;
    border-radius: 20px;
    font-size: 0.85rem;
}

.status-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #4ade80;
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.5; }
}

.status-dot.disconnected {
    background: #ef4444;
    animation: none;
}
```

### 9. Controllare connessione periodicamente

```javascript
setInterval(async () => {
    const isOnline = await checkServerStatus();
    const statusDot = document.querySelector('.status-dot');
    const statusText = document.getElementById('connection-status');
    
    if (isOnline) {
        statusDot.classList.remove('disconnected');
        statusText.textContent = 'Connesso';
    } else {
        statusDot.classList.add('disconnected');
        statusText.textContent = 'Disconnesso';
        showNotification('⚠️ Connessione al server persa', 'warning');
    }
}, 10000); // Ogni 10 secondi
```

### 10. Gestire chiusura pagina

```javascript
window.addEventListener('beforeunload', (e) => {
    stopAutoSync();
});
```

---

## File: agenda_config.html

### 1. Aggiungere script API client

```html
<script src="api-client.js"></script>
```

### 2. Modificare loadConfig()

```javascript
async function loadConfig() {
    config = await loadConfigFromServer();
}
```

### 3. Modificare saveConfig()

```javascript
async function saveConfig() {
    const saved = await saveConfigToServer(config);
    if (saved) {
        showNotification('✅ Configurazione salvata!', 'success');
    }
}
```

### 4. Modificare init()

```javascript
async function init() {
    await loadConfig();
    setupTabs();
    renderAllPanels();
    setupEventListeners();
    updateSlotsPreview();
}
```

---

## RIEPILOGO MODIFICHE

✅ Tutte le operazioni diventano asincrone (async/await)  
✅ Sostituito localStorage con chiamate API  
✅ Aggiunta sincronizzazione automatica  
✅ Aggiunto sistema di rollback in caso di errore  
✅ Aggiunto indicatore stato connessione  
✅ Gestione lock lato server  
✅ Backup automatici lato server  

---

## ⚠️ REGOLE DA NON VIOLARE

Queste tre regole nascono da errori realmente accaduti in produzione:

1. **Mai trattare un errore di rete come "nessun appuntamento".**
   `loadAppointmentsFromServer()` restituisce `null` quando fallisce, non una
   lista vuota. Se il chiamante lo confonde con "agenda vuota", il salvataggio
   successivo azzera il file condiviso per tutti.

2. **Mai notificare l'errore ad ogni ciclo di sincronizzazione.**
   La sincronizzazione gira ogni pochi secondi: se ogni tentativo fallito
   registra un errore, in mezz'ora di server spento il log arriva a migliaia di
   righe e nasconde i problemi veri. Il client segnala il passaggio
   online→offline una volta sola e rallenta i tentativi.

3. **Mai scrivere direttamente sul file condiviso con `open(..., 'w')`.**
   Va usata la scrittura atomica (file temporaneo + rename) del server,
   altrimenti i lettori vedono il file a meta'.

---

## VANTAGGI

✅ **Multi-utente reale**: Tutti vedono gli stessi dati  
✅ **Sincronizzazione**: Aggiornamenti quasi in tempo reale  
✅ **Lock system**: Previene conflitti di scrittura  
✅ **Backup automatici**: Sicurezza dati  
✅ **Rollback**: Se salvataggio fallisce, ripristina stato precedente  
✅ **Indicatori visivi**: Utente sa sempre lo stato della connessione  
