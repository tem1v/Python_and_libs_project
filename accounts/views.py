from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import SignUpForm


def signup(request):
    if request.user.is_authenticated:
        return redirect("catalog:home")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("catalog:home")
    return render(request, "accounts/signup.html", {"form": form})


@login_required
def profile(request):
    favorites = request.user.favorites.select_related("product")[:5]
    estimates = request.user.shopping_lists.filter(is_archived=True)[:5]
    return render(request, "accounts/profile.html", {"favorites": favorites, "estimates": estimates})
