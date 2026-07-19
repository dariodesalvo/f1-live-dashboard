"""
Modelos Pydantic para las respuestas de la API OpenF1.

OpenF1 es bastante inconsistente con sus tipos (campos que a veces son
float, a veces string, a veces null), así que la mayoría de los campos
"delicados" se modelan como opcionales o unions tolerantes en vez de
asumir un tipo estricto. La idea es que un cambio de forma en la API
no tire abajo todo el dashboard, sino que como mucho falte un dato.
"""

from __future__ import annotations

from pydantic import BaseModel


class Session(BaseModel):
    """Metadata de una sesión (carrera, clasificación, práctica, etc.)."""

    session_key: int
    session_name: str | None = None
    session_type: str | None = None
    location: str | None = None
    country_name: str | None = None
    circuit_short_name: str | None = None
    date_start: str | None = None
    date_end: str | None = None
    year: int | None = None


class Driver(BaseModel):
    """Datos de un piloto dentro de una sesión."""

    driver_number: int
    full_name: str | None = None
    name_acronym: str | None = None
    team_name: str | None = None
    team_colour: str | None = None
    headshot_url: str | None = None


class Position(BaseModel):
    """Un registro puntual de posición en carrera (stream, no snapshot)."""

    date: str | None = None
    driver_number: int
    position: int | None = None


class Interval(BaseModel):
    """
    Gap al líder e interval al de adelante.

    `gap_to_leader` e `interval` pueden venir como float (segundos),
    string ("+1 LAP") o null (p.ej. el propio líder), de ahí el union.
    """

    date: str | None = None
    driver_number: int
    gap_to_leader: float | str | None = None
    interval: float | str | None = None


class Lap(BaseModel):
    """Una vuelta completada por un piloto."""

    driver_number: int
    lap_number: int | None = None
    lap_duration: float | None = None
    date_start: str | None = None
    is_pit_out_lap: bool | None = None


class Stint(BaseModel):
    """Un stint (tanda de neumáticos) de un piloto."""

    driver_number: int
    stint_number: int | None = None
    compound: str | None = None
    lap_start: int | None = None
    lap_end: int | None = None
    tyre_age_at_start: int | None = None


class Pit(BaseModel):
    """Un paso por boxes."""

    driver_number: int
    pit_duration: float | None = None
    lap_number: int | None = None
    date: str | None = None


class RaceControlMessage(BaseModel):
    """Mensaje de dirección de carrera (banderas, penalizaciones, etc.)."""

    date: str | None = None
    category: str | None = None
    flag: str | None = None
    message: str | None = None
    driver_number: int | None = None
    scope: str | None = None


class Weather(BaseModel):
    """Un registro de clima en un instante dado."""

    date: str | None = None
    air_temperature: float | None = None
    track_temperature: float | None = None
    humidity: float | None = None
    rainfall: float | None = None
    wind_speed: float | None = None


class TeamRadio(BaseModel):
    """Un audio de radio de equipo."""

    date: str | None = None
    driver_number: int
    recording_url: str | None = None
