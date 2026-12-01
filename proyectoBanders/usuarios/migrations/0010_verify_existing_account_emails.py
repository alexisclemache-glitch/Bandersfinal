from django.db import migrations


def verify_existing_account_emails(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    User = apps.get_model('usuarios', 'UsuarioCustom')
    EmailAddress = apps.get_model('account', 'EmailAddress')

    for user in User.objects.using(db_alias).exclude(email='').iterator():
        email = (user.email or '').strip().lower()
        if not email:
            continue

        already_verified_elsewhere = EmailAddress.objects.using(db_alias).filter(
            email__iexact=email,
            verified=True,
        ).exclude(user_id=user.pk).exists()
        if already_verified_elsewhere:
            continue

        has_primary = EmailAddress.objects.using(db_alias).filter(
            user_id=user.pk,
            primary=True,
        ).exists()

        existing = EmailAddress.objects.using(db_alias).filter(
            user_id=user.pk,
            email__iexact=email,
        ).first()

        if existing:
            fields_to_update = []
            if not existing.verified:
                existing.verified = True
                fields_to_update.append('verified')
            if not has_primary and not existing.primary:
                existing.primary = True
                fields_to_update.append('primary')
            if fields_to_update:
                existing.save(update_fields=fields_to_update)
        else:
            EmailAddress.objects.using(db_alias).create(
                user_id=user.pk,
                email=email,
                verified=True,
                primary=not has_primary,
            )


class Migration(migrations.Migration):

    dependencies = [
        ('usuarios', '0009_enforce_single_administrator'),
        ('account', '0009_emailaddress_unique_primary_email'),
    ]

    operations = [
        migrations.RunPython(
            verify_existing_account_emails,
            migrations.RunPython.noop,
        ),
    ]
