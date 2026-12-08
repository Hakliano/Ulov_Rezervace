from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from jadro.klienti_constants import PROJEKT_MODERNIK, PROJEKT_ULOV_MISTRA
from jadro.klienti_models import KlientModernik, KlientUlovMistra
from jadro.klienti_ulov_mistra import UlovMistraChybaFormulare, vytvorit_z_formulare
from jadro.klienti_ulov_mistra_profese import (
    SEKTOR_NAZEV_MAX_LENGTH,
    nacti_vsechny_profese,
    profese_do_sektor_nazev,
    profese_klic,
    rozdel_profese,
)


def _post_ulov(**kwargs):
    data = {
        'jmeno': 'TEST_ULOV_rucni',
        'email': '',
        'telefon': '',
        'web': '',
        'ico': '',
        'adresa': '',
        'mesto': '',
        'cast_obce': '',
        'latitude': '',
        'longitude': '',
        'sektor_nazev': '',
        'poznamka': '',
        'stav': 'lead_pred_webu',
    }
    data.update(kwargs)
    return data


@override_settings(POSTAK_PREFIX='')
class UlovMistraManualTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('u', password='x')
        self.client.force_login(self.user)
        KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_dup_zaklad',
            email='dup@test.cz',
            telefon='+420777888111',
            stav='lead_pred_webu',
            stav_label='Lead',
            sektor_nazev='Instalatér, Topenář',
        )

    def tearDown(self):
        KlientUlovMistra.objects.filter(jmeno__startswith='TEST_ULOV_').delete()

    def test_rucni_zalozeni_komplet(self):
        body = _post_ulov(
            jmeno='TEST_ULOV_komplet',
            email='komplet@test.cz',
            telefon='+420777111222',
            sektor_nazev='Instalatér, Topenář, Plynař',
        )
        body['projekt'] = PROJEKT_ULOV_MISTRA
        r = self.client.post(reverse('klient_novy'), body)
        self.assertEqual(r.status_code, 302)
        k = KlientUlovMistra.objects.get(jmeno='TEST_ULOV_komplet')
        self.assertEqual(k.sektor_nazev, 'Instalatér, Topenář, Plynař')
        self.assertEqual(k.stav, 'lead_pred_webu')

    def test_pouze_email(self):
        vytvorit_z_formulare(_post_ulov(jmeno='TEST_ULOV_email', email='solo-email@test.cz'))
        self.assertTrue(KlientUlovMistra.objects.filter(jmeno='TEST_ULOV_email').exists())

    def test_pouze_telefon(self):
        vytvorit_z_formulare(_post_ulov(jmeno='TEST_ULOV_tel', telefon='+420777333444'))
        self.assertTrue(KlientUlovMistra.objects.filter(jmeno='TEST_ULOV_tel').exists())

    def test_duplicita_pri_zalozeni(self):
        with self.assertRaises(UlovMistraChybaFormulare):
            vytvorit_z_formulare(_post_ulov(jmeno='TEST_ULOV_dup', email='dup@test.cz'))

    def test_profese_pomocne_funkce(self):
        self.assertEqual(
            profese_do_sektor_nazev(['Instalatér', 'topenář', 'Instalatér']),
            'Instalatér, topenář',
        )
        self.assertEqual(profese_klic('Topenář'), profese_klic('topenar'))
        seznam = nacti_vsechny_profese()
        self.assertIn('Instalatér', seznam)
        self.assertIn('Topenář', seznam)

    def test_editace_profesi(self):
        k = KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_edit',
            email='edit@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
            sektor_nazev='Zedník',
        )
        r = self.client.post(
            reverse('klient_detail', args=[PROJEKT_ULOV_MISTRA, k.pk]),
            _post_ulov(
                jmeno='TEST_ULOV_edit',
                email='edit@test.cz',
                sektor_nazev='Zedník, Malíř',
            ),
        )
        self.assertEqual(r.status_code, 302)
        k.refresh_from_db()
        self.assertEqual(rozdel_profese(k.sektor_nazev), ['Zedník', 'Malíř'])

    def test_vyhledavani_podle_profese(self):
        KlientUlovMistra.objects.create(
            jmeno='TEST_ULOV_hledat',
            email='hledat@test.cz',
            stav='lead_pred_webu',
            stav_label='Lead',
            sektor_nazev='Plynař',
        )
        r = self.client.get(reverse('klienti'), {'q': 'Plynař'})
        self.assertContains(r, 'TEST_ULOV_hledat')

    def test_limit_sektor_nazev(self):
        dlouhe = 'A' * (SEKTOR_NAZEV_MAX_LENGTH + 1)
        with self.assertRaises(UlovMistraChybaFormulare):
            vytvorit_z_formulare(
                _post_ulov(jmeno='TEST_ULOV_long', email='long@test.cz', sektor_nazev=dlouhe),
            )

    def test_formular_bez_sektoru_moderniku(self):
        r = self.client.get(reverse('klient_novy'), {'projekt': PROJEKT_ULOV_MISTRA})
        self.assertNotContains(r, 'name="sektor_id"')
        self.assertContains(r, 'profese-widget')

    def test_max_delka_pole(self):
        self.assertEqual(SEKTOR_NAZEV_MAX_LENGTH, 500)


@override_settings(POSTAK_PREFIX='')
class UlovMistraManualSyncGuardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('u', password='x')
        self.client.force_login(self.user)

    def test_modernik_sync_netknut(self):
        KlientModernik.objects.create(
            remote_id=7001,
            jmeno='MOD',
            email='mod-guard@test.cz',
            stav='lead_pred_webu',
            remote_upraveno='2026-01-01T12:00:00+01:00',
        )
        pocet = KlientModernik.objects.count()
        r = self.client.get(reverse('klient_novy'), {'projekt': PROJEKT_MODERNIK})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'sektor_id')
        self.assertEqual(KlientModernik.objects.count(), pocet)