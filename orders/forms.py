from django import forms


class CustomerComplaintForm(forms.Form):
    customer_phone = forms.CharField(max_length=20, label='Phone number used for this order')
    message = forms.CharField(
        max_length=2000,
        min_length=10,
        label='What is taking too long?',
        widget=forms.Textarea(attrs={
            'rows': 4,
            'placeholder': 'Tell us what you need help with.',
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'mt-1 w-full rounded-xl border border-stone-200 px-3 py-2.5',
            })
