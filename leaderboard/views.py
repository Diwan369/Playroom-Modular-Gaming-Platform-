from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_GET


@login_required
@require_GET
def index(request):
    return redirect(f"{reverse('games:tournaments')}#leaderboard")
