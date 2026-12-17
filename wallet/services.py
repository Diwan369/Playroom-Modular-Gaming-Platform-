from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Wallet, WalletTransaction


class InsufficientFunds(ValueError):
    pass


def get_or_create_wallet(user):
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet


@transaction.atomic
def credit(user, amount, description, *, match_record=None, reference=None):
    return _apply_transaction(
        user,
        amount,
        WalletTransaction.Type.CREDIT,
        description,
        match_record=match_record,
        reference=reference,
    )


@transaction.atomic
def debit(user, amount, description, *, match_record=None, reference=None):
    return _apply_transaction(
        user,
        amount,
        WalletTransaction.Type.DEBIT,
        description,
        match_record=match_record,
        reference=reference,
    )


def _apply_transaction(
    user,
    amount,
    transaction_type,
    description,
    *,
    match_record=None,
    reference=None,
):
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ValueError('The PlayCoins amount must be a positive integer.')
    if not isinstance(description, str) or not description.strip():
        raise ValueError('A transaction description is required.')
    if match_record is not None and match_record.user_id != user.pk:
        raise ValueError('The match record does not belong to this wallet owner.')
    if reference is not None:
        reference = reference.strip()
        if not reference:
            reference = None

    wallet = get_or_create_wallet(user)
    wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)

    if reference is not None:
        existing = WalletTransaction.objects.filter(
            wallet=wallet,
            reference=reference,
        ).first()
        if existing:
            if (
                existing.transaction_type != transaction_type
                or existing.amount != amount
            ):
                raise ValueError('This wallet reference was already used.')
            return existing

    if (
        transaction_type == WalletTransaction.Type.DEBIT
        and wallet.balance < amount
    ):
        raise InsufficientFunds('The wallet does not have enough PlayCoins.')

    wallet_transaction = WalletTransaction.objects.create(
        wallet=wallet,
        transaction_type=transaction_type,
        amount=amount,
        description=description.strip(),
        reference=reference,
        match_record=match_record,
    )
    balance_delta = amount if transaction_type == WalletTransaction.Type.CREDIT else -amount
    Wallet.objects.filter(pk=wallet.pk).update(
        balance=F('balance') + balance_delta,
        updated_at=timezone.now(),
    )
    return wallet_transaction
