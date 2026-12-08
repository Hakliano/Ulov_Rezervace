from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.utils import timezone

from .klienti_models import KlientUlovMistra, KlientUlovMistraStavHistorie
from .klienti_ulov_mistra_import import VYCHOZI_STAV, validovat_kontakt_ulov_mistra
from .klienti_ulov_mistra_profese import SEKTOR_NAZEV_MAX_LENGTH, delka_sektor_nazev
from .obchodni_stavy import OBCHODNI_STAV_KODY, OBCHODNI_STAV_LABELS, kanon_z_api_stavu


class UlovMistraChybaFormulare(Exception):
    pass


def _decimal_gps(raw):
    if raw is None or raw == '':
        return None
    try:
        return Decimal(str(raw).strip().replace(',', '.'))
    except (InvalidOperation, ValueError):
        return None


def _pole_z_postu(post) -> dict:
    sektor_nazev = (post.get('sektor_nazev') or '').strip()
    if delka_sektor_nazev(sektor_nazev) > SEKTOR_NAZEV_MAX_LENGTH:
        raise UlovMistraChybaFormulare(
            f'Profese (celkem {delka_sektor_nazev(sektor_nazev)} znaků) překračují limit '
            f'{SEKTOR_NAZEV_MAX_LENGTH} znaků. Zkraťte výběr.',
        )
    return {
        'jmeno': (post.get('jmeno') or '').strip()[:200],
        'email': (post.get('email') or '').strip()[:254],
        'telefon': (post.get('telefon') or '').strip()[:200],
        'web': (post.get('web') or '').strip()[:400],
        'ico': (post.get('ico') or '').strip()[:20],
        'adresa': (post.get('adresa') or '').strip(),
        'mesto': (post.get('mesto') or '').strip()[:120],
        'cast_obce': (post.get('cast_obce') or '').strip()[:120],
        'sektor_nazev': sektor_nazev,
        'poznamka': (post.get('poznamka') or '').strip(),
        'latitude': _decimal_gps(post.get('latitude')),
        'longitude': _decimal_gps(post.get('longitude')),
    }


def vytvorit_z_formulare(post) -> KlientUlovMistra:
    fields = _pole_z_postu(post)
    chyba = validovat_kontakt_ulov_mistra(
        jmeno=fields['jmeno'],
        email=fields['email'],
        telefon=fields['telefon'],
        ico=fields['ico'],
    )
    if chyba:
        raise UlovMistraChybaFormulare(chyba)
    stav = kanon_z_api_stavu(post.get('stav') or VYCHOZI_STAV)
    if stav not in OBCHODNI_STAV_KODY:
        stav = VYCHOZI_STAV
    return KlientUlovMistra.objects.create(
        **fields,
        stav=stav,
        stav_label=OBCHODNI_STAV_LABELS.get(stav, ''),
    )


def ulozit_z_formulare(klient: KlientUlovMistra, post, *, kdo: str = '') -> bool:
    pred_stav = klient.stav
    fields = _pole_z_postu(post)
    chyba = validovat_kontakt_ulov_mistra(
        jmeno=fields['jmeno'],
        email=fields['email'],
        telefon=fields['telefon'],
        ico=fields['ico'],
        exclude_id=klient.pk,
    )
    if chyba:
        raise UlovMistraChybaFormulare(chyba)
    stav = kanon_z_api_stavu(post.get('stav') or klient.stav)
    if stav not in OBCHODNI_STAV_KODY:
        stav = klient.stav
    fields['stav'] = stav
    fields['stav_label'] = OBCHODNI_STAV_LABELS.get(stav, klient.stav_label)

    changed = False
    for key, val in fields.items():
        if getattr(klient, key) != val:
            setattr(klient, key, val)
            changed = True
    if not changed:
        return False
    klient.save()
    if pred_stav != klient.stav:
        KlientUlovMistraStavHistorie.objects.create(
            klient=klient,
            stav=klient.stav,
            stav_pred=pred_stav,
            stav_label=klient.stav_label,
            kdo=kdo,
            kdy=timezone.now(),
        )
    return True


def zmenit_stav(klient: KlientUlovMistra, stav: str, *, kdo: str = '') -> None:
    kod = kanon_z_api_stavu(stav)
    if kod not in OBCHODNI_STAV_KODY:
        return
    pred = klient.stav
    if pred == kod:
        return
    klient.stav = kod
    klient.stav_label = OBCHODNI_STAV_LABELS.get(kod, '')
    klient.save(update_fields=['stav', 'stav_label', 'upraveno'])
    KlientUlovMistraStavHistorie.objects.create(
        klient=klient,
        stav=kod,
        stav_pred=pred,
        stav_label=klient.stav_label,
        kdo=kdo,
        kdy=timezone.now(),
    )