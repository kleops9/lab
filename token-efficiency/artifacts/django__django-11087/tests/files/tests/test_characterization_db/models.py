from django.db import models


class Author(models.Model):
    name = models.CharField(max_length=50)
    age = models.IntegerField(default=0)

    class Meta:
        ordering = ['name']


class Book(models.Model):
    title = models.CharField(max_length=50)
    author = models.ForeignKey(Author, models.CASCADE, related_name='books')
    pages = models.IntegerField(null=True)
