# Adapted from CPython's Lib/test/test_unittest/testmock/
# (testmock.py, testhelpers.py, testmagicmethods.py, testpatch.py).
import sys
import types
import unittest
from unittest import mock
from unittest.mock import (
    ANY,
    DEFAULT,
    MagicMock,
    Mock,
    NonCallableMagicMock,
    NonCallableMock,
    call,
    patch,
    sentinel,
)


class _StrictEq(object):
    """Object whose __eq__ returns False instead of NotImplemented."""

    def __init__(self, value):
        self.value = value

    def __eq__(self, other):
        return isinstance(other, _StrictEq) and self.value == other.value


class _SampleTarget(object):
    class_attr = 'class_val'

    def __init__(self):
        self.inst_attr = 'inst_val'

    def method(self, x):
        return x + 1


class TestMock(unittest.TestCase):
    def test_constructor_and_return_value(self):
        m = Mock()
        self.assertIsInstance(m(), Mock)
        self.assertIs(m(), m.return_value)

        m2 = Mock(return_value=42)
        self.assertEqual(m2(), 42)
        self.assertEqual(m2(1, 2, a=3), 42)

        m3 = Mock(a=1, b='two')
        self.assertEqual(m3.a, 1)
        self.assertEqual(m3.b, 'two')

    def test_non_callable_mock(self):
        m = NonCallableMock()
        with self.assertRaises(TypeError):
            m()
        child = m.foo
        self.assertIsInstance(child, Mock)
        self.assertEqual(child(return_value=1), child.return_value)

    def test_child_mock_types_and_caching(self):
        m = Mock()
        self.assertIs(m.foo, m.foo)
        self.assertIsInstance(m.foo, Mock)
        self.assertNotIsInstance(m.foo, MagicMock)

        class SubMock(Mock):
            pass

        s = SubMock()
        self.assertIsInstance(s.bar, SubMock)
        self.assertIsInstance(s(), SubMock)

    def test_side_effect_callable_and_default(self):
        m = Mock(return_value=99, side_effect=lambda x: DEFAULT if x == 0 else x * 2)
        self.assertEqual(m(3), 6)
        self.assertEqual(m(0), 99)
        self.assertEqual(m(5), 10)

    def test_side_effect_iterable(self):
        m = Mock(return_value='fallback')
        m.side_effect = [1, ValueError('bad'), DEFAULT, KeyError, 4]
        self.assertEqual(m(), 1)
        with self.assertRaisesRegex(ValueError, 'bad'):
            m()
        self.assertEqual(m(), 'fallback')
        with self.assertRaises(KeyError):
            m()
        self.assertEqual(m(), 4)
        with self.assertRaises(StopIteration):
            m()

    def test_side_effect_generator_and_list_of_callables(self):
        def gen():
            yield 'a'
            yield 'b'

        m = Mock(side_effect=gen())
        self.assertEqual(m(), 'a')
        self.assertEqual(m(), 'b')
        with self.assertRaises(StopIteration):
            m()

        fn1 = lambda: 1
        fn2 = lambda: 2
        m2 = Mock(side_effect=[fn1, fn2])
        self.assertIs(m2(), fn1)
        self.assertIs(m2(), fn2)

    def test_side_effect_exception_class_and_instance(self):
        m_cls = Mock(side_effect=ValueError)
        with self.assertRaises(ValueError):
            m_cls()
        self.assertEqual(m_cls.call_count, 1)

        err = RuntimeError('boom')
        m_inst = Mock(side_effect=err)
        with self.assertRaises(RuntimeError) as ctx:
            m_inst()
        self.assertIs(ctx.exception, err)

    def test_wraps(self):
        def add(x, y):
            return x + y

        m = Mock(wraps=add)
        self.assertEqual(m(2, 3), 5)
        m.assert_called_once_with(2, 3)

        m.return_value = 100
        self.assertEqual(m(2, 3), 100)

        target = _SampleTarget()
        wm = Mock(wraps=target)
        self.assertEqual(wm.method(10), 11)
        wm.method.assert_called_once_with(10)
        with self.assertRaises(AttributeError):
            _ = wm.nonexistent

    def test_repr_and_names_without_side_effects(self):
        m = Mock(name='root')
        self.assertIn("name='root'", repr(m))
        self.assertEqual(m.mock_calls, [])

        child = m.alpha.beta
        self.assertIn("name='root.alpha.beta'", repr(child))
        ret = m()
        self.assertIn("name='root()'", repr(ret))
        self.assertIn("name='root().gamma'", repr(ret.gamma))

        unnamed = Mock()
        self.assertNotIn('name=', repr(unnamed))
        self.assertEqual(unnamed.mock_calls, [])

    def test_call_tracking_and_chained_calls(self):
        m = Mock()
        self.assertFalse(m.called)
        self.assertEqual(m.call_count, 0)
        self.assertIsNone(m.call_args)
        self.assertEqual(m.call_args_list, [])
        self.assertEqual(m.method_calls, [])
        self.assertEqual(m.mock_calls, [])

        m(1, a=2)
        m.foo(3).bar(4, b=5)

        self.assertTrue(m.called)
        self.assertEqual(m.call_count, 1)
        self.assertEqual(m.call_args, call(1, a=2))
        self.assertEqual(m.call_args.args, (1,))
        self.assertEqual(m.call_args.kwargs, {'a': 2})
        self.assertEqual(m.call_args_list, [call(1, a=2)])
        self.assertEqual(m.method_calls, [call.foo(3)])
        self.assertEqual(
            m.mock_calls,
            [call(1, a=2), call.foo(3), call.foo().bar(4, b=5)],
        )

    def test_configure_mock_dotted_paths(self):
        m = Mock()
        attrs = {
            'a.b.return_value': 10,
            'a.c.side_effect': [1, 2],
            'x': 99,
        }
        m.configure_mock(**attrs)
        self.assertEqual(m.x, 99)
        self.assertEqual(m.a.b(), 10)
        self.assertEqual(m.a.c(), 1)
        self.assertEqual(m.a.c(), 2)

        m2 = Mock()
        custom = Mock()
        m2.configure_mock(**{'sub': custom, 'sub.return_value': 7})
        self.assertIs(m2.sub, custom)
        self.assertEqual(m2.sub(), 7)

        # Constructor name= sets internal mock name; configure_mock sets attribute
        named = Mock(name='internal')
        self.assertIsInstance(named.name, Mock)
        named.configure_mock(name='attr_value')
        self.assertEqual(named.name, 'attr_value')

    def test_reset_mock(self):
        m = Mock(return_value=5, side_effect=lambda: 6)
        m()
        m.child.return_value = 7
        m.child(1)
        self.assertTrue(m.called)
        self.assertTrue(m.child.called)

        m.reset_mock()
        self.assertFalse(m.called)
        self.assertEqual(m.call_count, 0)
        self.assertIsNone(m.call_args)
        self.assertEqual(m.call_args_list, [])
        self.assertEqual(m.mock_calls, [])
        self.assertEqual(m.method_calls, [])
        self.assertFalse(m.child.called)
        # Config preserved by default
        self.assertEqual(m(), 6)
        self.assertEqual(m.child(), 7)

        m.reset_mock(return_value=True, side_effect=True)
        self.assertIsNone(m.side_effect)
        self.assertIsInstance(m(), Mock)
        self.assertIsInstance(m.child(), Mock)

    def test_reset_mock_handles_cycles(self):
        m = Mock()
        m.return_value = m
        m.self_ref = m
        m()
        m.reset_mock()
        self.assertFalse(m.called)

        # Mutual two-mock cycle exercises the visited set
        a = Mock()
        b = Mock()
        a.return_value = b
        b.return_value = a
        a()
        b()
        a.reset_mock()
        self.assertFalse(a.called)
        self.assertFalse(b.called)

        # Replaced child mock stays tracked for reset_mock
        parent = Mock()
        child = parent.child
        parent.child = 42
        child()
        self.assertTrue(child.called)
        parent.reset_mock()
        self.assertFalse(child.called)

    def test_attach_mock(self):
        parent = Mock()
        child = Mock(name='detached')
        parent.not_attached = child
        child(1)
        self.assertEqual(parent.mock_calls, [])

        parent.attach_mock(child, 'attached')
        child(2, k=3)
        self.assertEqual(parent.method_calls, [call.attached(2, k=3)])
        self.assertEqual(parent.mock_calls, [call.attached(2, k=3)])

    def test_delattr(self):
        m = Mock()
        m.a = 1
        del m.a
        with self.assertRaises(AttributeError):
            _ = m.a
        with self.assertRaises(AttributeError):
            del m.a

        # Re-assigning after delete works
        m.a = 2
        self.assertEqual(m.a, 2)

        # Deleting a lazy child or never-accessed attribute
        _ = m.lazy
        del m.lazy
        with self.assertRaises(AttributeError):
            _ = m.lazy

        del m.never_touched
        with self.assertRaises(AttributeError):
            _ = m.never_touched

    def test_assertions(self):
        m = Mock()
        m.assert_not_called()
        with self.assertRaises(AssertionError):
            m.assert_called()
        with self.assertRaises(AssertionError):
            m.assert_called_once()
        with self.assertRaises(AssertionError):
            m.assert_called_with(1)
        with self.assertRaises(AssertionError):
            m.assert_called_once_with(1)
        with self.assertRaises(AssertionError):
            m.assert_any_call(1)

        m(1, a=2)
        m.assert_called()
        m.assert_called_once()
        m.assert_called_with(1, a=2)
        m.assert_called_once_with(1, a=2)
        m.assert_any_call(1, a=2)
        with self.assertRaises(AssertionError):
            m.assert_not_called()
        with self.assertRaises(AssertionError):
            m.assert_called_with(1, a=3)

        m(3, self='kw')
        m.assert_called()
        m.assert_called_with(3, self='kw')
        m.assert_any_call(1, a=2)
        m.assert_any_call(3, self='kw')
        with self.assertRaises(AssertionError):
            m.assert_called_once()
        with self.assertRaises(AssertionError):
            m.assert_called_once_with(3, self='kw')

    def test_assert_has_calls(self):
        m = Mock()
        m(1)
        m.foo(2)
        m(3, x=4)
        m.foo(2)

        m.assert_has_calls([call(1), call.foo(2)])
        m.assert_has_calls([call.foo(2), call(3, x=4)])
        with self.assertRaises(AssertionError):
            m.assert_has_calls([call(1), call(3, x=4)])

        m.assert_has_calls([call(3, x=4), call(1)], any_order=True)
        m.assert_has_calls([call.foo(2), call.foo(2)], any_order=True)
        with self.assertRaises(AssertionError):
            m.assert_has_calls(
                [call.foo(2), call.foo(2), call.foo(2)], any_order=True
            )

    def test_misspelled_assertion_guard(self):
        m = Mock()
        with self.assertRaises(AttributeError):
            m.assret_called()
        with self.assertRaises(AttributeError):
            m.assert_not_a_real_method()
        with self.assertRaises(AttributeError):
            m.called_once()

        m_unsafe = Mock(unsafe=True)
        m_unsafe.assert_custom(1)
        m_unsafe.assert_custom.assert_called_once_with(1)

    def test_unsupported_magic_assignment_raises(self):
        m = Mock()
        with self.assertRaises(AttributeError):
            m.__getattr__ = lambda self, name: 1


class TestHelpers(unittest.TestCase):
    def test_any_comparisons(self):
        self.assertEqual(ANY, 1)
        self.assertEqual(1, ANY)
        self.assertFalse(ANY != 1)
        self.assertFalse(1 != ANY)
        self.assertEqual(repr(ANY), '<ANY>')

        self.assertEqual((1, 2), (1, ANY))
        self.assertEqual([1, {'k': 'v'}], [ANY, {'k': ANY}])

        strict = _StrictEq(5)
        self.assertEqual(ANY, strict)
        self.assertEqual(call(strict), call(ANY))

        m = Mock()
        m(strict, b=2)
        m.assert_called_with(ANY, b=2)
        m.assert_any_call(ANY, b=ANY)
        m.assert_has_calls([call(ANY, b=ANY)])

    def test_call_object(self):
        self.assertEqual(call(1, a=2), ((1,), {'a': 2}))
        self.assertEqual(call(1), ((1,),))
        self.assertEqual(call(a=2), ({'a': 2},))
        self.assertEqual(call(), ((), {}))
        self.assertEqual(call.foo(1, 2), ('foo', (1, 2), {}))
        self.assertEqual(call.foo(), ('foo',))
        self.assertNotEqual(call.foo(1), call.bar(1))
        self.assertEqual(call(1, a=2).args, (1,))
        self.assertEqual(call(1, a=2).kwargs, {'a': 2})

        self.assertEqual(repr(call()), 'call()')
        self.assertEqual(repr(call(1, a=2)), 'call(1, a=2)')
        self.assertEqual(repr(call.foo(1)), 'call.foo(1)')
        self.assertEqual(repr(call.foo(1).bar(2)), 'call.foo().bar(2)')
        self.assertEqual(repr(call(1)(2)), 'call()(2)')
        self.assertEqual(repr(call.count(1)), 'call.count(1)')
        self.assertEqual(repr(call.index(1)), 'call.index(1)')
        self.assertEqual(call(self=1), ((), {'self': 1}))

        chained = call.foo(1).bar(2).baz(3)
        self.assertEqual(
            chained.call_list(),
            [('foo', (1,), {}), ('foo().bar', (2,), {}), ('foo().bar().baz', (3,), {})],
        )

    def test_sentinel_and_default(self):
        self.assertIs(sentinel.foo, sentinel.foo)
        self.assertIsNot(sentinel.foo, sentinel.bar)
        self.assertEqual(repr(sentinel.foo), 'sentinel.foo')
        self.assertIs(DEFAULT, sentinel.DEFAULT)


class TestMagicMethods(unittest.TestCase):
    def test_magic_defaults(self):
        m = MagicMock()
        self.assertEqual(len(m), 0)
        self.assertTrue(bool(m))
        self.assertEqual(int(m), 1)
        self.assertEqual(float(m), 1.0)
        self.assertEqual(complex(m), 1j)
        self.assertEqual(list(m), [])
        self.assertFalse(1 in m)
        self.assertEqual(str(m), repr(m))
        self.assertIsInstance(hash(m), int)
        self.assertEqual({m: 'v'}[m], 'v')

        # Identity equality by default, compatible with ANY
        m2 = MagicMock()
        self.assertTrue(m == m)
        self.assertFalse(m != m)
        self.assertFalse(m == m2)
        self.assertTrue(m != m2)
        self.assertTrue(m == ANY)
        self.assertTrue(ANY == m)
        self.assertFalse(m != ANY)

        # Ordering comparisons return NotImplemented by default
        with self.assertRaises(TypeError):
            _ = m < m2
        with self.assertRaises(TypeError):
            _ = m <= m2
        with self.assertRaises(TypeError):
            _ = m > m2
        with self.assertRaises(TypeError):
            _ = m >= m2

    def test_magic_context_manager(self):
        m = MagicMock()
        with m as entered:
            self.assertIsInstance(entered, MagicMock)
            self.assertIsNot(entered, m)
        m.__enter__.assert_called_once_with()
        m.__exit__.assert_called_once_with(None, None, None)

        # Custom __enter__ return_value and __exit__ suppression
        m2 = MagicMock()
        m2.__enter__.return_value = 'resource'
        m2.__exit__.return_value = True
        with m2 as res:
            self.assertEqual(res, 'resource')
            raise ValueError('suppressed')
        self.assertEqual(m2.__exit__.call_args.args[0], ValueError)

    def test_magic_overrides_and_instance_isolation(self):
        m1 = MagicMock()
        m2 = MagicMock()
        m1.__len__.return_value = 3
        m1.__bool__.return_value = False
        m1.__int__.return_value = 7
        m1.__float__.return_value = 2.5
        m1.__contains__.return_value = True
        m1.__iter__.return_value = [10, 20, 30]
        m1.__getitem__.side_effect = lambda k: k * 10

        self.assertEqual(len(m1), 3)
        self.assertFalse(bool(m1))
        self.assertEqual(int(m1), 7)
        self.assertEqual(float(m1), 2.5)
        self.assertTrue('x' in m1)
        self.assertEqual(list(m1), [10, 20, 30])
        self.assertEqual(list(m1), [10, 20, 30])
        self.assertEqual(m1[4], 40)

        # m2 keeps clean defaults
        self.assertEqual(len(m2), 0)
        self.assertTrue(bool(m2))
        self.assertEqual(int(m2), 1)
        self.assertEqual(float(m2), 1.0)
        self.assertFalse('x' in m2)
        self.assertEqual(list(m2), [])

    def test_magic_container_and_numeric_ops(self):
        m = MagicMock()
        m['a'] = 1
        del m['a']
        m.__setitem__.assert_called_once_with('a', 1)
        m.__delitem__.assert_called_once_with('a')

        m.__add__.return_value = 'added'
        m.__radd__.return_value = 'radded'
        m.__neg__.return_value = -5
        m.__abs__.return_value = 5
        m.__and__.return_value = 1
        self.assertEqual(m + 1, 'added')
        self.assertEqual(1 + m, 'radded')
        self.assertEqual(-m, -5)
        self.assertEqual(abs(m), 5)
        self.assertEqual(m & 3, 1)

        m.__iadd__.return_value = 'inplaced'
        x = m
        x += 2
        self.assertEqual(x, 'inplaced')

        m.__eq__.return_value = True
        self.assertTrue(m == 'anything')
        m.__lt__.return_value = True
        self.assertTrue(m < 0)

    def test_magic_assignment_and_mock_calls(self):
        m = MagicMock()
        m.__len__ = lambda self: 5
        self.assertEqual(len(m), 5)
        self.assertEqual(m.__len__(), 5)

        m2 = MagicMock()
        m2.__len__ = Mock(return_value=6)
        self.assertEqual(len(m2), 6)
        self.assertEqual(m2.mock_calls, [call.__len__()])
        self.assertEqual(m2.method_calls, [])

        # Falsy MagicMock does not break parent/child tracking or trigger __bool__ in repr
        falsy = MagicMock()
        falsy.__bool__.return_value = False
        falsy.child(1)
        self.assertIn('MagicMock', repr(falsy))
        self.assertEqual(falsy.mock_calls, [call.child(1)])

    def test_explicit_magic_assignment_on_plain_mock(self):
        m = Mock()
        m.__getitem__ = Mock(return_value=3)
        self.assertEqual(m['x'], 3)
        self.assertEqual(m.mock_calls, [call.__getitem__('x')])
        # Does not leak to other Mock instances or children
        with self.assertRaises(TypeError):
            _ = Mock()['x']
        with self.assertRaises(TypeError):
            _ = m.child['x']

        del m.__getitem__
        with self.assertRaises(TypeError):
            _ = m['x']
        with self.assertRaises(AttributeError):
            _ = m.__getitem__

        nc = NonCallableMock()
        nc.__len__ = lambda self: 4
        self.assertEqual(len(nc), 4)
        self.assertEqual(nc.__len__(), 4)

    def test_magic_child_types_and_non_callable(self):
        m = MagicMock()
        self.assertIsInstance(m.child, MagicMock)
        self.assertIsInstance(m(), MagicMock)

        nc = NonCallableMagicMock()
        self.assertEqual(len(nc), 0)
        with self.assertRaises(TypeError):
            nc()
        self.assertIsInstance(nc.child, MagicMock)

    def test_magic_delattr(self):
        m = MagicMock()
        del m.__len__
        with self.assertRaises(AttributeError):
            _ = m.__len__


class TestPatch(unittest.TestCase):
    def setUp(self):
        self._pkg_name = '_skulpt_mock_test_pkg'
        self._mod_name = '_skulpt_mock_test_pkg.sub'
        self.pkg = types.ModuleType(self._pkg_name)
        self.sub = types.ModuleType(self._mod_name)
        self.sub.value = 'original'
        self.sub.func = lambda x: x + 1
        self.sub.target_cls = _SampleTarget
        self.sub.data = {'a': 1, 'b': 2}
        self.pkg.sub = self.sub
        sys.modules[self._pkg_name] = self.pkg
        sys.modules[self._mod_name] = self.sub

    def tearDown(self):
        patch.stopall()
        sys.modules.pop(self._mod_name, None)
        sys.modules.pop(self._pkg_name, None)

    def test_patch_context_manager_and_restore(self):
        with patch(self._mod_name + '.func', return_value=42) as m:
            self.assertIsInstance(m, MagicMock)
            self.assertEqual(self.sub.func(1), 42)
            m.assert_called_once_with(1)
        self.assertEqual(self.sub.func(1), 2)

    def test_patch_restores_on_exception(self):
        with self.assertRaises(RuntimeError):
            with patch(self._mod_name + '.value', 'patched'):
                self.assertEqual(self.sub.value, 'patched')
                raise RuntimeError('fail')
        self.assertEqual(self.sub.value, 'original')

    def test_patch_decorator_and_stacked_order(self):
        @patch(self._mod_name + '.value')
        @patch(self._mod_name + '.func', return_value=10)
        def inner(mock_func, mock_value):
            self.assertIs(self.sub.func, mock_func)
            self.assertIs(self.sub.value, mock_value)
            return self.sub.func(1)

        self.assertEqual(inner(), 10)
        self.assertEqual(self.sub.value, 'original')
        self.assertEqual(self.sub.func(1), 2)

    def test_patch_stacked_with_explicit_new(self):
        @patch(self._mod_name + '.value', 'fixed')
        @patch(self._mod_name + '.func', return_value=7)
        def inner(mock_func):
            self.assertEqual(self.sub.value, 'fixed')
            return mock_func()

        self.assertEqual(inner(), 7)
        self.assertEqual(self.sub.value, 'original')

    def test_patch_class_decorator(self):
        @patch(self._mod_name + '.value', 'class_patched')
        class Decorated(object):
            def test_one(self):
                return sys.modules['_skulpt_mock_test_pkg.sub'].value

            def helper(self):
                return sys.modules['_skulpt_mock_test_pkg.sub'].value

        d = Decorated()
        self.assertEqual(d.test_one(), 'class_patched')
        self.assertEqual(d.helper(), 'original')

    def test_patch_dotted_class_attribute(self):
        with patch(self._mod_name + '.target_cls.class_attr', 'swapped'):
            self.assertEqual(_SampleTarget.class_attr, 'swapped')
        self.assertEqual(_SampleTarget.class_attr, 'class_val')

    def test_patch_unimported_submodule_under_imported_package(self):
        import urllib
        with patch('urllib.request.urlopen', return_value='fake_response') as m:
            import urllib.request
            self.assertEqual(urllib.request.urlopen('https://example.com'), 'fake_response')
            m.assert_called_once_with('https://example.com')

    def test_patch_create_and_new_callable(self):
        with self.assertRaises(AttributeError):
            with patch(self._mod_name + '.missing'):
                pass

        with patch(self._mod_name + '.missing', create=True, new_callable=Mock) as m:
            self.assertIsInstance(m, Mock)
            self.assertNotIsInstance(m, MagicMock)
            self.assertIs(self.sub.missing, m)
        self.assertFalse(hasattr(self.sub, 'missing'))

        with patch(self._mod_name + '.value', new_callable=list) as lst:
            self.assertEqual(lst, [])
            self.assertIs(self.sub.value, lst)
        self.assertEqual(self.sub.value, 'original')

    def test_patch_start_stop_and_stopall(self):
        p1 = patch(self._mod_name + '.value', 'first')
        p2 = patch(self._mod_name + '.value', 'second')
        self.assertEqual(p1.start(), 'first')
        self.assertEqual(self.sub.value, 'first')
        self.assertEqual(p2.start(), 'second')
        self.assertEqual(self.sub.value, 'second')

        patch.stopall()
        self.assertEqual(self.sub.value, 'original')
        # Stopping an already-stopped patch is a no-op
        self.assertIsNone(p1.stop())

    def test_patch_object(self):
        obj = _SampleTarget()
        with patch.object(obj, 'method', return_value=99) as m:
            self.assertEqual(obj.method(1), 99)
            m.assert_called_once_with(1)
        self.assertEqual(obj.method(1), 2)

        # Patching an inherited class attribute on an instance restores via delattr
        with patch.object(obj, 'class_attr', 'override'):
            self.assertEqual(obj.class_attr, 'override')
            self.assertIn('class_attr', obj.__dict__)
        self.assertNotIn('class_attr', obj.__dict__)
        self.assertEqual(obj.class_attr, 'class_val')

        # String target rejected
        with self.assertRaises(TypeError):
            patch.object(self._mod_name, 'value')

    def test_patch_descriptors_and_falsy_originals(self):
        class DescrTarget(object):
            falsy_val = None

            @staticmethod
            def sm(x):
                return x + 1

            @classmethod
            def cm(cls, x):
                return (cls.__name__, x)

            @property
            def prop(self):
                return 10

        inst = DescrTarget()
        with patch.object(DescrTarget, 'sm', return_value=99):
            self.assertEqual(DescrTarget.sm(1), 99)
            self.assertEqual(inst.sm(1), 99)
        self.assertEqual(DescrTarget.sm(1), 2)
        self.assertEqual(inst.sm(1), 2)

        with patch.object(DescrTarget, 'cm', return_value='patched'):
            self.assertEqual(DescrTarget.cm(1), 'patched')
            self.assertEqual(inst.cm(1), 'patched')
        self.assertEqual(DescrTarget.cm(1), ('DescrTarget', 1))

        with patch.object(DescrTarget, 'prop', 42):
            self.assertEqual(inst.prop, 42)
        self.assertEqual(inst.prop, 10)

        with patch.object(DescrTarget, 'falsy_val', 'temp'):
            self.assertEqual(DescrTarget.falsy_val, 'temp')
        self.assertIsNone(DescrTarget.falsy_val)

    def test_patch_reusable_decorator_and_failed_stack_unwind(self):
        seen = []

        @patch(self._mod_name + '.func')
        def call_func(m):
            seen.append(m)
            m(1)
            return m.call_count

        self.assertEqual(call_func(), 1)
        self.assertEqual(call_func(), 1)
        self.assertIsNot(seen[0], seen[1])

        @patch(self._mod_name + '.nonexistent_attr')
        @patch(self._mod_name + '.value', 'changed')
        def broken():
            return self.sub.value

        with self.assertRaises(AttributeError):
            broken()
        self.assertEqual(self.sub.value, 'original')

    def test_patch_setter_failure_rolls_back_and_preserves_error(self):
        class Guarded(object):
            def __init__(self):
                object.__setattr__(self, 'x', 'orig')

            def __setattr__(self, name, value):
                if name == 'x' and value == 'bad':
                    object.__setattr__(self, 'x', 'corrupted')
                    raise ValueError('rejected')
                object.__setattr__(self, name, value)

        g = Guarded()
        with self.assertRaisesRegex(ValueError, 'rejected'):
            with patch.object(g, 'x', 'bad'):
                pass
        self.assertEqual(g.x, 'orig')

    def test_patch_unbound_builtin_on_module(self):
        with patch.object(self.sub, 'ord', return_value=123) as m:
            self.assertEqual(self.sub.ord('a'), 123)
            m.assert_called_once_with('a')
        self.assertFalse(hasattr(self.sub, 'ord'))

    def test_patch_builtins_module(self):
        with patch('builtins.ord', return_value=777) as m:
            self.assertEqual(ord('a'), 777)
            m.assert_called_once_with('a')
        self.assertEqual(ord('a'), 97)

        with patch('builtins.open', return_value='fake_handle') as m_open:
            self.assertEqual(open('demo.txt'), 'fake_handle')
            m_open.assert_called_once_with('demo.txt')

    def test_patch_missing_intermediate_attribute_raises_attribute_error(self):
        with self.assertRaises(AttributeError):
            with patch('sys.no_such_attribute.value'):
                pass
        with self.assertRaises(ImportError):
            with patch('_no_such_top_level_pkg_xyz.value'):
                pass

    def test_patch_validation_errors(self):
        with self.assertRaises(TypeError):
            patch('nodot')
        with self.assertRaises(ValueError):
            patch(self._mod_name + '.value', new=1, new_callable=Mock)
        with self.assertRaises(TypeError):
            with patch(self._mod_name + '.value', new=1, return_value=2):
                pass

    def test_patch_dict(self):
        d = {'a': 1, 'b': 2}
        with patch.dict(d, {'b': 20, 'c': 30}) as patched:
            self.assertIs(patched, d)
            self.assertEqual(d, {'a': 1, 'b': 20, 'c': 30})
        self.assertEqual(d, {'a': 1, 'b': 2})

        with patch.dict(d, clear=True, x=9):
            self.assertEqual(d, {'x': 9})
        self.assertEqual(d, {'a': 1, 'b': 2})

        with self.assertRaises(ValueError):
            with patch.dict(self._mod_name + '.data', a=99):
                self.assertEqual(self.sub.data['a'], 99)
                raise ValueError('undo')
        self.assertEqual(self.sub.data, {'a': 1, 'b': 2})

        @patch.dict(d, a=100)
        def fn():
            return d['a']

        self.assertEqual(fn(), 100)
        self.assertEqual(d, {'a': 1, 'b': 2})

        pd = patch.dict(d, z=5)
        pd.start()
        self.assertEqual(d['z'], 5)
        patch.stopall()
        self.assertEqual(d, {'a': 1, 'b': 2})


class TestSkulptRegressions(unittest.TestCase):
    def test_unsupported_spec_and_autospec_guards(self):
        if hasattr(mock, 'create_autospec'):
            # Running on CPython, where spec/autospec are implemented.
            return
        with self.assertRaises(NotImplementedError):
            Mock(spec=_SampleTarget)
        with self.assertRaises(NotImplementedError):
            Mock(spec_set=_SampleTarget)
        with self.assertRaises(NotImplementedError):
            patch.object(_SampleTarget, 'class_attr', spec=True)
        with self.assertRaises(NotImplementedError):
            patch.object(_SampleTarget, 'class_attr', spec=0)
        with self.assertRaises(NotImplementedError):
            patch.object(_SampleTarget, 'class_attr', spec=ANY)
        with self.assertRaises(NotImplementedError):
            patch.object(_SampleTarget, 'class_attr', autospec=True)
        with self.assertRaises(NotImplementedError):
            patch.object(_SampleTarget, 'class_attr', autospec=ANY)


if __name__ == '__main__':
    unittest.main()
