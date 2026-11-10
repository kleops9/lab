from django.db import models


class Author(models.Model):
    name = models.CharField(max_length=20, verbose_name='full name')
    books = models.ManyToManyField('Book', blank=True)

    def shout(self):
        return self.name.upper()
    shout.short_description = 'Loud'


class Book(models.Model):
    title = models.CharField(max_length=20)
