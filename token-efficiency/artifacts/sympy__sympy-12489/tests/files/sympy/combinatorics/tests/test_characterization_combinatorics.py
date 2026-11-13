from sympy.combinatorics import Permutation, PermutationGroup
from sympy.combinatorics.named_groups import (SymmetricGroup, AlternatingGroup,
    CyclicGroup, DihedralGroup, AbelianGroup)
from sympy.combinatorics.partitions import Partition, IntegerPartition
from sympy.combinatorics.prufer import Prufer
from sympy.combinatorics.graycode import GrayCode
from sympy.combinatorics.subsets import Subset
from sympy.combinatorics.free_groups import free_group
from sympy.combinatorics.polyhedron import Polyhedron


def test_permutation_basics():
    p = Permutation([1, 2, 0, 3])
    assert p.cyclic_form == [[0, 1, 2]]
    assert p.order() == 3
    assert p.parity() == 0
    assert p.cycle_structure == {3: 1, 1: 1}
    assert p.inversions() == 2
    assert p.support() == [0, 1, 2]
    assert p.rank() == 8
    assert p.size == 4
    assert p.array_form == [1, 2, 0, 3]
    assert str(p**2) == '(3)(0 2 1)'
    assert p**-1 == Permutation([2, 0, 1, 3])
    assert p * p**-1 == Permutation(3)


def test_permutation_construction():
    assert str(Permutation(1, 2)(0, 3)) == '(0 3)(1 2)'
    assert Permutation.unrank_lex(4, 5).size == 4
    assert Permutation.random(3).size == 3
    assert Permutation([]).size == 0


def test_permutation_invalid():
    for bad in ([0, 0, 1], [1, 2]):
        try:
            Permutation(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('expected ValueError')


def test_permutation_group_basics():
    G = PermutationGroup([Permutation(0, 1, 2), Permutation(0, 1)])
    assert G.order() == 6
    assert G.degree == 3
    assert not G.is_abelian
    assert G.is_transitive()
    assert G.is_primitive()
    assert G.is_solvable
    assert G.center().order() == 1
    assert G.derived_subgroup().order() == 3
    assert G.orbit(0) == {0, 1, 2}
    assert G.stabilizer(0).order() == 2
    assert not G.contains(Permutation(3))
    # size mismatch means not contained
    assert not G.contains(Permutation(0, 1))
    assert G.contains(Permutation(0, 1, size=3))


def test_named_groups():
    assert SymmetricGroup(4).order() == 24
    assert AlternatingGroup(4).order() == 12
    assert CyclicGroup(5).order() == 5
    assert DihedralGroup(4).order() == 8
    assert AbelianGroup(2, 3).order() == 6
    assert CyclicGroup(5).is_abelian
    assert not SymmetricGroup(4).is_abelian
    assert not SymmetricGroup(5).is_solvable
    assert AlternatingGroup(4).is_solvable


def test_partitions():
    assert Partition([1, 2], [3]).rank == 1
    assert IntegerPartition([3, 2]).conjugate == [2, 2, 1]


def test_prufer():
    assert Prufer([[0, 1], [1, 2]]).prufer_repr == [1]
    assert Prufer([0, 0]).tree_repr == [[0, 1], [0, 2], [0, 3]]


def test_graycode_and_subsets():
    assert list(GrayCode(2).generate_gray()) == ['00', '01', '11', '10']
    assert Subset([1, 2], [1, 2, 3]).next_binary().subset == [1, 2, 3]


def test_free_group():
    F, a, b = free_group("a b")
    assert str(a*b*a**-1) == 'a*b*a**-1'
    assert str(a*a**-1) == '<identity>'
    assert (a*a**-1) == F.identity


def test_polyhedron_class_exists():
    assert Polyhedron.__name__ == 'Polyhedron'
