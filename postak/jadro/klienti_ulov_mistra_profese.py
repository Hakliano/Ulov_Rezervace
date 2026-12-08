from __future__ import annotations

import unicodedata

from .klienti_models import KlientUlovMistra

SEKTOR_NAZEV_MAX_LENGTH = KlientUlovMistra._meta.get_field('sektor_nazev').max_length


def _bez_diakritiky(text: str) -> str:
    nfd = unicodedata.normalize('NFD', text or '')
    return ''.join(c for c in nfd if unicodedata.category(c) != 'Mn')


def profese_klic(text: str) -> str:
    return _bez_diakritiky((text or '').strip().lower())


def rozdel_profese(text: str) -> list[str]:
    out: list[str] = []
    for chunk in (text or '').split(','):
        part = chunk.strip()
        if part:
            out.append(part)
    return out


def profese_do_sektor_nazev(profese: list[str]) -> str:
    seen: set[str] = set()
    unikatni: list[str] = []
    for raw in profese:
        part = (raw or '').strip()
        if not part:
            continue
        klic = profese_klic(part)
        if klic in seen:
            continue
        seen.add(klic)
        unikatni.append(part)
    return ', '.join(unikatni)


def nacti_vsechny_profese() -> list[str]:
    hodnoty = KlientUlovMistra.objects.exclude(sektor_nazev='').values_list('sektor_nazev', flat=True)
    kanon: dict[str, str] = {}
    for radek in hodnoty:
        for profese in rozdel_profese(radek):
            klic = profese_klic(profese)
            if klic not in kanon:
                kanon[klic] = profese
    return sorted(kanon.values(), key=lambda p: profese_klic(p))


def delka_sektor_nazev(text: str) -> int:
    return len(text or '')