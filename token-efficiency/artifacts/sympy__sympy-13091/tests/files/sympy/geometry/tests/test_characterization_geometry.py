from sympy import Rational, pi, sqrt
from sympy.geometry import (Point, Segment, Line, Circle, Triangle, Polygon,
                            Ellipse)


def test_point():
    assert Point(0, 0).distance(Point(3, 4)) == 5
    assert Point(1, 2) + Point(3, 4) == Point(4, 6)
    assert Point(0, 0).midpoint(Point(2, 2)) == Point(1, 1)
    assert Point(1, 2).args == (1, 2)


def test_segment_line():
    s = Segment(Point(0, 0), Point(2, 2))
    assert s.midpoint == Point(1, 1)
    assert s.length == 2*sqrt(2)
    l = Line(Point(0, 0), Point(1, 1))
    assert l.slope == 1
    assert l.contains(Point(5, 5))
    assert l.intersection(Line(Point(0, 1), Point(1, 0))) == [
        Point(Rational(1, 2), Rational(1, 2))]


def test_circle():
    c = Circle(Point(0, 0), 2)
    assert c.area == 4*pi
    assert c.circumference == 4*pi
    assert c.radius == 2
    assert c.center == Point(0, 0)
    assert c.encloses_point(Point(1, 0))


def test_triangle_polygon():
    t = Triangle(Point(0, 0), Point(1, 0), Point(0, 1))
    assert t.area == Rational(1, 2)
    assert t.perimeter == 2 + sqrt(2)
    assert t.is_right()
    sq = Polygon(Point(0, 0), Point(1, 0), Point(1, 1), Point(0, 1))
    assert sq.area == 1
    assert sq.is_convex()


def test_ellipse():
    e = Ellipse(Point(0, 0), 3, 1)
    assert e.hradius == 3
    assert e.vradius == 1
    assert e.area == 3*pi
