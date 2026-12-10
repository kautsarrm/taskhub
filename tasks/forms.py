from django import forms

from .models import Message, Task
from .utils import format_rupiah


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'reward']
        labels = {
            'title': 'Judul tugas',
            'description': 'Deskripsi',
            'reward': 'Reward (Rp)',
        }
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Contoh: Bantu review desain landing page'}),
            'description': forms.Textarea(
                attrs={
                    'rows': 5,
                    'placeholder': 'Jelaskan detail pekerjaan, hasil yang diharapkan, dan batas waktunya.',
                }
            ),
            'reward': forms.NumberInput(attrs={'min': 1, 'placeholder': '50000'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None:
            self.fields['reward'].help_text = (
                f'Saldo kamu saat ini {format_rupiah(user.profile.balance)}. '
                'Nominal reward akan ditahan sampai tugas disetujui.'
            )
            self.fields['reward'].widget.attrs['max'] = user.profile.balance

    def clean_reward(self):
        reward = self.cleaned_data['reward']
        if reward < 1:
            raise forms.ValidationError('Reward minimal Rp 1.')
        if self.user is not None and reward > self.user.profile.balance:
            raise forms.ValidationError(
                'Saldo tidak cukup. Kamu hanya punya '
                f'{format_rupiah(self.user.profile.balance)}.'
            )
        return reward


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['body']
        labels = {'body': 'Pesan'}
        widgets = {
            'body': forms.Textarea(
                attrs={
                    'rows': 3,
                    'maxlength': 1000,
                    'placeholder': 'Tulis pesan untuk bernegosiasi...',
                }
            ),
        }

    def clean_body(self):
        body = self.cleaned_data['body'].strip()
        if not body:
            raise forms.ValidationError('Pesan tidak boleh kosong.')
        return body
