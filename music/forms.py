from django import forms
from django.contrib.auth.forms import (AuthenticationForm, PasswordChangeForm, PasswordResetForm,
                                       SetPasswordForm, UserCreationForm)

from .models import Playlist, User
from .services import prefs_for


class StyledMixin:
    """Adds Bootstrap classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            w = field.widget
            if isinstance(w, (forms.CheckboxSelectMultiple, forms.FileInput)):
                w.attrs.setdefault("class", "form-control" if isinstance(w, forms.FileInput) else "")
            elif isinstance(w, forms.Select):
                w.attrs["class"] = "form-select"
            elif isinstance(w, forms.CheckboxInput):
                w.attrs["class"] = "form-check-input"
            else:
                w.attrs["class"] = "form-control"


class LoginForm(StyledMixin, AuthenticationForm):
    pass


class RegisterForm(StyledMixin, UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class ForgotPasswordForm(StyledMixin, PasswordResetForm):
    pass


class StyledSetPasswordForm(StyledMixin, SetPasswordForm):
    pass


class StyledPasswordChangeForm(StyledMixin, PasswordChangeForm):
    pass


class ProfileForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "profile_image", "preferred_genres", "preferred_moods")
        widgets = {
            "preferred_genres": forms.CheckboxSelectMultiple,
            "preferred_moods": forms.CheckboxSelectMultiple,
        }

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This email is used by another account.")
        return email

    def save(self, commit=True):
        user = super().save(commit)
        if commit:
            # Keep UserPreference (used by the ML backend) in sync with the profile.
            prefs = prefs_for(user)
            prefs.preferred_genres.set(user.preferred_genres.all())
            prefs.preferred_moods.set(user.preferred_moods.all())
        return user


class PlaylistForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Playlist
        fields = ("name", "description", "cover_image")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}
