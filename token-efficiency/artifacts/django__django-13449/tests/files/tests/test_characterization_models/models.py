from django.db import models


class Author(models.Model):
    name = models.CharField(max_length=50, unique=True)
    age = models.IntegerField(null=True)


class Book(models.Model):
    title = models.CharField(max_length=50)
    price = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    author = models.ForeignKey(Author, models.CASCADE, related_name='books')
    tags = models.ManyToManyField('Tag', blank=True)

    class Meta:
        ordering = ['title']


class Tag(models.Model):
    label = models.CharField(max_length=20)
