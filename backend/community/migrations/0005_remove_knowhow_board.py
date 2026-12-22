from django.db import migrations, models


def move_to_free(apps, schema_editor):
    Post = apps.get_model("community", "Post")
    Post.objects.using(schema_editor.connection.alias).filter(board_type="KNOWHOW").update(board_type="FREE")


class Migration(migrations.Migration):
    dependencies = [("community", "0004_post_images")]

    operations = [
        # The posts are kept; only their board changes. It cannot be told apart again afterwards.
        migrations.RunPython(move_to_free, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="post", name="post_valid_board"),
        migrations.AlterField(
            model_name="post",
            name="board_type",
            field=models.CharField(choices=[("REVIEW", "여행 후기"), ("FREE", "자유 게시판")], max_length=16),
        ),
        migrations.AddConstraint(
            model_name="post",
            constraint=models.CheckConstraint(
                condition=models.Q(("board_type__in", ["REVIEW", "FREE"])), name="post_valid_board"),
        ),
    ]
