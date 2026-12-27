"""Create a demo login (demo / demo1234) if it does not exist. Used by START_MOODIFY so a reviewer can log in at once."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the demo account if missing."

    def handle(self, *args, **opts):
        User = get_user_model()
        if not User.objects.filter(username="demo").exists():
            User.objects.create_user(username="demo", email="demo@moodify.local", password="demo1234")
            self.stdout.write(self.style.SUCCESS("Demo account created: demo / demo1234"))
        else:
            self.stdout.write("Demo account already exists.")
