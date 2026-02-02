
# Study Tracker – Single User Web-App (Deutsch)

Eine lokale Web-App (Streamlit) zum Tracken deiner Tests:
- Log: Datum, Modul, Testtyp, Punkte, Minuten, Fehler, Status
- Dashboard: letzte 7 Tage, letzte 30 Tage, Semester, Gesamt
- Gewichtung pro Testtyp
- XP nach Quote
- Streak (Tage in Folge mit mindestens 1 erledigten Test)
- Ränge (XP-Schwellen, editierbar)

## Installation
1) Python 3.10+ installieren
2) ZIP entpacken
3) Im Ordner:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Daten
- `tracker.db` wird automatisch angelegt (lokal im selben Ordner).
