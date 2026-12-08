from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder

from .klienti_models import KlientUlovMistra
from .kontakt_odkazy import normalizuj_telefon_cisla
from .obchodni_stavy import OBCHODNI_STAV_LABELS

ULOV_MISTRA_IMPORT_POLE = (
    'jmeno',
    'email',
    'telefon',
    'web',
    'ico',
    'adresa',
    'mesto',
    'cast_obce',
    'latitude',
    'longitude',
    'sektor_nazev',
    'poznamka',
)
ULOV_MISTRA_POLE_SET = frozenset(ULOV_MISTRA_IMPORT_POLE)
VYCHOZI_STAV = 'lead_pred_webu'
MAX_RADKU = 10_000
UKAZKA_CHYB = 30
UKAZKA_DUPLICIT = 20


@dataclass
class ValidacniVysledek:
    ok: bool
    chyba_struktury: str = ''
    radky_celkem: int = 0
    nove: list[dict] = field(default_factory=list)
    duplicitni: list[dict] = field(default_factory=list)
    chybne: list[dict] = field(default_factory=list)


def _staging_dir() -> Path:
    d = Path(settings.BASE_DIR) / 'var' / 'ulov_mistra_import'
    d.mkdir(parents=True, exist_ok=True)
    return d


def staging_cesta(token: str) -> Path:
    safe = (token or '').strip()
    if not safe or not all(c in '0123456789abcdef-' for c in safe):
        raise ValueError('neplatný token')
    return _staging_dir() / f'{safe}.json'


def _normalizuj_email(raw) -> str:
    return (str(raw or '').strip().lower())[:254]


def _text_pole(raw, max_len: int) -> str:
    if raw is None:
        return ''
    return str(raw).strip()[:max_len]


def _ico_pole(raw) -> str:
    if raw is None:
        return ''
    return str(raw).strip()[:20]


def _decimal_gps(raw):
    if raw is None or raw == '':
        return None
    try:
        return Decimal(str(raw).strip().replace(',', '.'))
    except (InvalidOperation, ValueError):
        raise ValueError('neplatné GPS')


def _gps_z_json(raw):
    """Obnoví Decimal z JSON stagingu (DjangoJSONEncoder ukládá Decimal jako řetězec)."""
    if raw is None or raw == '':
        return None
    if isinstance(raw, Decimal):
        return raw
    try:
        return Decimal(str(raw).strip().replace(',', '.'))
    except (InvalidOperation, ValueError):
        return None


def _extrahuj_radky(data) -> tuple[list | None, str]:
    if isinstance(data, list):
        return data, ''
    if isinstance(data, dict):
        for key in ('kontakty', 'leads', 'data', 'items'):
            val = data.get(key)
            if isinstance(val, list):
                return val, ''
        return None, 'Kořenový objekt musí obsahovat pole kontaktů (např. „kontakty“).'
    return None, 'JSON musí být pole kontaktů nebo objekt s polem kontaktů.'


def _index_existujicich():
    by_ico: dict[str, set[int]] = {}
    by_email: dict[str, set[int]] = {}
    by_phone: dict[str, set[int]] = {}
    for k in KlientUlovMistra.objects.only('id', 'ico', 'email', 'telefon'):
        ico = _ico_pole(k.ico)
        if ico:
            by_ico.setdefault(ico, set()).add(k.id)
        em = _normalizuj_email(k.email)
        if em:
            by_email.setdefault(em, set()).add(k.id)
        tel = normalizuj_telefon_cisla(k.telefon)
        if tel:
            by_phone.setdefault(tel, set()).add(k.id)
    return by_ico, by_email, by_phone


def _shoda_existujici(ico, email, telefon, idx):
    by_ico, by_email, by_phone = idx
    ids: set[int] = set()
    if ico and ico in by_ico:
        ids |= by_ico[ico]
    if email and email in by_email:
        ids |= by_email[email]
    if telefon and telefon in by_phone:
        ids |= by_phone[telefon]
    return ids


def duplicita_kontaktu_ulov_mistra(*, ico='', email='', telefon='', exclude_id=None) -> str | None:
    ico_k = _ico_pole(ico)
    em = _normalizuj_email(email)
    tel = normalizuj_telefon_cisla(telefon)
    idx = _index_existujicich()
    ids = _shoda_existujici(ico_k, em, tel, idx)
    if exclude_id is not None:
        ids.discard(int(exclude_id))
    if len(ids) > 1:
        return 'Nejednoznačná shoda s více existujícími kontakty (IČO / e-mail / telefon).'
    if len(ids) == 1:
        return 'Kontakt s tímto IČO, e-mailem nebo telefonem už v ULOV MISTRA existuje.'
    return None


def validovat_kontakt_ulov_mistra(*, jmeno, email, telefon, ico='', exclude_id=None) -> str | None:
    if not (jmeno or '').strip():
        return 'Chybí povinné jméno / název.'
    em = _normalizuj_email(email)
    tel = normalizuj_telefon_cisla(telefon)
    if not em and not tel:
        return 'Chybí e-mail i platný telefon.'
    return duplicita_kontaktu_ulov_mistra(
        ico=ico,
        email=email,
        telefon=telefon,
        exclude_id=exclude_id,
    )


def validuj_import_json(data) -> ValidacniVysledek:
    vysledek = ValidacniVysledek(ok=False)
    radky, chyba = _extrahuj_radky(data)
    if radky is None:
        vysledek.chyba_struktury = chyba
        return vysledek
    if len(radky) > MAX_RADKU:
        vysledek.chyba_struktury = f'Soubor obsahuje příliš mnoho kontaktů (max. {MAX_RADKU}).'
        return vysledek
    vysledek.radky_celkem = len(radky)
    idx = _index_existujicich()
    seen_ico: dict[str, int] = {}
    seen_email: dict[str, int] = {}
    seen_phone: dict[str, int] = {}

    for poradi, raw in enumerate(radky, start=1):
        if not isinstance(raw, dict):
            vysledek.chybne.append({'poradi': poradi, 'jmeno': '', 'duvod': 'Řádek není objekt.'})
            continue
        klice = set(raw.keys())
        if klice != ULOV_MISTRA_POLE_SET:
            navic = sorted(klice - ULOV_MISTRA_POLE_SET)
            chybi = sorted(ULOV_MISTRA_POLE_SET - klice)
            duvod = []
            if chybi:
                duvod.append(f'chybí pole: {", ".join(chybi)}')
            if navic:
                duvod.append(f'nepovolená pole: {", ".join(navic)}')
            vysledek.chybne.append({
                'poradi': poradi,
                'jmeno': _text_pole(raw.get('jmeno'), 200),
                'duvod': '; '.join(duvod) or 'neplatná struktura řádku',
            })
            continue
        jmeno = _text_pole(raw['jmeno'], 200)
        email = _normalizuj_email(raw['email'])
        telefon_txt = _text_pole(raw['telefon'], 200)
        telefon_key = normalizuj_telefon_cisla(telefon_txt)
        ico = _ico_pole(raw['ico'])
        if not jmeno:
            vysledek.chybne.append({'poradi': poradi, 'jmeno': '', 'duvod': 'Chybí povinné jméno / název.'})
            continue
        if not email and not telefon_key:
            vysledek.chybne.append({
                'poradi': poradi,
                'jmeno': jmeno,
                'duvod': 'Chybí e-mail i platný telefon.',
            })
            continue
        try:
            lat = _decimal_gps(raw['latitude'])
            lon = _decimal_gps(raw['longitude'])
        except ValueError:
            vysledek.chybne.append({'poradi': poradi, 'jmeno': jmeno, 'duvod': 'Neplatné GPS souřadnice.'})
            continue

        file_dup = []
        if ico and ico in seen_ico:
            file_dup.append('IČO')
        if email and email in seen_email:
            file_dup.append('e-mail')
        if telefon_key and telefon_key in seen_phone:
            file_dup.append('telefon')
        if len(file_dup) == 1:
            vysledek.duplicitni.append({
                'poradi': poradi,
                'jmeno': jmeno,
                'duvod': f'Duplicita v souboru ({file_dup[0]}).',
            })
            continue
        if len(file_dup) > 1:
            vysledek.chybne.append({
                'poradi': poradi,
                'jmeno': jmeno,
                'duvod': 'Nejednoznačná duplicita v souboru.',
            })
            continue

        exist_ids = _shoda_existujici(ico, email, telefon_key, idx)
        if len(exist_ids) > 1:
            vysledek.chybne.append({
                'poradi': poradi,
                'jmeno': jmeno,
                'duvod': 'Nejednoznačná shoda s více existujícími kontakty (IČO / e-mail / telefon).',
            })
            continue
        if len(exist_ids) == 1:
            vysledek.duplicitni.append({
                'poradi': poradi,
                'jmeno': jmeno,
                'duvod': 'Kontakt už v ULOV MISTRA existuje.',
            })
            continue

        zaznam = {
            'jmeno': jmeno,
            'email': email,
            'telefon': telefon_txt,
            'web': _text_pole(raw['web'], 400),
            'ico': ico,
            'adresa': _text_pole(raw['adresa'], 5000),
            'mesto': _text_pole(raw['mesto'], 120),
            'cast_obce': _text_pole(raw['cast_obce'], 120),
            'latitude': lat,
            'longitude': lon,
            'sektor_nazev': _text_pole(raw['sektor_nazev'], 500),
            'poznamka': _text_pole(raw['poznamka'], 10000),
            'stav': VYCHOZI_STAV,
            'stav_label': OBCHODNI_STAV_LABELS[VYCHOZI_STAV],
        }
        vysledek.nove.append(zaznam)
        if ico:
            seen_ico[ico] = poradi
        if email:
            seen_email[email] = poradi
        if telefon_key:
            seen_phone[telefon_key] = poradi

    vysledek.ok = not vysledek.chyba_struktury
    return vysledek


def ulozit_staging(vysledek: ValidacniVysledek) -> str:
    token = uuid.uuid4().hex
    payload = {
        'nove': vysledek.nove,
        'stats': {
            'radky_celkem': vysledek.radky_celkem,
            'nove': len(vysledek.nove),
            'duplicitni': len(vysledek.duplicitni),
            'chybne': len(vysledek.chybne),
        },
    }
    staging_cesta(token).write_text(
        json.dumps(payload, ensure_ascii=False, cls=DjangoJSONEncoder),
        encoding='utf-8',
    )
    return token


def potvrdit_import(token: str) -> dict:
    path = staging_cesta(token)
    if not path.is_file():
        return {'ok': False, 'error': 'Platnost náhledu importu vypršela — nahrajte soubor znovu.'}
    payload = json.loads(path.read_text(encoding='utf-8'))
    radky = payload.get('nove') or []
    vytvoreno = 0
    batch: list[KlientUlovMistra] = []
    for row in radky:
        batch.append(KlientUlovMistra(
            jmeno=row['jmeno'],
            email=row.get('email') or '',
            telefon=row.get('telefon') or '',
            web=row.get('web') or '',
            ico=row.get('ico') or '',
            adresa=row.get('adresa') or '',
            mesto=row.get('mesto') or '',
            cast_obce=row.get('cast_obce') or '',
            latitude=_gps_z_json(row.get('latitude')),
            longitude=_gps_z_json(row.get('longitude')),
            sektor_nazev=row.get('sektor_nazev') or '',
            poznamka=row.get('poznamka') or '',
            stav=row.get('stav') or VYCHOZI_STAV,
            stav_label=row.get('stav_label') or OBCHODNI_STAV_LABELS[VYCHOZI_STAV],
        ))
        if len(batch) >= 500:
            KlientUlovMistra.objects.bulk_create(batch)
            vytvoreno += len(batch)
            batch = []
    if batch:
        KlientUlovMistra.objects.bulk_create(batch)
        vytvoreno += len(batch)
    path.unlink(missing_ok=True)
    return {'ok': True, 'vytvoreno': vytvoreno, 'stats': payload.get('stats') or {}}


def smazat_staging(token: str) -> None:
    try:
        staging_cesta(token).unlink(missing_ok=True)
    except ValueError:
        pass