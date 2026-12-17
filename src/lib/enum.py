"""Common Python 3 enums. Custom member constructors and flag boundaries
are outside this subset.
"""

from types import MappingProxyType

__all__ = [
    "Enum",
    "IntEnum",
    "StrEnum",
    "Flag",
    "IntFlag",
    "EnumMeta",
    "EnumType",
    "auto",
    "unique",
]


class auto:
    pass


class _EnumDict(dict):
    """Resolve auto() during class execution so later expressions can use it."""

    def __init__(self, generate):
        self.generate = generate
        self.start = 1
        self.members = {}
        self.last_values = []

    def __setitem__(self, name, value):
        if name in self.members:
            raise TypeError("%r already defined" % name)
        if name == "_ignore_":
            if isinstance(value, str):
                value = value.replace(",", " ").split()
            if any(key in self.members for key in value):
                raise ValueError("_ignore_ cannot include an existing member")
        elif name == "_generate_next_value_":
            self.generate = value
        elif name.startswith("_") and name.endswith("_"):
            if not name.startswith("__") and name not in ("_missing_", "_is_flag_", "_mask_"):
                raise NotImplementedError("unsupported enum attribute %s" % name)
        elif name not in self.get("_ignore_", ()) and not (
            hasattr(value, "__get__") or hasattr(value, "__set__") or hasattr(value, "__delete__")
        ):
            if name in self:
                raise TypeError("%r already defined" % name)
            if isinstance(value, auto):
                if not hasattr(value, "value"):
                    value.value = self.generate(
                        name, self.start, len(self.members), self.last_values[:]
                    )
                value = value.value
            self.members[name] = value
            self.last_values.append(value)
        dict.__setitem__(self, name, value)


def _find_member(cls, value):
    try:
        return cls._value2member_map_.get(value)
    except TypeError:
        # Unhashable values (e.g. lists) need an equality scan.
        for member in cls._member_map_.values():
            if member._value_ == value:
                return member


class EnumType(type):
    @classmethod
    def __prepare__(mcls, name, bases, **kwargs):
        if kwargs:
            raise NotImplementedError("Enum class keyword arguments are unsupported")
        for base in bases:
            if isinstance(base, EnumType) and base._member_map_:
                raise TypeError("<enum %r> cannot extend %r" % (name, base))
        if not bases:
            return {}  # Enum itself
        if not isinstance(bases[-1], EnumType):
            raise TypeError("the last base must be an enum")
        return _EnumDict(bases[-1]._generate_next_value_)

    def __new__(mcls, name, bases, namespace):
        attrs = dict(namespace)
        members = namespace.members if bases else {}
        for key in attrs.pop("_ignore_", ()):
            attrs.pop(key, None)
        for key in members:
            del attrs[key]
        if bases and bases[0] in (int, str):
            # Explicit scalar mixins use Enum's display methods by default.
            for method in ("__repr__", "__str__", "__format__"):
                attrs.setdefault(method, getattr(bases[-1], method))
        if "__new__" in attrs:
            raise NotImplementedError("custom enum __new__ is unsupported")
        cls = type.__new__(mcls, name, bases, attrs)
        cls._member_map_ = {}
        cls._value2member_map_ = {}
        cls._members_ = []
        cls._member_type_ = object
        if issubclass(cls, int):
            cls._member_type_ = int
        elif issubclass(cls, str):
            cls._member_type_ = str
        init = cls.__init__
        for key, value in members.items():
            if cls._is_flag_ and not isinstance(value, int):
                raise TypeError("invalid flag value %r" % (value,))
            if cls._member_type_ is not object:
                if issubclass(cls, StrEnum) and not isinstance(value, str):
                    raise TypeError("%r is not a string" % (value,))
                value = cls._member_type_(value)
            member = _find_member(cls, value)
            if member is None:
                member = cls._make_member_(key, value)
                if init is not object.__init__:
                    args = value if isinstance(value, tuple) else (value,)
                    init(member, *args)
                try:
                    cls._value2member_map_[value] = member
                except TypeError:
                    pass
                if not cls._is_flag_ or (value > 0 and not value & (value - 1)):
                    cls._members_.append(member)
                if cls._is_flag_:
                    cls._mask_ |= value
            if key not in ("name", "value"):
                type.__setattr__(cls, key, member)
            cls._member_map_[key] = member
        return cls

    def __call__(cls, value, names=None, *, module=None, type=None, start=None):
        if names is not None:
            return cls._create_(value, names, module, type, start)
        if module is not None or type is not None or start is not None:
            raise TypeError("enum creation options require names")
        member = _find_member(cls, value)
        if member is not None:
            return member
        if isinstance(value, cls):
            return value
        member = cls._missing_(value)
        if isinstance(member, cls):
            return member
        if member is not None:
            raise TypeError("%s._missing_ returned %r" % (cls.__name__, member))
        raise ValueError("%r is not a valid %s" % (value, cls.__name__))

    def _create_(cls, name, names, module, type, start):
        bases = (cls,) if type is None else (type, cls)
        namespace = EnumType.__prepare__(name, bases)
        if start is not None:
            namespace.start = start
        namespace["__module__"] = module or "__main__"
        if isinstance(names, str):
            names = names.replace(",", " ").split()
        if isinstance(names, dict):
            names = names.items()
        for item in names:
            if isinstance(item, str):
                namespace[item] = auto()
            else:
                key, value = item
                namespace[key] = value
        return EnumType(name, bases, namespace)

    def __repr__(cls):
        kind = "flag" if cls._is_flag_ else "enum"
        return "<%s %r>" % (kind, cls.__name__)

    def __bool__(cls):
        return True

    def __iter__(cls):
        return iter(cls._members_)

    def __reversed__(cls):
        return reversed(cls._members_)

    def __len__(cls):
        return len(cls._members_)

    def __getitem__(cls, name):
        return cls._member_map_[name]

    def __contains__(cls, value):
        return isinstance(value, cls) or _find_member(cls, value) is not None

    def __setattr__(cls, name, value):
        if name in getattr(cls, "_member_map_", ()):
            raise AttributeError("cannot reassign member %r" % name)
        type.__setattr__(cls, name, value)

    def __delattr__(cls, name):
        if name in cls._member_map_:
            raise AttributeError("cannot delete member %r" % name)
        type.__delattr__(cls, name)

    @property
    def __members__(cls):
        return MappingProxyType(cls._member_map_)


EnumMeta = EnumType


class _MemberAttribute:
    """Allow a member named 'name' or 'value' alongside the instance attribute."""

    def __init__(self, key):
        self.key = key

    def __get__(self, instance, owner):
        if instance is None:
            if self.key in owner._member_map_:
                return owner[self.key]
            raise AttributeError(self.key)
        return instance._name_ if self.key == "name" else instance._value_

    def __set__(self, instance, value):
        raise AttributeError(self.key)


class Enum(metaclass=EnumType):
    name = _MemberAttribute("name")
    value = _MemberAttribute("value")
    _is_flag_ = False

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return max(last_values) + 1 if last_values else start

    @classmethod
    def _make_member_(cls, name, value):
        if cls._member_type_ is object:
            member = object.__new__(cls)
        else:
            member = cls._member_type_.__new__(cls, value)
        member._name_ = name
        member._value_ = value
        return member

    @classmethod
    def _missing_(cls, value):
        return None

    def __repr__(self):
        name = "." + self._name_ if self._name_ else ""
        return "<%s%s: %r>" % (type(self).__name__, name, self._value_)

    def __str__(self):
        if self._name_ is None:
            return "%s(%r)" % (type(self).__name__, self._value_)
        return "%s.%s" % (type(self).__name__, self._name_)

    def __format__(self, spec):
        return format(str(self), spec)

    def __hash__(self):
        return hash(self._name_)


class IntEnum(int, Enum):
    def __format__(self, spec):
        return int.__format__(self, spec) if spec else str(self)

    def __str__(self):
        return str(self._value_)


class StrEnum(str, Enum):
    __str__ = str.__str__
    __format__ = str.__format__

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name.lower()


class Flag(Enum):
    _is_flag_ = True
    _mask_ = 0

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return 1 << max(last_values).bit_length() if last_values else start

    @classmethod
    def _missing_(cls, value):
        if not isinstance(value, int):
            return None
        if value < 0:
            value &= cls._mask_
        unknown = value & ~cls._mask_
        if unknown and cls._member_type_ is not int:
            return None
        parts = [m.name for m in cls if m.value & value]
        if unknown and parts:
            parts.append(str(unknown))
        member = cls._make_member_("|".join(parts) or None, value)
        return cls._value2member_map_.setdefault(value, member)

    def __bool__(self):
        return bool(self._value_)

    def __contains__(self, other):
        if not isinstance(other, type(self)):
            raise TypeError("expected a member of %s" % type(self).__name__)
        return self._value_ & other._value_ == other._value_

    def __iter__(self):
        return (m for m in type(self) if m in self)

    def __len__(self):
        return bin(self._value_).count("1")

    def _operand(self, other):
        if isinstance(other, type(self)):
            return other._value_
        if isinstance(self, int) and isinstance(other, int):
            return int(other)
        return NotImplemented

    def __or__(self, other):
        value = self._operand(other)
        return NotImplemented if value is NotImplemented else type(self)(self._value_ | value)

    def __and__(self, other):
        value = self._operand(other)
        return NotImplemented if value is NotImplemented else type(self)(self._value_ & value)

    def __xor__(self, other):
        value = self._operand(other)
        return NotImplemented if value is NotImplemented else type(self)(self._value_ ^ value)

    def __invert__(self):
        return type(self)(self._mask_ & ~self._value_)


class IntFlag(int, Flag):
    __or__ = __ror__ = Flag.__or__
    __and__ = __rand__ = Flag.__and__
    __xor__ = __rxor__ = Flag.__xor__
    __invert__ = Flag.__invert__
    __str__ = IntEnum.__str__
    __format__ = IntEnum.__format__


def unique(enumeration):
    duplicates = [
        "%s -> %s" % (key, member.name)
        for key, member in enumeration.__members__.items()
        if key != member.name
    ]
    if duplicates:
        raise ValueError("duplicate values found in %r: %s" % (enumeration, ", ".join(duplicates)))
    return enumeration
