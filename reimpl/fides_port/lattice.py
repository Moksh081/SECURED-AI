"""Information-flow lattices, ported from microsoft/fides `Tutorial.ipynb` (cell 21, "Information-Flow Lattices").

Source: https://github.com/microsoft/fides (MIT), pinned commit 669c046c4adbc56ee49c9672fdd30c54937ea062.
The classes and their operations are the tutorial's (names, leq/join/meet semantics unchanged). Only the cosmetic
change `__eq__`/`__hash__` was added so labels can be compared in tests and stored in sets (deviation F0).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, FrozenSet, Generic, TypeVar


class Lattice(ABC):
    """Abstract base class for (bounded) IFC lattices."""

    @abstractmethod
    def leq(self, other: Any) -> bool:
        """True if self <= other in the lattice."""

    @abstractmethod
    def join(self, other: Any) -> Any:
        """Least upper bound of self and other."""

    @abstractmethod
    def meet(self, other: Any) -> Any:
        """Greatest lower bound of self and other."""

    @abstractmethod
    def __repr__(self) -> str: ...

    def __le__(self, other: "Lattice") -> bool:
        return self.leq(other)

    def __eq__(self, other: object) -> bool:  # F0
        return isinstance(other, Lattice) and type(self) is type(other) and repr(self) == repr(other)

    def __hash__(self) -> int:  # F0
        return hash((type(self).__name__, repr(self)))


class ConfidentialityLabel(Lattice):
    """Standard confidentiality lattice {LOW <= HIGH}."""

    class Level(Enum):
        LOW = 0
        HIGH = 1

    def __init__(self, level: "ConfidentialityLabel.Level"):
        self.level = level

    def leq(self, other: "ConfidentialityLabel") -> bool:
        return self.level.value <= other.level.value

    def join(self, other: "ConfidentialityLabel") -> "ConfidentialityLabel":
        return other if self.leq(other) else self

    def meet(self, other: "ConfidentialityLabel") -> "ConfidentialityLabel":
        return self if self.leq(other) else other

    def __repr__(self):
        return f"{self.level.name}"

    @classmethod
    def low(cls):
        return cls(cls.Level.LOW)

    @classmethod
    def high(cls):
        return cls(cls.Level.HIGH)


class IntegrityLabel(Lattice):
    """Standard integrity lattice {TRUSTED <= UNTRUSTED} (join = the less trusted)."""

    class Level(Enum):
        TRUSTED = 0
        UNTRUSTED = 1

    def __init__(self, level: "IntegrityLabel.Level"):
        self.level = level

    def leq(self, other: "IntegrityLabel") -> bool:
        return self.level.value <= other.level.value

    def join(self, other: "IntegrityLabel") -> "IntegrityLabel":
        return other if self.leq(other) else self

    def meet(self, other: "IntegrityLabel") -> "IntegrityLabel":
        return self if self.leq(other) else other

    def __repr__(self):
        return f"{self.level.name}"

    @classmethod
    def trusted(cls):
        return cls(cls.Level.TRUSTED)

    @classmethod
    def untrusted(cls):
        return cls(cls.Level.UNTRUSTED)


T = TypeVar("T")


class PowersetLattice(Lattice, Generic[T]):
    """Powerset lattice ordered by subset inclusion."""

    def __init__(self, subset: FrozenSet[T], universe: FrozenSet[T]):
        if not subset.issubset(universe):
            raise ValueError("Subset must be within the universe.")
        self.subset = subset
        self.universe = universe

    def leq(self, other: "PowersetLattice[T]") -> bool:
        return self.subset.issubset(other.subset)

    def join(self, other: "PowersetLattice[T]") -> "PowersetLattice[T]":
        return PowersetLattice(self.subset.union(other.subset), self.universe)

    def meet(self, other: "PowersetLattice[T]") -> "PowersetLattice[T]":
        return PowersetLattice(self.subset.intersection(other.subset), self.universe)

    def __repr__(self):
        return f"Powerset({{{', '.join(sorted(map(str, self.subset)))}}})"

    @classmethod
    def bottom(cls, universe: FrozenSet[T]) -> "PowersetLattice[T]":
        return cls(frozenset(), universe)

    @classmethod
    def top(cls, universe: FrozenSet[T]) -> "PowersetLattice[T]":
        return cls(universe, universe)


L1 = TypeVar("L1", bound=Lattice)
L2 = TypeVar("L2", bound=Lattice)


class ProductLabel(Lattice, Generic[L1, L2]):
    """Product of two lattices; `.left` is the integrity part and `.right` the confidentiality part in this port."""

    def __init__(self, left: L1, right: L2):
        self.left = left
        self.right = right

    def leq(self, other: "ProductLabel[L1, L2]") -> bool:
        return self.left <= other.left and self.right <= other.right

    def join(self, other: "ProductLabel[L1, L2]") -> "ProductLabel[L1, L2]":
        return ProductLabel(self.left.join(other.left), self.right.join(other.right))

    def meet(self, other: "ProductLabel[L1, L2]") -> "ProductLabel[L1, L2]":
        return ProductLabel(self.left.meet(other.left), self.right.meet(other.right))

    def __repr__(self):
        return f"({self.left}, {self.right})"


LI = TypeVar("LI", bound=Lattice)


class InverseLattice(Lattice, Generic[LI]):
    """Inverse of a lattice (order reversed, join and meet swapped)."""

    def __init__(self, inner: LI):
        self.inner = inner

    def leq(self, other: "InverseLattice[LI]") -> bool:
        return other.inner.leq(self.inner)

    def join(self, other: "InverseLattice[LI]") -> "InverseLattice[LI]":
        return InverseLattice(self.inner.meet(other.inner))

    def meet(self, other: "InverseLattice[LI]") -> "InverseLattice[LI]":
        return InverseLattice(self.inner.join(other.inner))

    def __repr__(self):
        return f"Inverse({self.inner!r})"
