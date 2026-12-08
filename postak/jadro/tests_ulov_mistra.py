import json
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from jadro.klienti_constants import PROJEKT_MODERNIK, PROJEKT_ULOV_MISTRA
from jadro.klienti_models import KlientHya, KlientModernik, KlientUlovMistra
from jadro.klienti_ulov_mistra_import import (
    ULOV_MISTRA_IMPORT_POLE,
    staging_cesta,
    validuj_import_json,
)


def _radek(**kwargs):
    base = {pole: '' for pole in ULOV_MISTRA_IMPORT_POLE}
    base.update(kwargs)
    return base


@override_settings(POSTAK_PREFIX='')
class UlovMistraIntegraceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('u', password='x')
        self.client.force_login(self.user)
        KlientModernik.objects.create(
            remote_id=9001,
            jmeno='MOD anchor',
            email='mod-anchor@test.cz',
            stav='lead_pred_webu',
            remote_upraveno='2026-01-01T12:00:00+01:00',
        )
        self.mod_count = KlientModernik.objects.count()
        self.hya_count = KlientHya.objects.count()

    def tearDown(self):
        KlientUlovMistra.objects.filter(jmeno__startswith='TEST_ULOV_').delete()

    @patch('jadro.klienti_views._fetch_meta', return_value=([], [], []))
    def test_seznam_tri_projektu(self, _meta):
        KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_seznam',
            email='ulov1@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
        )
        r = self.client.get(reverse('klienti'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'ULOV MISTRA')
        self.assertContains(r, 'Moderník')
        self.assertContains(r, 'HereYouAre')

    @patch('jadro.klienti_views._fetch_meta', return_value=([], [], []))
    def test_filtr_projekt(self, _meta):
        KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_filtr',
            email='ulov2@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
        )
        r = self.client.get(reverse('klienti'), {'projekt': PROJEKT_ULOV_MISTRA})
        self.assertContains(r, 'TEST_ULOV_filtr')
        self.assertNotContains(r, 'MOD anchor')

    @patch('jadro.klienti_views._fetch_meta', return_value=([], [], []))
    def test_detail_a_editace(self, _meta):
        k = KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_detail',
            email='ulov3@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
            sektor_nazev='Kadeřník',
        )
        r = self.client.get(reverse('klient_detail', args=[PROJEKT_ULOV_MISTRA, k.pk]))
        self.assertContains(r, 'Kadeřník')
        r2 = self.client.post(
            reverse('klient_detail', args=[PROJEKT_ULOV_MISTRA, k.pk]),
            {'jmeno': 'TEST_ULOV_detail_upr', 'email': 'ulov3@test.cz', 'stav': 'lead_pred_webu'},
        )
        self.assertEqual(r2.status_code, 302)
        k.refresh_from_db()
        self.assertEqual(k.jmeno, 'TEST_ULOV_detail_upr')

    @patch('jadro.klienti_views._fetch_meta', return_value=([], [], []))
    def test_zmena_stavu(self, _meta):
        k = KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_stav',
            email='ulov4@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
        )
        r = self.client.post(
            reverse('klient_stav', args=[PROJEKT_ULOV_MISTRA, k.pk]),
            {'stav': 'ma_zajem'},
        )
        self.assertEqual(r.status_code, 302)
        k.refresh_from_db()
        self.assertEqual(k.stav, 'ma_zajem')

    @patch('jadro.klienti_views._fetch_meta', return_value=([], [], []))
    def test_vyhledavani_profese(self, _meta):
        KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_profese',
            email='ulov5@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
            sektor_nazev='Zedník, Malíř',
        )
        r = self.client.get(reverse('klienti'), {'q': 'Zedník'})
        self.assertContains(r, 'TEST_ULOV_profese')

    def _import_payload(self):
        radky = []
        for i in range(5):
            radky.append(_radek(
                jmeno=f'TEST_ULOV_imp_{i}',
                email=f'ulov_imp_{i}@test.cz',
                telefon=f'+42060{i:07d}',
                sektor_nazev='Tesař',
            ))
        return json.dumps(radky)

    def test_import_staging_gps_cely_proces(self):
        """Regrese: Decimal v GPS musí projít staging JSON (nahraj → náhled → potvrď)."""
        radky = [
            _radek(
                jmeno='TEST_ULOV_gps_dec',
                email='ulov_gps_dec@test.cz',
                telefon='+420777123456',
                latitude='49.1950612',
                longitude='16.6068371',
            ),
            _radek(
                jmeno='TEST_ULOV_gps_null',
                email='ulov_gps_null@test.cz',
                telefon='+420777123457',
                latitude='',
                longitude='',
            ),
        ]
        payload = json.dumps(radky)
        soubor = BytesIO(payload.encode('utf-8'))
        soubor.name = 'kontakty-gps.json'

        r1 = self.client.post(
            reverse('klienti_import_ulov_mistra'),
            {'akce': 'nahrat', 'soubor': soubor},
        )
        self.assertEqual(r1.status_code, 200, r1.content[:500])
        self.assertContains(r1, 'Nových k importu')

        token = self.client.session.get('ulov_mistra_import_token')
        self.assertTrue(token)
        staging_raw = json.loads(staging_cesta(token).read_text(encoding='utf-8'))
        self.assertEqual(len(staging_raw['nove']), 2)
        self.assertEqual(staging_raw['nove'][0]['latitude'], '49.1950612')
        self.assertEqual(staging_raw['nove'][0]['longitude'], '16.6068371')
        self.assertIsNone(staging_raw['nove'][1]['latitude'])
        self.assertIsNone(staging_raw['nove'][1]['longitude'])

        r2 = self.client.post(
            reverse('klienti_import_ulov_mistra'),
            {'akce': 'potvrdit'},
        )
        self.assertEqual(r2.status_code, 302, r2.content[:500])

        s_gps = KlientUlovMistra.objects.get(jmeno='TEST_ULOV_gps_dec')
        self.assertEqual(s_gps.latitude, Decimal('49.1950612'))
        self.assertEqual(s_gps.longitude, Decimal('16.6068371'))
        s_null = KlientUlovMistra.objects.get(jmeno='TEST_ULOV_gps_null')
        self.assertIsNone(s_null.latitude)
        self.assertIsNone(s_null.longitude)

    def test_import_pet_a_opakovany(self):
        soubor = BytesIO(self._import_payload().encode('utf-8'))
        soubor.name = 'kontakty.json'
        r1 = self.client.post(
            reverse('klienti_import_ulov_mistra'),
            {'akce': 'nahrat', 'soubor': soubor},
        )
        self.assertEqual(r1.status_code, 200)
        self.assertContains(r1, 'Nových k importu')
        r2 = self.client.post(
            reverse('klienti_import_ulov_mistra'),
            {'akce': 'potvrdit'},
        )
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(KlientUlovMistra.objects.filter(jmeno__startswith='TEST_ULOV_imp_').count(), 5)

        soubor2 = BytesIO(self._import_payload().encode('utf-8'))
        soubor2.name = 'kontakty.json'
        r3 = self.client.post(
            reverse('klienti_import_ulov_mistra'),
            {'akce': 'nahrat', 'soubor': soubor2},
        )
        self.assertContains(r3, 'Duplicitních')
        self.assertEqual(KlientUlovMistra.objects.filter(jmeno__startswith='TEST_ULOV_imp_').count(), 5)

    def test_validace_ico_nula(self):
        v = validuj_import_json([
            _radek(jmeno='TEST_ULOV_ico', email='ico@test.cz', ico='01234567'),
        ])
        self.assertEqual(len(v.nove), 1)
        self.assertEqual(v.nove[0]['ico'], '01234567')

    @patch('jadro.klienti_views.synchronizuj_modernik_jako_tlacitko', return_value={'ok': True, 'updated': 0})
    def test_sync_modernik_beze_zmeny_dat(self, _sync):
        r = self.client.post(reverse('klienti_sync_modernik'))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(KlientModernik.objects.count(), self.mod_count)

    def test_anchor_modernik_nezmenen(self):
        self.assertEqual(KlientModernik.objects.count(), self.mod_count)
        self.assertEqual(KlientHya.objects.count(), self.hya_count)

    def test_import_stranka_v_seznamu(self):
        r = self.client.get(reverse('klienti'))
        self.assertContains(r, 'Import JSON')