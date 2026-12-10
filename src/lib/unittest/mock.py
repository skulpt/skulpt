"""Minimal pure-Python unittest.mock implementation for Skulpt."""

import builtins
import contextlib
import functools
import sys
import types

__all__ = (
    'Mock',
    'MagicMock',
    'NonCallableMock',
    'NonCallableMagicMock',
    'patch',
    'call',
    'ANY',
    'DEFAULT',
    'sentinel',
)

_builtins = builtins.__dict__


def _is_magic(name):
    return len(name) > 4 and name.startswith('__') and name.endswith('__')


def _is_exception(obj):
    return isinstance(obj, BaseException) or (
        isinstance(obj, type) and issubclass(obj, BaseException)
    )


def _try_iter(obj):
    if obj is None or _is_exception(obj) or callable(obj):
        return obj
    try:
        return iter(obj)
    except TypeError:
        return obj


class _SentinelObject(object):
    """A unique, named, sentinel object."""

    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return 'sentinel.%s' % self.name


class _Sentinel(object):
    """Access attributes to return a named object, usable as a sentinel."""

    def __init__(self):
        self._sentinels = {}

    def __getattr__(self, name):
        if name == '__bases__':
            raise AttributeError(name)
        return self._sentinels.setdefault(name, _SentinelObject(name))


sentinel = _Sentinel()

DEFAULT = sentinel.DEFAULT
_missing = sentinel.MISSING
_deleted = sentinel.DELETED


class _ANY(object):
    """A helper object that compares equal to everything."""

    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False

    def __repr__(self):
        return '<ANY>'


ANY = _ANY()


def _format_call_signature(name, args, kwargs):
    parts = [repr(arg) for arg in args]
    parts.extend('%s=%r' % (k, v) for k, v in kwargs.items())
    return '%s(%s)' % (name, ', '.join(parts))


class _CallList(list):
    """List of calls supporting contiguous sublist membership checks."""

    def __contains__(self, value):
        if not isinstance(value, list):
            return list.__contains__(self, value)
        len_value = len(value)
        len_self = len(self)
        if len_value > len_self:
            return False
        for i in range(0, len_self - len_value + 1):
            if self[i:i + len_value] == value:
                return True
        return False


class _Call(tuple):
    """Tuple representing a call: (args, kwargs) or (name, args, kwargs)."""

    def __new__(cls, value=(), name='', parent=None, two=False, from_kall=True):
        args = ()
        kwargs = {}
        _len = len(value)
        if _len == 3:
            name, args, kwargs = value
        elif _len == 2:
            first, second = value
            if isinstance(first, str):
                name = first
                if isinstance(second, tuple):
                    args = second
                else:
                    kwargs = second
            else:
                args, kwargs = first, second
        elif _len == 1:
            value, = value
            if isinstance(value, str):
                name = value
            elif isinstance(value, tuple):
                args = value
            else:
                kwargs = value

        if two:
            return tuple.__new__(cls, (args, kwargs))
        return tuple.__new__(cls, (name, args, kwargs))

    def __init__(self, value=(), name=None, parent=None, two=False, from_kall=True):
        self._mock_name = name
        self._mock_parent = parent
        self._mock_from_kall = from_kall

    def __eq__(self, other):
        try:
            len_other = len(other)
        except TypeError:
            return NotImplemented

        self_name = ''
        if len(self) == 2:
            self_args, self_kwargs = self
        else:
            self_name, self_args, self_kwargs = self

        self_parent = getattr(self, '_mock_parent', None)
        other_parent = getattr(other, '_mock_parent', None)
        if self_parent is not None and other_parent is not None and self_parent != other_parent:
            return False

        other_name = ''
        if len_other == 0:
            other_args, other_kwargs = (), {}
        elif len_other == 3:
            other_name, other_args, other_kwargs = other
        elif len_other == 1:
            value, = other
            if isinstance(value, tuple):
                other_args, other_kwargs = value, {}
            elif isinstance(value, str):
                other_name, other_args, other_kwargs = value, (), {}
            else:
                other_args, other_kwargs = (), value
        elif len_other == 2:
            first, second = other
            if isinstance(first, str):
                other_name = first
                if isinstance(second, tuple):
                    other_args, other_kwargs = second, {}
                else:
                    other_args, other_kwargs = (), second
            else:
                other_args, other_kwargs = first, second
        else:
            return False

        if self_name and other_name != self_name:
            return False

        # Keep other on the left so ANY in expected matches objects with strict __eq__.
        return (other_args, other_kwargs) == (self_args, self_kwargs)

    def __ne__(self, other):
        res = _Call.__eq__(self, other)
        if res is NotImplemented:
            return NotImplemented
        return not res

    def __call__(*args, **kwargs):
        self = args[0]
        args = args[1:]
        if self._mock_name is None:
            return _Call(('', args, kwargs), name='()')
        name = self._mock_name + '()'
        return _Call((self._mock_name, args, kwargs), name=name, parent=self)

    def __getattr__(self, attr):
        if self._mock_name is None:
            return _Call(name=attr, from_kall=False)
        name = '%s.%s' % (self._mock_name, attr)
        return _Call(name=name, parent=self, from_kall=False)

    def __getattribute__(self, attr):
        if attr in tuple.__dict__:
            raise AttributeError(attr)
        return tuple.__getattribute__(self, attr)

    def _get_call_arguments(self):
        if len(self) == 2:
            return self[0], self[1]
        return self[1], self[2]

    @property
    def args(self):
        return self._get_call_arguments()[0]

    @property
    def kwargs(self):
        return self._get_call_arguments()[1]

    def __repr__(self):
        if not self._mock_from_kall:
            name = self._mock_name or 'call'
            if name.startswith('()'):
                name = 'call%s' % name
            return name

        if len(self) == 2:
            name = 'call'
            args, kwargs = self
        else:
            name, args, kwargs = self
            if not name:
                name = 'call'
            elif not name.startswith('()'):
                name = 'call.%s' % name
            else:
                name = 'call%s' % name
        return _format_call_signature(name, args, kwargs)

    def call_list(self):
        vals = []
        thing = self
        while thing is not None:
            if thing._mock_from_kall:
                vals.append(thing)
            thing = thing._mock_parent
        return _CallList(reversed(vals))


call = _Call(from_kall=False)


class _AnyComparer(list):
    """Compare expected call components on the left so ANY takes precedence."""

    def __contains__(self, item):
        for _call in self:
            if len(item) == len(_call) and all(
                expected == actual for expected, actual in zip(item, _call)
            ):
                return True
        return False


def _check_and_set_parent(parent, value, name, new_name):
    if not isinstance(value, NonCallableMock):
        return False
    if (
        object.__getattribute__(value, '_mock_name')
        or object.__getattribute__(value, '_mock_new_name')
        or object.__getattribute__(value, '_mock_parent') is not None
        or object.__getattribute__(value, '_mock_new_parent') is not None
    ):
        return False

    _parent = parent
    while _parent is not None:
        if _parent is value:
            return False
        _parent = object.__getattribute__(_parent, '_mock_new_parent')

    if new_name:
        object.__setattr__(value, '_mock_new_parent', parent)
        object.__setattr__(value, '_mock_new_name', new_name)
    if name:
        object.__setattr__(value, '_mock_parent', parent)
        object.__setattr__(value, '_mock_name', name)
    return True


_allowed_names = {
    'return_value',
    '_mock_return_value',
    'side_effect',
    '_mock_side_effect',
    '_mock_parent',
    '_mock_new_parent',
    '_mock_name',
    '_mock_new_name',
    '_mock_children',
    '_mock_wraps',
    '_mock_unsafe',
    'called',
    'call_args',
    'call_count',
    'call_args_list',
    'mock_calls',
    'method_calls',
}

_unsupported_magics = {
    '__getattr__',
    '__setattr__',
    '__init__',
    '__new__',
    '__prepare__',
    '__instancecheck__',
    '__subclasscheck__',
    '__del__',
}


def _ensure_own_class(obj):
    cls = type(obj)
    if not cls.__dict__.get('_mock_own_class'):
        sub = type(cls.__name__, (cls,), {'_mock_own_class': True})
        object.__setattr__(obj, '__class__', sub)
        return sub
    return cls


class NonCallableMock(object):
    """A non-callable version of Mock."""

    def __init__(
        self,
        spec=None,
        wraps=None,
        name=None,
        spec_set=None,
        parent=None,
        _spec_state=None,
        _new_name='',
        _new_parent=None,
        unsafe=False,
        **kwargs
    ):
        if spec is not None or spec_set is not None:
            raise NotImplementedError('spec and spec_set are not supported')
        if _new_parent is None:
            _new_parent = parent

        d = object.__getattribute__(self, '__dict__')
        d['_mock_parent'] = parent
        d['_mock_name'] = name
        d['_mock_new_name'] = _new_name
        d['_mock_new_parent'] = _new_parent
        d['_mock_children'] = {}
        d['_mock_wraps'] = wraps
        d['_mock_unsafe'] = unsafe
        if '_mock_return_value' not in d:
            d['_mock_return_value'] = DEFAULT
        if '_mock_side_effect' not in d:
            d['_mock_side_effect'] = None

        d['called'] = False
        d['call_args'] = None
        d['call_count'] = 0
        d['call_args_list'] = _CallList()
        d['mock_calls'] = _CallList()
        d['method_calls'] = _CallList()

        if kwargs:
            self.configure_mock(**kwargs)

    @property
    def return_value(self):
        ret = object.__getattribute__(self, '_mock_return_value')
        if ret is DEFAULT and object.__getattribute__(self, '_mock_wraps') is None:
            ret = self._get_child_mock(_new_parent=self, _new_name='()')
            self.return_value = ret
        return ret

    @return_value.setter
    def return_value(self, value):
        object.__setattr__(self, '_mock_return_value', value)
        _check_and_set_parent(self, value, None, '()')

    @property
    def side_effect(self):
        return object.__getattribute__(self, '_mock_side_effect')

    @side_effect.setter
    def side_effect(self, value):
        object.__setattr__(self, '_mock_side_effect', _try_iter(value))

    def attach_mock(self, mock, attribute):
        """Attach a mock as an attribute, tracking its calls on this mock."""
        object.__setattr__(mock, '_mock_parent', None)
        object.__setattr__(mock, '_mock_new_parent', None)
        object.__setattr__(mock, '_mock_name', '')
        object.__setattr__(mock, '_mock_new_name', None)
        setattr(self, attribute, mock)

    def reset_mock(self, visited=None, *, return_value=False, side_effect=False):
        """Restore the mock object's call history (and optionally config)."""
        if visited is None:
            visited = set()
        if id(self) in visited:
            return
        visited.add(id(self))

        d = object.__getattribute__(self, '__dict__')
        d['called'] = False
        d['call_args'] = None
        d['call_count'] = 0
        d['call_args_list'] = _CallList()
        d['mock_calls'] = _CallList()
        d['method_calls'] = _CallList()

        if return_value:
            d['_mock_return_value'] = DEFAULT
        if side_effect:
            d['_mock_side_effect'] = None

        for child in d['_mock_children'].values():
            if isinstance(child, NonCallableMock):
                child.reset_mock(
                    visited, return_value=return_value, side_effect=side_effect
                )

        ret = d['_mock_return_value']
        if isinstance(ret, NonCallableMock) and ret is not self:
            ret.reset_mock(visited)

    def configure_mock(*args, **kwargs):
        """Set attributes on the mock, supporting dotted paths."""
        self = args[0]
        if len(args) > 1:
            raise TypeError(
                'configure_mock() takes 1 positional argument but %d were given'
                % len(args)
            )
        for arg, val in sorted(kwargs.items(), key=lambda entry: entry[0].count('.')):
            parts = arg.split('.')
            final = parts.pop()
            obj = self
            for entry in parts:
                obj = getattr(obj, entry)
            setattr(obj, final, val)

    def __getattr__(self, name):
        if _is_magic(name):
            raise AttributeError(name)
        if not object.__getattribute__(self, '_mock_unsafe'):
            if (
                name.startswith(('assert', 'assret', 'asert', 'aseert', 'assrt'))
                or name in _ATTRIB_DENY_LIST
            ):
                raise AttributeError(
                    '%r is not a valid assertion. Use a spec '
                    'for the mock if %r is meant to be an attribute.' % (name, name)
                )

        children = object.__getattribute__(self, '_mock_children')
        result = children.get(name)
        if result is _deleted:
            raise AttributeError(name)
        if result is None:
            wraps = None
            mock_wraps = object.__getattribute__(self, '_mock_wraps')
            if mock_wraps is not None:
                wraps = getattr(mock_wraps, name)
            result = self._get_child_mock(
                parent=self,
                name=name,
                wraps=wraps,
                _new_name=name,
                _new_parent=self,
            )
            children[name] = result
        return result

    def __setattr__(self, name, value):
        if name in _allowed_names:
            return object.__setattr__(self, name, value)
        if name in _unsupported_magics:
            raise AttributeError('Attempting to set unsupported magic method %r.' % name)

        children = object.__getattribute__(self, '_mock_children')
        if name in _magics:
            if not isinstance(self, MagicMixin):
                sub = _ensure_own_class(self)
                setattr(sub, name, _MagicProxy(name))
            if isinstance(value, NonCallableMock):
                _check_and_set_parent(self, value, None, name)
                children[name] = value
            else:
                original = value
                children[name] = lambda *a, **kw: original(self, *a, **kw)
            return

        if _check_and_set_parent(self, value, name, name):
            children[name] = value
        return object.__setattr__(self, name, value)

    def __delattr__(self, name):
        children = object.__getattribute__(self, '_mock_children')
        if name in _magics and (isinstance(self, MagicMixin) or name in type(self).__dict__):
            cls = type(self)
            if cls.__dict__.get('_mock_own_class') and name in cls.__dict__:
                delattr(cls, name)
            elif children.get(name) is _deleted:
                raise AttributeError(name)
            children[name] = _deleted
            return

        obj = children.get(name, _missing)
        d = object.__getattribute__(self, '__dict__')
        if name in d:
            object.__delattr__(self, name)
        elif obj is _deleted:
            raise AttributeError(name)
        children[name] = _deleted

    def _extract_mock_name(self):
        _name_list = [object.__getattribute__(self, '_mock_new_name')]
        _parent = object.__getattribute__(self, '_mock_new_parent')
        last = self
        dot = '' if _name_list == ['()'] else '.'

        while _parent is not None:
            last = _parent
            parent_new_name = object.__getattribute__(_parent, '_mock_new_name')
            _name_list.append(parent_new_name + dot)
            dot = '' if parent_new_name == '()' else '.'
            _parent = object.__getattribute__(_parent, '_mock_new_parent')

        _name_list.reverse()
        _first = object.__getattribute__(last, '_mock_name') or 'mock'
        if len(_name_list) > 1 and _name_list[1] not in ('()', '().'):
            _first += '.'
        _name_list[0] = _first
        return ''.join(_name_list)

    def __repr__(self):
        name = self._extract_mock_name()
        name_string = ''
        if name not in ('mock', 'mock.'):
            name_string = ' name=%r' % name
        return "<%s%s id='%s'>" % (type(self).__name__, name_string, id(self))

    def _get_child_mock(self, **kw):
        _type = type(self)
        if _type.__dict__.get('_mock_own_class'):
            _type = _type.__bases__[0]
        if not issubclass(_type, CallableMixin):
            if issubclass(_type, NonCallableMagicMock):
                klass = MagicMock
            else:
                klass = Mock
        else:
            klass = _type
        return klass(**kw)

    def _format_mock_call_signature(self, args, kwargs):
        name = object.__getattribute__(self, '_mock_name') or 'mock'
        return _format_call_signature(name, args, kwargs)

    def _calls_repr(self, prefix='Calls'):
        if not self.mock_calls:
            return ''
        return '\n%s: %r.' % (prefix, self.mock_calls)

    def assert_not_called(self):
        if self.call_count != 0:
            name = object.__getattribute__(self, '_mock_name') or 'mock'
            raise AssertionError(
                "Expected '%s' to not have been called. Called %s times.%s"
                % (name, self.call_count, self._calls_repr())
            )

    def assert_called(self):
        if self.call_count == 0:
            name = object.__getattribute__(self, '_mock_name') or 'mock'
            raise AssertionError("Expected '%s' to have been called." % name)

    def assert_called_once(self):
        if self.call_count != 1:
            name = object.__getattribute__(self, '_mock_name') or 'mock'
            raise AssertionError(
                "Expected '%s' to have been called once. Called %s times.%s"
                % (name, self.call_count, self._calls_repr())
            )

    def assert_called_with(*args, **kwargs):
        self = args[0]
        args = args[1:]
        if self.call_args is None:
            expected = self._format_mock_call_signature(args, kwargs)
            raise AssertionError(
                'expected call not found.\nExpected: %s\n  Actual: not called.'
                % expected
            )
        expected = _Call((args, kwargs), two=True)
        if self.call_args != expected:
            expected_str = self._format_mock_call_signature(args, kwargs)
            actual_str = self._format_mock_call_signature(*self.call_args)
            raise AssertionError(
                'expected call not found.\nExpected: %s\n  Actual: %s'
                % (expected_str, actual_str)
            )

    def assert_called_once_with(*args, **kwargs):
        self = args[0]
        args = args[1:]
        if self.call_count != 1:
            name = object.__getattribute__(self, '_mock_name') or 'mock'
            raise AssertionError(
                "Expected '%s' to be called once. Called %s times.%s"
                % (name, self.call_count, self._calls_repr())
            )
        return self.assert_called_with(*args, **kwargs)

    def assert_any_call(*args, **kwargs):
        self = args[0]
        args = args[1:]
        expected = _Call((args, kwargs), two=True)
        if expected not in _AnyComparer(self.call_args_list):
            expected_str = self._format_mock_call_signature(args, kwargs)
            raise AssertionError('%s call not found' % expected_str)

    def assert_has_calls(self, calls, any_order=False):
        expected = list(calls)
        all_calls = _CallList(self.mock_calls)
        if not any_order:
            if expected not in all_calls:
                raise AssertionError(
                    'Calls not found.\nExpected: %r%s'
                    % (_CallList(expected), self._calls_repr(prefix='  Actual').rstrip('.'))
                )
            return

        remaining = list(all_calls)
        not_found = []
        for kall in expected:
            try:
                remaining.remove(kall)
            except ValueError:
                not_found.append(kall)
        if not_found:
            name = object.__getattribute__(self, '_mock_name') or 'mock'
            raise AssertionError(
                '%r does not contain all of %r in its call list, found %r instead'
                % (name, tuple(not_found), remaining)
            )


_ATTRIB_DENY_LIST = frozenset(
    name[len('assert_'):]
    for name in dir(NonCallableMock)
    if name.startswith('assert_')
)


class CallableMixin(object):
    def __init__(
        self,
        spec=None,
        side_effect=None,
        return_value=DEFAULT,
        wraps=None,
        name=None,
        spec_set=None,
        parent=None,
        _spec_state=None,
        _new_name='',
        _new_parent=None,
        **kwargs
    ):
        object.__setattr__(self, '_mock_return_value', return_value)
        super(CallableMixin, self).__init__(
            spec=spec,
            wraps=wraps,
            name=name,
            spec_set=spec_set,
            parent=parent,
            _spec_state=_spec_state,
            _new_name=_new_name,
            _new_parent=_new_parent,
            **kwargs
        )
        self.side_effect = side_effect

    def __call__(*args, **kwargs):
        self = args[0]
        args = args[1:]
        self._increment_mock_call(args, kwargs)
        return self._execute_mock_call(args, kwargs)

    def _increment_mock_call(self, args, kwargs):
        d = object.__getattribute__(self, '__dict__')
        d['called'] = True
        d['call_count'] += 1

        _call = _Call((args, kwargs), two=True)
        d['call_args'] = _call
        d['call_args_list'].append(_call)

        do_method_calls = d['_mock_parent'] is not None
        method_call_name = d['_mock_name']

        mock_call_name = d['_mock_new_name']
        is_a_call = mock_call_name == '()'
        d['mock_calls'].append(_Call(('', args, kwargs)))

        _new_parent = d['_mock_new_parent']
        while _new_parent is not None:
            pd = object.__getattribute__(_new_parent, '__dict__')
            if do_method_calls:
                pd['method_calls'].append(_Call((method_call_name, args, kwargs)))
                do_method_calls = pd['_mock_parent'] is not None
                if do_method_calls:
                    method_call_name = pd['_mock_name'] + '.' + method_call_name

            pd['mock_calls'].append(_Call((mock_call_name, args, kwargs)))
            if pd['_mock_new_name']:
                dot = '' if is_a_call else '.'
                is_a_call = pd['_mock_new_name'] == '()'
                mock_call_name = pd['_mock_new_name'] + dot + mock_call_name

            _new_parent = pd['_mock_new_parent']

    def _execute_mock_call(self, args, kwargs):
        effect = self.side_effect
        if effect is not None:
            if _is_exception(effect):
                raise effect
            if not callable(effect):
                result = next(effect)
                if _is_exception(result):
                    raise result
            else:
                result = effect(*args, **kwargs)
            if result is not DEFAULT:
                return result

        if object.__getattribute__(self, '_mock_return_value') is not DEFAULT:
            return self.return_value

        wraps = object.__getattribute__(self, '_mock_wraps')
        if wraps is not None:
            return wraps(*args, **kwargs)

        return self.return_value


class Mock(CallableMixin, NonCallableMock):
    """Create a new Mock object."""


_numerics = (
    'add sub mul matmul truediv floordiv mod lshift rshift and xor or pow'
)
_magic_method_names = (
    'lt le gt ge eq ne '
    'getitem setitem delitem '
    'len contains iter next '
    'hash str '
    'enter exit '
    'divmod rdivmod neg pos abs invert '
    'complex int float index '
    'round trunc floor ceil '
    'bool'
)
_magics = frozenset(
    '__%s__' % name
    for name in (
        _magic_method_names.split()
        + _numerics.split()
        + ['i' + n for n in _numerics.split()]
        + ['r' + n for n in _numerics.split()]
    )
)

_return_values = {
    '__lt__': NotImplemented,
    '__gt__': NotImplemented,
    '__le__': NotImplemented,
    '__ge__': NotImplemented,
    '__int__': 1,
    '__contains__': False,
    '__len__': 0,
    '__exit__': False,
    '__complex__': 1j,
    '__float__': 1.0,
    '__bool__': True,
    '__index__': 1,
}

_calculate_return_value = {
    '__hash__': lambda self: object.__hash__(self),
    '__str__': lambda self: object.__str__(self),
}


def _get_eq(self):
    def __eq__(other):
        ret_val = object.__getattribute__(self.__eq__, '_mock_return_value')
        if ret_val is not DEFAULT:
            return ret_val
        if self is other:
            return True
        return NotImplemented
    return __eq__


def _get_ne(self):
    def __ne__(other):
        if object.__getattribute__(self.__ne__, '_mock_return_value') is not DEFAULT:
            return DEFAULT
        if self is other:
            return False
        return NotImplemented
    return __ne__


def _get_iter(self):
    def __iter__():
        ret_val = object.__getattribute__(self.__iter__, '_mock_return_value')
        if ret_val is DEFAULT:
            return iter([])
        return iter(ret_val)
    return __iter__


_side_effect_methods = {
    '__eq__': _get_eq,
    '__ne__': _get_ne,
    '__iter__': _get_iter,
}


def _set_magic_default(mock, method, name):
    fixed = _return_values.get(name, DEFAULT)
    if fixed is not DEFAULT:
        method.return_value = fixed
        return
    calculator = _calculate_return_value.get(name)
    if calculator is not None:
        method.return_value = calculator(mock)
        return
    side_effector = _side_effect_methods.get(name)
    if side_effector is not None:
        method.side_effect = side_effector(mock)


class _MagicProxy(object):
    """Descriptor lazily creating and returning per-instance magic method mocks."""

    def __init__(self, name):
        self.name = name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        children = object.__getattribute__(obj, '_mock_children')
        name = self.name
        result = children.get(name)
        if result is _deleted:
            raise AttributeError(name)
        if result is None:
            result = obj._get_child_mock(name=name, _new_name=name, _new_parent=obj)
            children[name] = result
            _set_magic_default(obj, result, name)
        return result


class MagicMixin(object):
    """Mixin installing standard Python magic method descriptors on the class."""


for _magic_name in _magics:
    setattr(MagicMixin, _magic_name, _MagicProxy(_magic_name))


class NonCallableMagicMock(MagicMixin, NonCallableMock):
    """A version of MagicMock that isn't callable."""


class MagicMock(MagicMixin, Mock):
    """Mock subclass with default implementations of standard magic methods."""


def _dot_lookup(thing, comp, import_path):
    try:
        return getattr(thing, comp)
    except AttributeError as exc:
        if import_path in sys.modules:
            return sys.modules[import_path]
        try:
            __import__(import_path)
        except ImportError:
            raise exc
        if import_path in sys.modules:
            return sys.modules[import_path]
        return getattr(thing, comp)


def _resolve_target(target):
    if target in sys.modules:
        return sys.modules[target]
    parts = target.split('.')
    for i in range(len(parts) - 1, 0, -1):
        mod_name = '.'.join(parts[:i])
        if mod_name in sys.modules:
            thing = sys.modules[mod_name]
            import_path = mod_name
            for comp in parts[i:]:
                import_path += '.' + comp
                thing = _dot_lookup(thing, comp, import_path)
            return thing
    import_path = parts[0]
    thing = __import__(import_path)
    for comp in parts[1:]:
        import_path += '.' + comp
        thing = _dot_lookup(thing, comp, import_path)
    return thing


def _get_target(target):
    try:
        mod_path, attribute = target.rsplit('.', 1)
    except (TypeError, ValueError, AttributeError):
        raise TypeError(
            'Need a valid target to patch. You supplied: %r' % (target,)
        )
    return (lambda: _resolve_target(mod_path)), attribute


class _patch(object):
    _active_patches = []

    def __init__(
        self,
        getter,
        attribute,
        new,
        spec,
        create,
        spec_set,
        autospec,
        new_callable,
        kwargs,
    ):
        if new_callable is not None:
            if new is not DEFAULT:
                raise ValueError("Cannot use 'new' and 'new_callable' together")
            if autospec is not None and autospec is not False:
                raise ValueError("Cannot use 'autospec' and 'new_callable' together")
        if spec is not None and spec is not False:
            raise NotImplementedError('patch(spec=...) is not supported')
        if spec_set is not None and spec_set is not False:
            raise NotImplementedError('patch(spec_set=...) is not supported')
        if autospec is not None and autospec is not False:
            raise NotImplementedError('patch(autospec=...) is not supported')

        self.getter = getter
        self.attribute = attribute
        self.new = new
        self.new_callable = new_callable
        self.create = create
        self.kwargs = kwargs

    def copy(self):
        return _patch(
            self.getter,
            self.attribute,
            self.new,
            None,
            self.create,
            None,
            None,
            self.new_callable,
            self.kwargs.copy(),
        )

    def __call__(self, func):
        if isinstance(func, type):
            return self.decorate_class(func)
        return self.decorate_callable(func)

    def decorate_class(self, klass):
        for attr in dir(klass):
            if not attr.startswith(patch.TEST_PREFIX):
                continue
            attr_value = getattr(klass, attr)
            if not callable(attr_value):
                continue
            setattr(klass, attr, self.copy()(attr_value))
        return klass

    def decorate_callable(self, func):
        if hasattr(func, 'patchings'):
            func.patchings.append(self)
            return func

        @functools.wraps(func)
        def patched(*args, **keywargs):
            extra_args = []
            with contextlib.ExitStack() as exit_stack:
                for patching in patched.patchings:
                    arg = exit_stack.enter_context(patching)
                    if patching.new is DEFAULT:
                        extra_args.append(arg)
                return func(*(args + tuple(extra_args)), **keywargs)

        patched.patchings = [self]
        return patched

    def get_original(self):
        target = self.getter()
        name = self.attribute

        original = DEFAULT
        local = False
        try:
            original = target.__dict__[name]
        except (AttributeError, KeyError):
            original = getattr(target, name, DEFAULT)
        else:
            local = True

        if name in _builtins and isinstance(target, types.ModuleType):
            self.create = True

        if not self.create and original is DEFAULT:
            raise AttributeError('%s does not have the attribute %r' % (target, name))
        return original, local

    def __enter__(self):
        self.target = self.getter()
        original, local = self.get_original()

        new = self.new
        if new is DEFAULT:
            Klass = self.new_callable if self.new_callable is not None else MagicMock
            _kwargs = {}
            if (
                isinstance(Klass, type)
                and issubclass(Klass, NonCallableMock)
                and self.attribute
            ):
                _kwargs['name'] = self.attribute
            _kwargs.update(self.kwargs)
            new = Klass(**_kwargs)
        elif self.kwargs:
            raise TypeError("Can't pass kwargs to a mock we aren't creating")

        self.temp_original = original
        self.is_local = local
        try:
            setattr(self.target, self.attribute, new)
            return new
        except BaseException as exc:
            if not self.__exit__(type(exc), exc, getattr(exc, '__traceback__', None)):
                raise

    def __exit__(self, *exc_info):
        if self.is_local and self.temp_original is not DEFAULT:
            setattr(self.target, self.attribute, self.temp_original)
        else:
            delattr(self.target, self.attribute)
            if not self.create and not hasattr(self.target, self.attribute):
                setattr(self.target, self.attribute, self.temp_original)

        del self.temp_original
        del self.is_local
        del self.target
        return False

    def start(self):
        result = self.__enter__()
        self._active_patches.append(self)
        return result

    def stop(self):
        try:
            self._active_patches.remove(self)
        except ValueError:
            return None
        return self.__exit__(None, None, None)


def patch(
    target,
    new=DEFAULT,
    spec=None,
    create=False,
    spec_set=None,
    autospec=None,
    new_callable=None,
    **kwargs
):
    """Patch a target specified as a dotted string 'package.module.attribute'."""
    getter, attribute = _get_target(target)
    return _patch(
        getter, attribute, new, spec, create, spec_set, autospec, new_callable, kwargs
    )


def _patch_object(
    target,
    attribute,
    new=DEFAULT,
    spec=None,
    create=False,
    spec_set=None,
    autospec=None,
    new_callable=None,
    **kwargs
):
    """Patch an attribute on an object."""
    if type(target) is str:
        raise TypeError(
            '%r must be the actual object to be patched, not a str' % (target,)
        )
    return _patch(
        lambda: target,
        attribute,
        new,
        spec,
        create,
        spec_set,
        autospec,
        new_callable,
        kwargs,
    )


def _clear_dict(in_dict):
    try:
        in_dict.clear()
    except AttributeError:
        for key in list(in_dict):
            del in_dict[key]


class _patch_dict(object):
    """Patch a dictionary or dictionary-like object, restoring on exit."""

    def __init__(self, in_dict, values=(), clear=False, **kwargs):
        self.in_dict = in_dict
        self.values = dict(values)
        self.values.update(kwargs)
        self.clear = clear
        self._original = None
        self._target_dict = None

    def __call__(self, f):
        if isinstance(f, type):
            return self.decorate_class(f)
        return self.decorate_callable(f)

    def decorate_callable(self, f):
        @functools.wraps(f)
        def _inner(*args, **kw):
            self._patch_dict()
            try:
                return f(*args, **kw)
            finally:
                self._unpatch_dict()
        return _inner

    def decorate_class(self, klass):
        for attr in dir(klass):
            if not attr.startswith(patch.TEST_PREFIX):
                continue
            attr_value = getattr(klass, attr)
            if callable(attr_value):
                decorator = _patch_dict(self.in_dict, self.values, self.clear)
                setattr(klass, attr, decorator(attr_value))
        return klass

    def __enter__(self):
        self._patch_dict()
        return self._target_dict

    def _patch_dict(self):
        in_dict = self.in_dict
        if isinstance(in_dict, str):
            in_dict = _resolve_target(in_dict)
        self._target_dict = in_dict

        try:
            original = in_dict.copy()
        except AttributeError:
            original = {key: in_dict[key] for key in in_dict}
        self._original = original

        if self.clear:
            _clear_dict(in_dict)

        try:
            in_dict.update(self.values)
        except AttributeError:
            for key in self.values:
                in_dict[key] = self.values[key]

    def _unpatch_dict(self):
        in_dict = self._target_dict
        original = self._original
        _clear_dict(in_dict)
        try:
            in_dict.update(original)
        except AttributeError:
            for key in original:
                in_dict[key] = original[key]
        self._original = None
        self._target_dict = None

    def __exit__(self, *args):
        if self._original is not None:
            self._unpatch_dict()
        return False

    def start(self):
        result = self.__enter__()
        _patch._active_patches.append(self)
        return result

    def stop(self):
        try:
            _patch._active_patches.remove(self)
        except ValueError:
            return None
        return self.__exit__(None, None, None)


def _patch_stopall():
    """Stop all active patches in LIFO order."""
    for p in list(reversed(_patch._active_patches)):
        p.stop()


patch.object = _patch_object
patch.dict = _patch_dict
patch.stopall = _patch_stopall
patch.TEST_PREFIX = 'test'
