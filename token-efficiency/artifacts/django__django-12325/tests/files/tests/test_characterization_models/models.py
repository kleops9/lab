from django.db import models


class Author(models.Model):
    name = models.CharField(max_length=50)
    age = models.IntegerField(default=0)

    class Meta:
        ordering = ['name']


class Book(models.Model):
    title = models.CharField(max_length=50)
    author = models.ForeignKey(Author, models.CASCADE, related_name='books', null=True)
    pages = models.IntegerField(default=0)


class Place(models.Model):
    name = models.CharField(max_length=50)


class Restaurant(Place):
    stars = models.IntegerField(default=0)


class Base(models.Model):
    pass


class Child(Base):
    # Non-parent-link one-to-one declared before the parent link.
    origin = models.OneToOneField(Author, models.CASCADE, related_name='+')
    base_ptr = models.OneToOneField(Base, models.CASCADE, parent_link=True)
