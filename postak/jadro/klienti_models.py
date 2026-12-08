from django.conf import settings
from django.db import models


class KlientSektor(models.Model):
    remote_id = models.PositiveIntegerField(unique=True)
    nazev = models.CharField(max_length=80)
    razeni = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ['razeni', 'nazev']

    def __str__(self):
        return self.nazev


class KlientModernik(models.Model):
    remote_id = models.PositiveIntegerField(unique=True, db_index=True)
    jmeno = models.CharField(max_length=200, db_index=True)
    email = models.EmailField(db_index=True)
    telefon = models.CharField(max_length=200, blank=True, default='')
    web = models.CharField(max_length=400, blank=True, default='')
    adresa = models.TextField(blank=True, default='')
    mesto = models.CharField(max_length=120, blank=True, default='', db_index=True)
    cast_obce = models.CharField(max_length=120, blank=True, default='')
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    ico = models.CharField(max_length=20, blank=True, default='')
    poznamka = models.TextField(blank=True, default='')
    stav = models.CharField(max_length=32, db_index=True)
    stav_label = models.CharField(max_length=80, blank=True, default='')
    sektor_remote_id = models.PositiveIntegerField(null=True, blank=True)
    sektor_nazev = models.CharField(max_length=80, blank=True, default='')
    remote_upraveno = models.DateTimeField()
    cached = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-remote_upraveno']
        verbose_name = 'klient Moderník (cache)'
        verbose_name_plural = 'klienti Moderník (cache)'


class KlientHya(models.Model):
    remote_id = models.PositiveIntegerField(unique=True, db_index=True)
    jmeno = models.CharField(max_length=200, db_index=True)
    kontakt_jmeno = models.CharField(max_length=200, blank=True, default='')
    email = models.EmailField(max_length=254, blank=True, default='', db_index=True)
    telefon = models.CharField(max_length=200, blank=True, default='')
    web = models.CharField(max_length=400, blank=True, default='')
    lokalita = models.CharField(max_length=200, blank=True, default='')
    zdroj = models.CharField(max_length=120, blank=True, default='')
    ma_web = models.CharField(max_length=12, blank=True, default='')  # yes|no|unknown
    ma_rezervace = models.CharField(max_length=12, blank=True, default='')
    poznamka = models.TextField(blank=True, default='')
    stav = models.CharField(max_length=32, db_index=True)
    stav_label = models.CharField(max_length=80, blank=True, default='')
    remote_upraveno = models.DateTimeField()
    cached = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-remote_upraveno']
        verbose_name = 'klient HereYouAre (cache)'
        verbose_name_plural = 'klienti HereYouAre (cache)'


class KlientSyncMeta(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, editable=False)
    posledni_delta = models.DateTimeField(null=True, blank=True)
    posledni_nocni = models.DateTimeField(null=True, blank=True)
    posledni_chyba = models.CharField(max_length=300, blank=True, default='')


class KlientStavHistorie(models.Model):
    klient = models.ForeignKey(KlientModernik, on_delete=models.CASCADE, related_name='stav_historie')
    stav = models.CharField(max_length=32)
    stav_pred = models.CharField(max_length=32, blank=True, default='')
    stav_label = models.CharField(max_length=80, blank=True, default='')
    kdo = models.CharField(max_length=120, blank=True, default='')
    kdy = models.DateTimeField()

    class Meta:
        ordering = ['-kdy']


class KlientUlovMistra(models.Model):
    """Potenciální klient ULOV MISTRA — pouze v Pošťáku (bez externí synchronizace)."""

    jmeno = models.CharField(max_length=200, db_index=True)
    email = models.EmailField(max_length=254, blank=True, default='', db_index=True)
    telefon = models.CharField(max_length=200, blank=True, default='')
    web = models.CharField(max_length=400, blank=True, default='')
    adresa = models.TextField(blank=True, default='')
    mesto = models.CharField(max_length=120, blank=True, default='', db_index=True)
    cast_obce = models.CharField(max_length=120, blank=True, default='')
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    ico = models.CharField(max_length=20, blank=True, default='')
    sektor_nazev = models.CharField(max_length=500, blank=True, default='')
    poznamka = models.TextField(blank=True, default='')
    stav = models.CharField(max_length=32, db_index=True)
    stav_label = models.CharField(max_length=80, blank=True, default='')
    vytvoreno = models.DateTimeField(auto_now_add=True)
    upraveno = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-upraveno']
        verbose_name = 'klient ULOV MISTRA'
        verbose_name_plural = 'klienti ULOV MISTRA'

    @property
    def remote_upraveno(self):
        return self.upraveno


class KlientUlovMistraStavHistorie(models.Model):
    klient = models.ForeignKey(
        KlientUlovMistra,
        on_delete=models.CASCADE,
        related_name='stav_historie',
    )
    stav = models.CharField(max_length=32)
    stav_pred = models.CharField(max_length=32, blank=True, default='')
    stav_label = models.CharField(max_length=80, blank=True, default='')
    kdo = models.CharField(max_length=120, blank=True, default='')
    kdy = models.DateTimeField()

    class Meta:
        ordering = ['-kdy']
