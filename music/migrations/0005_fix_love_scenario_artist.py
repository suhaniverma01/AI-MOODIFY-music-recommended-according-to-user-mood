from django.db import migrations


def set_ikon(apps, schema_editor):
    Artist = apps.get_model("music", "Artist")
    Song = apps.get_model("music", "Song")
    songs = list(Song.objects.filter(title__startswith="Love Scenario", artist__name="BTS"))
    if not songs:
        return
    ikon = Artist.objects.filter(name__iexact="iKON").first() or Artist.objects.create(
        name="iKON", country="South Korea", artist_type="group",
        description="South Korean hip-hop and pop group known for the hit 'Love Scenario'.")
    for s in songs:
        s.artist = ikon
        s.singer = "iKON"
        s.save(update_fields=["artist", "singer"])
        s.artists.set([ikon])


def undo(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("music", "0004_song_spotify_uri")]
    operations = [migrations.RunPython(set_ikon, undo)]
