from django.db import models


class Author(models.Model):
    name = models.CharField(max_length=50, unique=True)
    age = models.IntegerField(null=True)

    class Meta:
        app_label = "test_characterization_orm"


class Book(models.Model):
    title = models.CharField(max_length=50, db_column="book_title")
    author = models.ForeignKey(Author, models.CASCADE, related_name="books")
    pages = models.IntegerField(default=0)

    class Meta:
        app_label = "test_characterization_orm"
