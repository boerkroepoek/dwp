"""Streamlit-app om dwarsprofielen uit Excel-bestanden te vergelijken."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

X_ALIASES = {
    "x",
    "xcoordinaat",
    "xcoordinate",
    "xcoördinaat",
    "afstand",
    "distance",
    "offset",
    "station",
}
Y_ALIASES = {
    "y",
    "ycoordinaat",
    "ycoordinate",
    "ycoördinaat",
    "hoogte",
    "elevatie",
    "elevation",
    "z",
    "niveau",
}


def normalize_column_name(value: object) -> str:
    """Normaliseer een kolomnaam voor robuuste herkenning."""
    return "".join(character for character in str(value).strip().lower() if character.isalnum())


def find_coordinate_columns(data: pd.DataFrame) -> tuple[str, str]:
    """Zoek X- en Y-kolommen op basis van gangbare kolomnamen."""
    normalized = {normalize_column_name(column): str(column) for column in data.columns}
    x_column = next((normalized[name] for name in X_ALIASES if name in normalized), None)
    y_column = next((normalized[name] for name in Y_ALIASES if name in normalized), None)

    if x_column and y_column and x_column != y_column:
        return x_column, y_column

    numeric_candidates: list[str] = []
    for column in data.columns:
        converted = pd.to_numeric(data[column], errors="coerce")
        if converted.notna().sum() >= 2:
            numeric_candidates.append(str(column))

    if len(numeric_candidates) >= 2:
        return numeric_candidates[0], numeric_candidates[1]

    raise ValueError(
        "Geen bruikbare X- en Y-kolommen gevonden. Gebruik bijvoorbeeld kolomnamen "
        "'X' en 'Y', of zorg dat de eerste twee gegevenskolommen numeriek zijn."
    )


def clean_profile_data(data: pd.DataFrame, x_column: str, y_column: str) -> pd.DataFrame:
    """Converteer coördinaten naar getallen en verwijder ongeldige rijen."""
    cleaned = pd.DataFrame(
        {
            "x": pd.to_numeric(data[x_column], errors="coerce"),
            "y": pd.to_numeric(data[y_column], errors="coerce"),
        }
    ).dropna()

    if cleaned.empty:
        raise ValueError("Het bestand bevat geen geldige numerieke X/Y-coördinaten.")

    return cleaned.sort_values("x", kind="stable").reset_index(drop=True)


def read_csv_data(file_content: bytes) -> pd.DataFrame:
    """Lees CSV met automatische herkenning van scheidingsteken en tekencodering."""
    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return pd.read_csv(
                BytesIO(file_content),
                sep=None,
                engine="python",
                encoding=encoding,
                decimal=",",
            )
        except UnicodeDecodeError as exc:
            last_error = exc
        except pd.errors.ParserError:
            continue

    if last_error:
        raise ValueError("De tekencodering van het CSV-bestand wordt niet ondersteund.") from last_error
    raise ValueError("Het CSV-bestand kon niet worden gelezen.")


def read_profile(file_content: bytes, filename: str) -> tuple[str, pd.DataFrame, str]:
    """Lees een CSV of het eerste bruikbare Excel-werkblad."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        data = read_csv_data(file_content)
        x_column, y_column = find_coordinate_columns(data)
        profile = clean_profile_data(data, x_column, y_column)
        return Path(filename).stem, profile, "CSV"

    workbook = pd.ExcelFile(BytesIO(file_content))
    errors: list[str] = []

    for sheet_name in workbook.sheet_names:
        try:
            data = pd.read_excel(workbook, sheet_name=sheet_name)
            if data.empty:
                continue
            x_column, y_column = find_coordinate_columns(data)
            profile = clean_profile_data(data, x_column, y_column)
            return Path(filename).stem, profile, sheet_name
        except ValueError as exc:
            errors.append(f"{sheet_name}: {exc}")

    detail = errors[-1] if errors else "alle werkbladen zijn leeg"
    raise ValueError(f"Geen bruikbaar werkblad gevonden ({detail}).")


def make_unique_name(name: str, existing_names: set[str]) -> str:
    """Maak een unieke profielnaam bij dubbele bestandsnamen."""
    if name not in existing_names:
        return name

    suffix = 2
    while f"{name} ({suffix})" in existing_names:
        suffix += 1
    return f"{name} ({suffix})"


def build_figure(profiles: dict[str, pd.DataFrame], selected_names: list[str]) -> go.Figure:
    """Bouw een interactieve Plotly-grafiek voor de geselecteerde profielen."""
    figure = go.Figure()
    for name in selected_names:
        profile = profiles[name]
        figure.add_trace(
            go.Scatter(
                x=profile["x"],
                y=profile["y"],
                mode="lines+markers",
                name=name,
                hovertemplate=(
                    f"<b>{name}</b><br>X: %{{x:.3f}}<br>Y: %{{y:.3f}}<extra></extra>"
                ),
            )
        )

    figure.update_layout(
        title="Vergelijking dwarsprofielen",
        xaxis_title="X-coördinaat",
        yaxis_title="Y-coördinaat",
        hovermode="closest",
        legend_title="Dwarsprofielen",
        margin={"l": 20, "r": 20, "t": 60, "b": 20},
    )
    figure.update_xaxes(showgrid=True)
    figure.update_yaxes(showgrid=True)
    return figure


def load_uploaded_profiles(uploaded_files: list[BinaryIO]) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """Lees uploads in en verzamel gebruiksvriendelijke foutmeldingen."""
    profiles: dict[str, pd.DataFrame] = {}
    messages: list[str] = []

    for uploaded_file in uploaded_files:
        try:
            raw_name, profile, sheet_name = read_profile(
                uploaded_file.getvalue(), uploaded_file.name
            )
            profile_name = make_unique_name(raw_name, set(profiles))
            profiles[profile_name] = profile
            messages.append(
                f"{uploaded_file.name}: {len(profile)} punten uit werkblad '{sheet_name}'."
            )
        except (ValueError, OSError, ImportError) as exc:
            st.error(f"Kon '{uploaded_file.name}' niet verwerken: {exc}")

    return profiles, messages


def main() -> None:
    """Start de Streamlit-interface."""
    st.set_page_config(page_title="Dwarsprofielen vergelijken", layout="wide")
    st.title("Dwarsprofielen vergelijken")
    st.write(
        "Upload één of meer Excel- of CSV-bestanden. De bestandsnaam wordt gebruikt als "
        "profielnaam. De app zoekt naar X/Y-kolommen en gebruikt anders de eerste "
        "twee numerieke kolommen."
    )

    uploaded_files = st.file_uploader(
        "Excel- of CSV-bestanden",
        type=["xlsx", "xlsm", "csv"],
        accept_multiple_files=True,
        help="Bij Excel wordt het eerste bruikbare werkblad gebruikt. CSV-scheidingsteken en codering worden automatisch herkend.",
    )

    if not uploaded_files:
        st.info("Upload Excel-bestanden om de vergelijking te starten.")
        return

    profiles, messages = load_uploaded_profiles(uploaded_files)
    if not profiles:
        st.warning("Er zijn geen geldige dwarsprofielen geladen.")
        return

    with st.expander("Ingelezen bestanden", expanded=False):
        for message in messages:
            st.write(f"✓ {message}")

    profile_names = list(profiles)
    selected_names = st.multiselect(
        "Zichtbare dwarsprofielen",
        options=profile_names,
        default=profile_names,
        help="Vink profielen aan of uit om de grafiek aan te passen.",
    )

    if not selected_names:
        st.warning("Selecteer minimaal één dwarsprofiel.")
        return

    equal_scale = st.checkbox(
        "Gelijke schaal voor X- en Y-as",
        value=False,
        help="Handig als afstanden en hoogtes in dezelfde eenheid visueel 1:1 moeten zijn.",
    )

    figure = build_figure(profiles, selected_names)
    if equal_scale:
        figure.update_yaxes(scaleanchor="x", scaleratio=1)

    st.plotly_chart(figure, use_container_width=True)

    summary = pd.DataFrame(
        {
            "Profiel": selected_names,
            "Aantal punten": [len(profiles[name]) for name in selected_names],
            "X min": [profiles[name]["x"].min() for name in selected_names],
            "X max": [profiles[name]["x"].max() for name in selected_names],
            "Y min": [profiles[name]["y"].min() for name in selected_names],
            "Y max": [profiles[name]["y"].max() for name in selected_names],
        }
    )
    with st.expander("Samenvatting geselecteerde profielen"):
        st.dataframe(summary, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
