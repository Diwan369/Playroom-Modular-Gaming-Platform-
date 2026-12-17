from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import Avatar
from games.models import MatchRecord

from .models import WalletTransaction
from .services import InsufficientFunds, credit, debit, get_or_create_wallet


class WalletLedgerTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='wallet-player',
            password='test-password',
        )

    def test_credit_and_debit_update_balance_and_keep_ledger(self):
        wallet = get_or_create_wallet(self.user)
        self.assertEqual(wallet.balance, 0)

        credit(self.user, 120, 'Test credit', reference='credit-1')
        debit(self.user, 35, 'Test purchase', reference='debit-1')

        wallet.refresh_from_db()
        self.assertEqual(wallet.balance, 85)
        self.assertEqual(
            wallet.transactions.filter(
                transaction_type=WalletTransaction.Type.CREDIT
            ).get().amount,
            120,
        )
        self.assertEqual(
            wallet.transactions.filter(
                transaction_type=WalletTransaction.Type.DEBIT
            ).get().amount,
            35,
        )

    def test_reference_makes_wallet_transactions_idempotent(self):
        first = credit(self.user, 50, 'Reward', reference='match-unique')
        second = credit(self.user, 50, 'Reward', reference='match-unique')

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(get_or_create_wallet(self.user).balance, 50)
        self.assertEqual(WalletTransaction.objects.count(), 1)

    def test_reference_constraint_enforces_unique_non_null_values(self):
        wallet = get_or_create_wallet(self.user)
        transaction_data = {
            'wallet': wallet,
            'transaction_type': WalletTransaction.Type.CREDIT,
            'amount': 10,
            'description': 'Test reward',
            'reference': 'unique-reference',
        }
        WalletTransaction.objects.create(**transaction_data)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WalletTransaction.objects.create(**transaction_data)

        transaction_data['reference'] = None
        WalletTransaction.objects.create(**transaction_data)
        WalletTransaction.objects.create(**transaction_data)
        self.assertEqual(
            WalletTransaction.objects.filter(reference__isnull=True).count(),
            2,
        )

    def test_debit_cannot_overdraw_wallet(self):
        with self.assertRaises(InsufficientFunds):
            debit(self.user, 1, 'Invalid debit')

        self.assertEqual(get_or_create_wallet(self.user).balance, 0)
        self.assertFalse(WalletTransaction.objects.exists())

    def test_transaction_amount_must_be_positive(self):
        with self.assertRaises(ValueError):
            credit(self.user, 0, 'Invalid credit')

    def test_match_transaction_must_belong_to_wallet_owner(self):
        user_model = get_user_model()
        other_user = user_model.objects.create_user(
            username='other-wallet-player',
            password='test-password',
        )
        player_character = Avatar.objects.order_by('sort_order').first().slug
        match = MatchRecord.objects.create(
            user=self.user,
            game_slug=MatchRecord.Game.TIC_TAC_TOE,
            opponent_name='Local Opponent',
            player_character=player_character,
            opponent_character=player_character,
            result=MatchRecord.Result.WIN,
        )

        with self.assertRaises(ValueError):
            credit(other_user, 10, 'Wrong owner', match_record=match)
