from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('jadro', '0014_user_activity_login_history'),
    ]

    operations = [
        migrations.CreateModel(
            name='KlientUlovMistra',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('jmeno', models.CharField(db_index=True, max_length=200)),
                ('email', models.EmailField(blank=True, db_index=True, default='', max_length=254)),
                ('telefon', models.CharField(blank=True, default='', max_length=200)),
                ('web', models.CharField(blank=True, default='', max_length=400)),
                ('adresa', models.TextField(blank=True, default='')),
                ('mesto', models.CharField(blank=True, db_index=True, default='', max_length=120)),
                ('cast_obce', models.CharField(blank=True, default='', max_length=120)),
                ('latitude', models.DecimalField(blank=True, decimal_places=7, max_digits=10, null=True)),
                ('longitude', models.DecimalField(blank=True, decimal_places=7, max_digits=10, null=True)),
                ('ico', models.CharField(blank=True, default='', max_length=20)),
                ('sektor_nazev', models.CharField(blank=True, default='', max_length=500)),
                ('poznamka', models.TextField(blank=True, default='')),
                ('stav', models.CharField(db_index=True, max_length=32)),
                ('stav_label', models.CharField(blank=True, default='', max_length=80)),
                ('vytvoreno', models.DateTimeField(auto_now_add=True)),
                ('upraveno', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'klient ULOV MISTRA',
                'verbose_name_plural': 'klienti ULOV MISTRA',
                'ordering': ['-upraveno'],
            },
        ),
        migrations.CreateModel(
            name='KlientUlovMistraStavHistorie',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('stav', models.CharField(max_length=32)),
                ('stav_pred', models.CharField(blank=True, default='', max_length=32)),
                ('stav_label', models.CharField(blank=True, default='', max_length=80)),
                ('kdo', models.CharField(blank=True, default='', max_length=120)),
                ('kdy', models.DateTimeField()),
                ('klient', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stav_historie', to='jadro.klientulovmistra')),
            ],
            options={'ordering': ['-kdy']},
        ),
        migrations.AddField(
            model_name='kalendarudalost',
            name='klient_ulov_mistra',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='kalendar_udalosti',
                to='jadro.klientulovmistra',
            ),
        ),
    ]