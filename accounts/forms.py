from django import forms
from django.contrib.auth import get_user_model


class StaffForm(forms.ModelForm):
    password = forms.CharField(required=False, widget=forms.PasswordInput(attrs={'class': 'mt-1 w-full rounded border px-3 py-2'}))

    class Meta:
        model = get_user_model()
        fields = ['username', 'phone_number', 'role', 'assigned_house', 'is_active']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'mt-1 w-full rounded border px-3 py-2'}),
            'phone_number': forms.TextInput(attrs={'class': 'mt-1 w-full rounded border px-3 py-2'}),
            'role': forms.Select(attrs={'class': 'mt-1 w-full rounded border px-3 py-2'}),
            'assigned_house': forms.Select(attrs={'class': 'mt-1 w-full rounded border px-3 py-2'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4'}),
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get('password')
        if password:
            user.set_password(password)
        if commit:
            user.save()
        return user
