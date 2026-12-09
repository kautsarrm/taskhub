from django import forms

from .models import Message, Task


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'reward']
        labels = {
            'title': 'Judul tugas',
            'description': 'Deskripsi',
            'reward': 'Reward (kredit)',
        }
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Contoh: Bantu review desain landing page'}),
            'description': forms.Textarea(
                attrs={
                    'rows': 5,
                    'placeholder': 'Jelaskan detail pekerjaan, hasil yang diharapkan, dan batas waktunya.',
                }
            ),
            'reward': forms.NumberInput(attrs={'min': 1, 'placeholder': '50'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None:
            self.fields['reward'].help_text = (
                f'Saldo kamu saat ini {user.profile.credits} kredit. '
                'Kredit akan ditahan sampai tugas disetujui.'
            )
            self.fields['reward'].widget.attrs['max'] = user.profile.credits

    def clean_reward(self):
        reward = self.cleaned_data['reward']
        if reward < 1:
            raise forms.ValidationError('Reward minimal 1 kredit.')
        if self.user is not None and reward > self.user.profile.credits:
            raise forms.ValidationError(
                f'Saldo tidak cukup. Kamu hanya punya {self.user.profile.credits} kredit.'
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
