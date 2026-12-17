from django.db import migrations, models


_CONDITIONAL_REFERENCE_CONSTRAINT = models.UniqueConstraint(
    condition=models.Q(reference__isnull=False),
    fields=('wallet', 'reference'),
    name='wallet_tx_reference_unique',
)
_REFERENCE_CONSTRAINT = models.UniqueConstraint(
    fields=('wallet', 'reference'),
    name='wallet_tx_reference_unique',
)


def use_portable_reference_constraint(apps, schema_editor):
    WalletTransaction = apps.get_model('wallet', 'WalletTransaction')
    if schema_editor.connection.features.supports_partial_indexes:
        schema_editor.remove_constraint(
            WalletTransaction,
            _CONDITIONAL_REFERENCE_CONSTRAINT,
        )
    schema_editor.add_constraint(WalletTransaction, _REFERENCE_CONSTRAINT)


def restore_reference_constraint(apps, schema_editor):
    WalletTransaction = apps.get_model('wallet', 'WalletTransaction')
    schema_editor.remove_constraint(WalletTransaction, _REFERENCE_CONSTRAINT)
    if schema_editor.connection.features.supports_partial_indexes:
        schema_editor.add_constraint(
            WalletTransaction,
            _CONDITIONAL_REFERENCE_CONSTRAINT,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('games', '0012_tic_tac_toe_solo_event'),
        ('wallet', '0001_initial'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    use_portable_reference_constraint,
                    restore_reference_constraint,
                ),
            ],
            state_operations=[
                migrations.RemoveConstraint(
                    model_name='wallettransaction',
                    name='wallet_tx_reference_unique',
                ),
                migrations.AddConstraint(
                    model_name='wallettransaction',
                    constraint=_REFERENCE_CONSTRAINT,
                ),
            ],
        ),
    ]
