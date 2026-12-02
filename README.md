# Dwarsprofielen vergelijken

## Installatie

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Starten

```bash
streamlit run app.py
```

## Tests

```bash
pytest -q
```

De app accepteert `.xlsx` en `.xlsm`. Per bestand wordt het eerste bruikbare werkblad gelezen. Kolommen met namen zoals `X`, `X-coördinaat`, `afstand`, `Y`, `hoogte`, `elevatie` of `Z` worden automatisch herkend. Anders worden de eerste twee kolommen met minimaal twee numerieke waarden gebruikt.
