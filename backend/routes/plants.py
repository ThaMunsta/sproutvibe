import asyncio
import logging
import os
import uuid
from datetime import datetime
from typing import Literal

import aiofiles
import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

import house_plants
from ai import (
    CareAdvisor,
    CareProviderError,
    CareRecommendation,
    CareTask,
    PlantIdentity,
    ProviderNotConfigured,
)
from core.config import USER_AGENT
from core.database import get_db
from core.security import get_current_user
from models.plant import Plant
from models.user import User

router = APIRouter(prefix="/plants", tags=["plants"])
logger = logging.getLogger("planta")

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

WATERING_TO_DAYS = {"Frequent": 2, "Average": 7, "Minimum": 14, "None": 30}


def _clean(value):
    """Return None if Perenual returned a paywall/upgrade message, otherwise the value."""
    if isinstance(value, str) and value.startswith("Upgrade Plans"):
        return None
    return value


def _clean_list(value) -> list[str] | None:
    """Normalise sunlight/etc which may be a list or a paywall string."""
    if value is None:
        return None
    if isinstance(value, list):
        cleaned = [
            v
            for v in value
            if not (isinstance(v, str) and v.startswith("Upgrade Plans"))
        ]
        return cleaned or None
    return None  # was a paywall string


class SpeciesResult(BaseModel):
    id: str
    common_name: str
    scientific_name: str
    thumbnail: str | None
    watering: str | None
    watering_days: int | None
    sunlight: list[str] | None
    cycle: str | None
    description: str | None
    source: str = "perenual"  # guide | perenual | inaturalist | floracodex
    # From our own list of common plants
    light: str | None = None
    care: list[CareTask] = []
    outdoors: bool = False  # mostly grown outside


def _from_guide(plant: house_plants.HousePlant) -> SpeciesResult:
    return SpeciesResult(
        id=plant.id,
        common_name=plant.name,
        scientific_name=plant.species,
        thumbnail=None,
        watering=None,
        watering_days=None,
        sunlight=None,
        cycle=None,
        description=None,
        source="guide",
        light=plant.light,
        care=plant.care,
        outdoors=plant.outdoors,
    )


def _with_advice(species: SpeciesResult) -> SpeciesResult:
    """Add our own advice, whichever database the species came from."""
    if known := house_plants.advice_for(species.scientific_name):
        species.light, species.care = known.light, known.care
        species.outdoors = known.outdoors
    return species


def _resolve_api_key(
    key_name: str, user_id: int, db: Session, *, allow_env_fallback: bool = True
) -> str | None:
    """Read API key from user settings first, fall back to environment variable.

    Pass allow_env_fallback=False for demo users to prevent them from using
    server-level API keys at the operator's expense.
    """
    from core.crypto import decrypt_value
    from models.setting import Setting

    row = (
        db.query(Setting)
        .filter(Setting.user_id == user_id, Setting.key == key_name)
        .first()
    )
    if row and row.value:
        return decrypt_value(row.value)
    if allow_env_fallback:
        return os.getenv(key_name.upper())
    return None


async def _search_perenual(q: str, api_key: str) -> list[SpeciesResult]:
    """Search Perenual. Returns [] on any error so other sources can still contribute."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://perenual.com/api/species-list",
                params={"key": api_key, "q": q, "page": 1},
            )
            if not resp.is_success:
                return []
            data = resp.json().get("data", [])
        results = []
        for item in data[:10]:
            watering = _clean(item.get("watering"))
            sci = item.get("scientific_name", [])
            results.append(
                SpeciesResult(
                    id=str(item["id"]),
                    common_name=item.get("common_name", ""),
                    scientific_name=sci[0] if sci else "",
                    thumbnail=item.get("default_image", {}).get("thumbnail")
                    if item.get("default_image")
                    else None,
                    watering=watering,
                    watering_days=WATERING_TO_DAYS.get(watering),
                    sunlight=_clean_list(item.get("sunlight")),
                    cycle=_clean(item.get("cycle")),
                    description=None,
                    source="perenual",
                )
            )
        return results
    except Exception:
        return []


async def _search_inaturalist(q: str) -> list[SpeciesResult]:
    """Search iNaturalist taxa. No API key required."""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                "https://api.inaturalist.org/v1/taxa",
                params={"q": q, "rank": "species", "taxon_id": 47126, "per_page": 10},
                headers={"User-Agent": USER_AGENT},
            )
            if not resp.is_success:
                return []
        results = []
        for item in resp.json().get("results", []):
            photo = item.get("default_photo") or {}
            results.append(
                SpeciesResult(
                    id=str(item["id"]),
                    common_name=item.get("preferred_common_name") or "",
                    scientific_name=item.get("name", ""),
                    thumbnail=photo.get("square_url"),
                    watering=None,
                    watering_days=None,
                    sunlight=None,
                    cycle=None,
                    description=None,
                    source="inaturalist",
                )
            )
        return results
    except Exception:
        return []


async def _search_floracodex(q: str, api_key: str) -> list[SpeciesResult]:
    """Search FloraCodex. Returns [] on any error."""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                "https://api.floracodex.com/v1/species/search",
                params={"q": q, "limit": 10, "page": 0, "key": api_key},
                headers={"User-Agent": USER_AGENT},
            )
            if not resp.is_success:
                return []
        results = []
        for item in resp.json().get("data", []):
            results.append(
                SpeciesResult(
                    id=str(item["id"]),
                    common_name=item.get("common_name") or "",
                    scientific_name=item.get("scientific_name", ""),
                    thumbnail=item.get("image_url"),
                    watering=None,
                    watering_days=None,
                    sunlight=None,
                    cycle=None,
                    description=None,
                    source="floracodex",
                )
            )
        return results
    except Exception:
        return []


@router.get("/species/search", response_model=list[SpeciesResult])
async def search_species(
    q: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    env_ok = not current_user.is_demo
    perenual_key = _resolve_api_key(
        "perenual_api_key", current_user.id, db, allow_env_fallback=env_ok
    )
    floracodex_key = _resolve_api_key(
        "floracodex_api_key", current_user.id, db, allow_env_fallback=env_ok
    )

    async def nothing() -> list[SpeciesResult]:
        return []

    # Ours first (common house plants, with advice), then Perenual (has some
    # care data), iNaturalist and FloraCodex.
    sources = await asyncio.gather(
        _search_perenual(q, perenual_key) if perenual_key else nothing(),
        _search_inaturalist(q),
        _search_floracodex(q, floracodex_key) if floracodex_key else nothing(),
    )

    # Merge the same species, also when one of them uses its older name. The
    # first result stays, with a photo from the others if it has none.
    merged: dict[str, SpeciesResult] = {}
    ours = [_from_guide(plant) for plant in house_plants.search(q)]
    for result in [*ours, *(r for results in sources for r in results)]:
        key = house_plants.current_name(result.scientific_name)
        if key:
            first = merged.setdefault(key, result)
            first.thumbnail = first.thumbnail or result.thumbnail

    return [_with_advice(result) for result in list(merged.values())[:20]]


class WikiDescription(BaseModel):
    description: str | None
    thumbnail: str | None


async def _wikipedia(scientific_name: str) -> WikiDescription:
    """Look a plant up on Wikipedia by scientific name. Empty if that fails."""
    wiki_name = scientific_name.replace(" ", "_")
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:
            resp = await client.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{wiki_name}",
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
        data = resp.json()
        # The first three sentences, to keep it concise
        sentences = (data.get("extract") or "").split(". ")
        description = ". ".join(sentences[:3]).strip()
        if len(sentences) > 3:
            description += "."
        return WikiDescription(
            description=description or None,
            thumbnail=(data.get("thumbnail") or {}).get("source"),
        )
    except Exception as exc:
        # The app works without it, but it should be possible to see why.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning("Wikipedia lookup failed: %s", status or type(exc).__name__)
        return WikiDescription(description=None, thumbnail=None)


@router.get("/species/wiki-description", response_model=WikiDescription)
async def wiki_description(
    scientific_name: str, current_user: User = Depends(get_current_user)
):
    """Fetch description and thumbnail from Wikipedia — free, no API key required."""
    return await _wikipedia(scientific_name)


@router.post("/species/ai-care", response_model=CareRecommendation)
async def ai_care(
    body: PlantIdentity,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return await CareAdvisor(db).recommend(
            body,
            user_id=current_user.id,
            allow_env_fallback=not current_user.is_demo,
        )
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except CareProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/species/{species_id}", response_model=SpeciesResult)
async def get_species(
    species_id: str,
    source: str = "perenual",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _with_advice(await _get_species(species_id, source, db, current_user))


async def _get_species(
    species_id: str, source: str, db: Session, current_user: User
) -> SpeciesResult:
    if source == "guide":
        known = house_plants.get(species_id)
        if not known:
            raise HTTPException(status_code=404, detail="Species not found")
        species = _from_guide(known)
        wiki = await _wikipedia(species.scientific_name)
        species.description, species.thumbnail = wiki.description, wiki.thumbnail
        return species

    if source == "inaturalist":
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                f"https://api.inaturalist.org/v1/taxa/{species_id}",
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results:
            raise HTTPException(status_code=404, detail="Species not found")
        item = results[0]
        photo = item.get("default_photo") or {}
        scientific_name = item.get("name", "")
        description = (await _wikipedia(scientific_name)).description
        return SpeciesResult(
            id=str(item["id"]),
            common_name=item.get("preferred_common_name") or "",
            scientific_name=scientific_name,
            thumbnail=photo.get("medium_url") or photo.get("square_url"),
            watering=None,
            watering_days=None,
            sunlight=None,
            cycle=None,
            description=description,
            source="inaturalist",
        )

    if source == "floracodex":
        api_key = _resolve_api_key(
            "floracodex_api_key",
            current_user.id,
            db,
            allow_env_fallback=not current_user.is_demo,
        )
        if not api_key:
            raise HTTPException(
                status_code=503, detail="FloraCodex API key not configured."
            )
        async with httpx.AsyncClient(timeout=8) as client:
            resp = await client.get(
                f"https://api.floracodex.com/v1/species/{species_id}",
                params={"key": api_key},
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
        item = resp.json()
        scientific_name = item.get("scientific_name", "")
        common_name = item.get("common_name") or ""
        if not common_name:
            for cn in item.get("common_names", []):
                english = cn.get("ENGLISH") or cn.get("english") or []
                if english:
                    common_name = english[0]
                    break
        description = (await _wikipedia(scientific_name)).description
        return SpeciesResult(
            id=str(item["id"]),
            common_name=common_name,
            scientific_name=scientific_name,
            thumbnail=item.get("image_url"),
            watering=None,
            watering_days=None,
            sunlight=None,
            cycle=None,
            description=description,
            source="floracodex",
        )

    # Default: Perenual
    api_key = _resolve_api_key(
        "perenual_api_key",
        current_user.id,
        db,
        allow_env_fallback=not current_user.is_demo,
    )
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Perenual API key not configured.",
        )
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"https://perenual.com/api/species/details/{species_id}",
            params={"key": api_key},
        )
        if resp.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="Perenual daily request limit reached (100/day on free plan). Try again tomorrow.",
            )
        resp.raise_for_status()
        item = resp.json()
    watering = _clean(item.get("watering"))
    sci = item.get("scientific_name", [])
    scientific_name = sci[0] if sci else ""
    desc_sections = item.get("description", [])
    description = _clean(desc_sections[0].get("description") if desc_sections else None)
    if not description and scientific_name:
        description = (await _wikipedia(scientific_name)).description
    return SpeciesResult(
        id=str(item["id"]),
        common_name=item.get("common_name", ""),
        scientific_name=scientific_name,
        thumbnail=item.get("default_image", {}).get("thumbnail")
        if item.get("default_image")
        else None,
        watering=watering,
        watering_days=WATERING_TO_DAYS.get(watering),
        sunlight=_clean_list(item.get("sunlight")),
        cycle=_clean(item.get("cycle")),
        description=description,
        source="perenual",
    )


Outdoors = Literal["open", "covered"]  # covered: outside, but rain doesn't reach it


class PlantOut(BaseModel):
    id: int
    name: str
    species: str | None
    photo_url: str | None
    location: str | None
    outdoors: Outdoors | None
    notes: str | None
    acquired_on: datetime | None
    created_at: datetime

    class Config:
        from_attributes = True


class PlantCreate(BaseModel):
    name: str
    species: str | None = None
    photo_url: str | None = None
    location: str | None = None
    outdoors: Outdoors | None = None
    notes: str | None = None
    acquired_on: datetime | None = None


class PlantUpdate(BaseModel):
    name: str | None = None
    species: str | None = None
    location: str | None = None
    # Unlike the others this can be set to null, which means indoors
    outdoors: Outdoors | None = None
    notes: str | None = None
    acquired_on: datetime | None = None


class PlantHealthSummary(BaseModel):
    plant_id: int
    health: str


@router.get("/health-summary", response_model=list[PlantHealthSummary])
def health_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the most recent journal-entry health value for each of the user's plants."""
    from sqlalchemy import func

    from models.journal import JournalEntry

    subq = (
        db.query(
            JournalEntry.plant_id,
            func.max(JournalEntry.entry_date).label("max_date"),
        )
        .join(Plant, Plant.id == JournalEntry.plant_id)
        .filter(Plant.owner_id == current_user.id, JournalEntry.health.isnot(None))
        .group_by(JournalEntry.plant_id)
        .subquery()
    )
    rows = (
        db.query(JournalEntry.plant_id, JournalEntry.health)
        .join(
            subq,
            (JournalEntry.plant_id == subq.c.plant_id)
            & (JournalEntry.entry_date == subq.c.max_date),
        )
        .all()
    )
    return [{"plant_id": r.plant_id, "health": r.health} for r in rows]


@router.get("/", response_model=list[PlantOut])
def list_plants(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    return db.query(Plant).filter(Plant.owner_id == current_user.id).all()


async def _mirror_photo(url: str) -> str | None:
    """Download an external photo URL and save it locally; return the local path."""
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
        ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
        filename = f"{uuid.uuid4()}{ext}"
        path = os.path.join(UPLOAD_DIR, filename)
        async with aiofiles.open(path, "wb") as f:
            await f.write(resp.content)
        return f"/uploads/{filename}"
    except Exception:
        return url  # fall back to original URL rather than losing the photo


@router.post("/", response_model=PlantOut, status_code=201)
async def create_plant(
    data: PlantCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if data.photo_url and data.photo_url.startswith("http"):
        data = data.model_copy(
            update={"photo_url": await _mirror_photo(data.photo_url)}
        )
    plant = Plant(**data.model_dump(), owner_id=current_user.id)
    db.add(plant)
    db.commit()
    db.refresh(plant)
    return plant


@router.get("/{plant_id}", response_model=PlantOut)
def get_plant(
    plant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plant = (
        db.query(Plant)
        .filter(Plant.id == plant_id, Plant.owner_id == current_user.id)
        .first()
    )
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    return plant


@router.patch("/{plant_id}", response_model=PlantOut)
def update_plant(
    plant_id: int,
    data: PlantUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plant = (
        db.query(Plant)
        .filter(Plant.id == plant_id, Plant.owner_id == current_user.id)
        .first()
    )
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    before = (plant.species, plant.outdoors)
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(plant, field, value)
    if "outdoors" in data.model_fields_set:
        plant.outdoors = data.outdoors
    if (plant.species, plant.outdoors) != before:
        # What it needs in winter depends on the one, the weather on the other
        for schedule in plant.care_schedules:
            schedule.reschedule()
    db.commit()
    db.refresh(plant)
    return plant


@router.delete("/{plant_id}", status_code=204)
def delete_plant(
    plant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plant = (
        db.query(Plant)
        .filter(Plant.id == plant_id, Plant.owner_id == current_user.id)
        .first()
    )
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    db.delete(plant)
    db.commit()


@router.post("/{plant_id}/photo", response_model=PlantOut)
async def upload_photo(
    plant_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plant = (
        db.query(Plant)
        .filter(Plant.id == plant_id, Plant.owner_id == current_user.id)
        .first()
    )
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    ext = os.path.splitext(file.filename)[1]
    filename = f"{uuid.uuid4()}{ext}"
    path = os.path.join(UPLOAD_DIR, filename)
    async with aiofiles.open(path, "wb") as f:
        await f.write(await file.read())
    plant.photo_url = f"/uploads/{filename}"
    db.commit()
    db.refresh(plant)
    return plant
