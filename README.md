# 📅 AGENDA DAY HOSPITAL - MULTI-UTENTE

Sistema portable di gestione appuntamenti con salvataggio condiviso su file JSON.

---

## 🎯 CARATTERISTICHE

✅ **Multi-utente**: Più PC vedono gli stessi dati  
✅ **Portable**: Nessuna installazione complessa  
✅ **Sistema Lock**: Previene conflitti di scrittura  
✅ **Backup automatico**: Salvataggio sicuro  
✅ **Sincronizzazione**: Aggiornamenti in tempo reale  

---

## 📂 STRUTTURA FILE

```
Agenda/
│
├── AVVIA_AGENDA.bat       ← CLICCA QUI PER AVVIARE
├── server.py              ← Server Python
├── agenda_interactive.html ← Interfaccia web
├── agenda_config.html     ← Configurazione
├── requirements.txt       ← Dipendenze Python
│
├── data/
│   ├── appuntamenti.json  ← File condiviso appuntamenti
│   └── appuntamenti.lock  ← Lock temporaneo
│
├── config/
│   └── impostazioni.json  ← Configurazione sistema
│
└── backup/
    └── backup_*.json      ← Backup automatici
```

---

## 🚀 INSTALLAZIONE

### PRIMO AVVIO (solo una volta)

#### 1. Installa Python

- Scarica da: https://www.python.org/downloads/
- **IMPORTANTE**: Spunta "Add Python to PATH" durante installazione
- Versione consigliata: Python 3.9 o superiore

#### 2. Installa dipendenze

Apri Prompt dei comandi nella cartella Agenda e digita:

```bash
pip install -r requirements.txt
```

Oppure manualmente:

```bash
pip install flask flask-cors
```

---

## ✅ AVVIO - METODO SEMPLICE

### Su PC Server (dove stanno i file)

1. **Doppio click** su `AVVIA_AGENDA.bat`
2. Si apre una finestra nera (NON chiuderla!)
3. Annota l'**IP del computer** mostrato

### Su altri PC (in rete)

1. Apri browser (Chrome/Edge/Firefox)
2. Vai su: `http://[IP-SERVER]:5000`
   
   Esempio: `http://192.168.1.100:5000`

---

## 🔧 AVVIO - METODO MANUALE

Se il .bat non funziona:

```bash
python server.py
```

---

## 🌐 CONFIGURAZIONE RETE

### Rete Locale (Ufficio)

Tutti i PC devono essere nella **stessa rete Wi-Fi/Ethernet**.

#### Trova IP del server:

**Windows:**
```bash
ipconfig
```
Cerca: "Indirizzo IPv4" (es: 192.168.1.100)

**Linux/Mac:**
```bash
ifconfig
```

### Firewall Windows

Se altri PC non riescono a connettersi:

1. Apri **Firewall Windows**
2. **Impostazioni avanzate**
3. **Regole connessioni in entrata**
4. **Nuova regola** → Porta → TCP → 5000
5. Consenti connessione

---

## 📖 UTILIZZO

### Accesso Agenda

Apri browser e vai su:
- Da server: `http://localhost:5000`
- Da altri PC: `http://[IP-SERVER]:5000`

### Funzioni Principali

#### Inserimento Appuntamento
1. Click su slot vuoto
2. Inserisci nome paziente
3. Seleziona prestazione e ambulatorio
4. Premi Invio o "Salva"

#### Spostamento
- **Trascina** appuntamento su altro slot

#### Ridimensionamento
- **Trascina maniglia** in basso per cambiare durata

#### Copia/Incolla
- **Ctrl+C** per copiare
- **Ctrl+V** su slot per incollare

#### Eliminazione
- **Delete** o click destro → Elimina

### Configurazione

1. Click su **⚙️ Configurazione**
2. Modifica:
   - Orari e giorni lavorativi
   - Ambulatori
   - Prestazioni (nome, durata, colore)
   - Operatori
3. Click **💾 Salva Configurazione**

---

## 🔄 SINCRONIZZAZIONE

### Come Funziona

1. Ogni modifica viene salvata su `appuntamenti.json`
2. Sistema **lock** impedisce scritture simultanee
3. Altri utenti vedono modifiche quasi in tempo reale
4. Backup automatico prima di ogni salvataggio

### Gestione Conflitti

Se due utenti salvano contemporaneamente:
- Primo utente: ✅ Salvataggio OK
- Secondo utente: ⚠️ Avviso "File in uso"
- Riprova dopo 1-2 secondi

---

## 💾 BACKUP

### Automatico

- Creato prima di **ogni salvataggio**
- Cartella: `backup/`
- Nome: `backup_YYYYMMDD_HHMMSS.json`
- Conservati ultimi 50 backup

### Ripristino Manuale

1. Vai in `backup/`
2. Trova backup desiderato
3. Copia in `data/appuntamenti.json`
4. Ricarica pagina

---

## 🔒 SICUREZZA

### File Lock

- Impedisce scritture simultanee
- Timeout: 30 secondi
- Rimozione automatica lock scaduti

### Permessi Consigliati

- **Cartella condivisa**: Lettura/Scrittura per tutti
- **File .json**: Non modificare manualmente

---

## ❓ RISOLUZIONE PROBLEMI

### Server non si avvia

**Errore: Python non trovato**
- Installa Python e aggiungi a PATH
- Riavvia computer

**Errore: Porta 5000 occupata**
- Altra applicazione usa porta 5000
- Chiudi altre applicazioni o cambia porta nel server.py

**Errore: Dipendenze mancanti**
```bash
pip install flask flask-cors
```

### Problemi di connessione

**Altri PC non vedono il server**
1. Verifica stessa rete Wi-Fi/Ethernet
2. Controlla IP: `ipconfig`
3. Disabilita temporaneamente firewall (test)
4. Crea regola firewall per porta 5000

**Pagina non si carica**
- Verifica URL: `http://IP:5000` (non https)
- Prova da browser diverso
- Controlla che server sia in esecuzione

### Dati non si salvano

**Lock persistente**
- Aspetta 30 secondi (timeout automatico)
- Oppure elimina `data/appuntamenti.lock`

**File corrotto**

Dalla versione 1.1 il ripristino è **automatico**: se `appuntamenti.json`
risulta illeggibile, il server serve l'ultima copia valida e riscrive il file
principale, segnalandolo in console con `🛟 Recupero dati dall'ultimo backup`.
Nella pagina compare l'avviso *"Dati ripristinati da backup"*: controlla gli
ultimi inserimenti prima di continuare.

Se serve intervenire a mano (nessuna copia valida trovata):

1. Chiudi l'agenda su **tutti** i PC (anche le finestre nere del server)
2. Vai nella cartella `backup/`
3. Copia `ultimo_valido.json` — oppure il `backup_*.json` più recente — in
   `data/appuntamenti.json`
4. Elimina `data/appuntamenti.lock` se presente
5. Riavvia il server

Come ultima risorsa, ricrea `appuntamenti.json`:
```json
{
  "lastUpdate": 0,
  "appointments": []
}
```

### Il file appuntamenti è diventato grande

Il file condiviso viene riletto e riscritto da tutti i PC in continuazione, e
cresce indefinitamente perché gli appuntamenti passati non vengono mai rimossi.
Ordine di grandezza: **circa 245 byte per appuntamento**, quindi ~1,4 MB per
anno con 40 appuntamenti al giorno, ~4 MB con 60.

Più il file è grande, più aumentano sia il traffico di rete sia la probabilità
di errori: misurato su 600 letture con 3 PC che salvano contemporaneamente,
la percentuale di letture fallite passa da **3% a 50 KB** a **22% a 2,7 MB**.

Per controllare la situazione:

- all'avvio il server stampa `📊 File dati: X MB, N appuntamenti`
- oppure apri `http://localhost:5000/api/status`

Se compare l'avviso di superamento soglia, archivia lo storico:

```
POST http://localhost:5000/api/appointments/archive
{ "before": "2026-01-01" }
```

Gli appuntamenti precedenti a quella data finiscono in
`archivio/appuntamenti_fino_2026-01-01.json`. **Non vengono cancellati**: il
file principale viene riscritto solo dopo che l'archivio è stato riletto e
verificato. L'operazione è ripetibile senza duplicare nulla.

### Log pieno di "Errore caricamento dati"

Righe identiche ogni 2-3 secondi, per tutti gli utenti, sono il sintomo di un
**file dati illeggibile**, non di un problema di rete: ogni ciclo di
sincronizzazione ritenta e registra l'errore. Segui il ripristino qui sopra.

Se invece le righe sono sporadiche e alternate a salvataggi riusciti, si tratta
di letture avvenute durante una scrittura. La scrittura atomica introdotta in
versione 1.1 elimina il problema: assicurati che **tutti** i PC usino la
versione aggiornata, perché basta una vecchia copia in esecuzione sulla stessa
cartella per continuare a troncare il file.

---

## 📊 FILE JSON

### appuntamenti.json

```json
{
  "lastUpdate": 1706543210000,
  "appointments": [
    {
      "id": "app123",
      "date": "2025-01-29",
      "time": "08:00",
      "slots": 2,
      "patient": "Mario Rossi",
      "prestazione": "medicazione",
      "ambulatorio": "Ambulatorio 1",
      "notes": "Controllo post-operatorio"
    }
  ]
}
```

### impostazioni.json

```json
{
  "workingDays": ["mon", "tue", "wed", "thu", "fri"],
  "startTime": "08:00",
  "endTime": "18:00",
  "slotDuration": 10,
  "ambulatori": ["Ambulatorio 1", "..."],
  "prestazioni": [...],
  "operatori": [...]
}
```

---

## 🔧 CONFIGURAZIONE AVANZATA

### Cambio Porta

In `server.py`, ultima riga:
```python
app.run(host='0.0.0.0', port=5000, debug=False)
```

Cambia `5000` con altra porta (es: 8080)

### Intervallo Sincronizzazione

In `server.py`:
```python
LOCK_TIMEOUT = 30  # secondi
```

### Numero Backup

In funzione `create_backup()`:
```python
if len(backups) > 50:  # Cambia 50
```

---

## 📱 ACCESSO DA MOBILE

1. Connetti smartphone/tablet alla stessa rete Wi-Fi
2. Apri browser mobile
3. Vai su: `http://[IP-SERVER]:5000`

---

## 🎓 FORMAZIONE UTENTI

### Checklist Rapida

- [ ] Click su slot → Crea appuntamento
- [ ] Trascina → Sposta appuntamento
- [ ] Trascina basso → Cambia durata
- [ ] Doppio click → Modifica
- [ ] Delete → Elimina
- [ ] Ctrl+C / Ctrl+V → Copia/Incolla

### Tips & Tricks

- **ESC** chiude tutti i popup
- **Click destro** mostra menu contestuale
- Hover su appuntamento per vedere maniglia resize
- Filtri non cancellano dati, solo visualizzazione

---

## 📞 SUPPORTO

### Problemi Comuni

1. **"Non si vede nulla"** → Verifica URL e server attivo
2. **"Dati non salvano"** → Attendi rilascio lock
3. **"Altri PC non vedono"** → Controlla firewall

### Log Server

Il server mostra in console:
```
💾 Appuntamenti salvati da utente: ...
🔒 Lock creato per utente: ...
📦 Backup creato: ...
```

Utili per debug.

---

## 🔄 AGGIORNAMENTI

### Versione Attuale: 1.0

**Prossime Features:**
- [ ] Statistiche appuntamenti
- [ ] Esportazione PDF/Excel
- [ ] Notifiche email/SMS
- [ ] App mobile nativa
- [ ] Integrazione calendario

---

## 📄 LICENZA

Uso interno Day Hospital Budrio.  
Tutti i diritti riservati.

---

## 👨‍💻 CREDITS

Sviluppato da: Luca (Infermiere Day Hospital)  
Data: Gennaio 2025  
Versione: 1.0

---

**Buon lavoro! 📅✨**
