"""Previsão secundária: coordenadas fixas, cache de uma hora e nenhuma IA."""
from datetime import datetime, timezone
import json
import math
import logging
from pathlib import Path
import threading
import time
import requests
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

LOCATIONS = json.loads((Path(__file__).with_name("planning_locations.json")).read_text(encoding="utf-8"))
_cache = {}
_failures = {}
_lock = threading.Lock()
DAILY = ["weather_code", "temperature_2m_min", "temperature_2m_max", "precipitation_probability_max", "precipitation_sum"]


def parse_forecast(data):
    daily = data["daily"]
    dates = daily["time"]
    if not isinstance(dates, list) or len(dates) != 7:
        raise ValueError("Incomplete forecast")
    for key in DAILY:
        if not isinstance(daily.get(key), list) or len(daily[key]) != len(dates):
            raise ValueError("Incomplete forecast")
    units = data["daily_units"]
    if any(units.get(key) != value for key, value in {
        "temperature_2m_min": "°C", "temperature_2m_max": "°C",
        "precipitation_probability_max": "%", "precipitation_sum": "mm"
    }.items()):
        raise ValueError("Unexpected units")
    days = []
    for index, date in enumerate(dates):
        datetime.strptime(date, "%Y-%m-%d")
        row = {key: daily[key][index] for key in DAILY}
        for value in row.values():
            if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError("Invalid forecast value")
        if row["precipitation_probability_max"] is not None and not 0 <= row["precipitation_probability_max"] <= 100:
            raise ValueError("Invalid probability")
        days.append({"date": date, **row})
    if dates != sorted(set(dates)):
        raise ValueError("Invalid dates")
    return {"days": days, "timezone": data["timezone"]}


def forecast_parameters(location):
    return {"latitude": location[1], "longitude": location[2], "daily": ",".join(DAILY),
            "timezone": "auto", "forecast_days": 7, "temperature_unit": "celsius",
            "precipitation_unit": "mm"}


def forecast_url(slug):
    location = LOCATIONS.get(slug)
    return ("https://api.open-meteo.com/v1/forecast?" + urlencode(forecast_parameters(location))
            if location else None)


def get_weather(slug):
    """Consulta sete dias de previsão para a capital e reutiliza respostas por uma hora."""
    location = LOCATIONS.get(slug)
    if not location:
        return {"status": "unavailable", "message": "Previsão ainda não disponível para este destino."}
    url = forecast_url(slug)
    with _lock:
        now = time.monotonic()
        saved = _cache.get(slug)
        if saved and now - saved[0] < 3600:
            return {**saved[1], "cached": True}
        failure = _failures.get(slug)
    # A consulta externa não mantém o lock global, evitando bloquear outros países.
    if not failure or now - failure[0] >= 60:
        try:
            response = requests.get("https://api.open-meteo.com/v1/forecast", params=forecast_parameters(location), timeout=(5, 15))
            response.raise_for_status()
            result = {"status": "ok", "city": location[0], **parse_forecast(response.json()),
                      "collected_at": datetime.now(timezone.utc).isoformat(), "cached": False,
                      "source_url": "https://open-meteo.com/"}
            with _lock:
                _cache[slug] = (time.monotonic(), result)
                _failures.pop(slug, None)
            return result
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            code = (f"UPSTREAM_HTTP_{status}" if status else
                    "UPSTREAM_TIMEOUT" if isinstance(exc, requests.Timeout) else
                    "UPSTREAM_NETWORK" if isinstance(exc, requests.RequestException) else
                    "INVALID_FORECAST")
            logger.warning("Clima indisponível: destino=%s erro=%s", slug, code)
            failure = (time.monotonic(), code)
            with _lock:
                _failures[slug] = failure
    # Sem dados vencidos: o cliente pode consultar a mesma API pública diretamente.
    return {"status": "unavailable", "city": location[0], "forecast_url": url,
            "error_code": failure[1],
            "message": "Previsão temporariamente indisponível. Tente novamente em um minuto."}
