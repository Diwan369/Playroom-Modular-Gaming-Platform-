from django.conf import settings
from django.db import models
from django.db.models import Q


class Wallet(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='wallet',
    )
    balance = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user} wallet ({self.balance} PlayCoins)'


class WalletTransaction(models.Model):
    class Type(models.TextChoices):
        CREDIT = 'credit', 'Credit'
        DEBIT = 'debit', 'Debit'

    wallet = models.ForeignKey(
        Wallet,
        on_delete=models.CASCADE,
        related_name='transactions',
    )
    transaction_type = models.CharField(max_length=6, choices=Type.choices)
    amount = models.PositiveBigIntegerField()
    description = models.CharField(max_length=255)
    reference = models.CharField(max_length=100, blank=True, null=True)
    match_record = models.ForeignKey(
        'games.MatchRecord',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='wallet_transactions',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(
                fields=('wallet', '-created_at'),
                name='wallet_tx_wallet_date_idx',
            ),
            models.Index(
                fields=('match_record',),
                name='wallet_tx_match_idx',
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name='wallet_tx_amount_positive',
            ),
            models.UniqueConstraint(
                fields=('wallet', 'reference'),
                name='wallet_tx_reference_unique',
            ),
        ]

    def __str__(self):
        return f'{self.get_transaction_type_display()} {self.amount} PlayCoins'
